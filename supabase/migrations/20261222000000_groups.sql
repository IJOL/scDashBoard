-- Groups: anyone with the publishable key creates public or private
-- (password) groups, everyone lists them all, joins one at a time and
-- switches freely; a group lives while somebody is in it.
--
-- Clients stay the anonymous `anon` role and get nothing on the two tables:
-- every read and write goes through the functions below, which run with
-- their owner's rights and an empty search path, so every name in them is
-- schema-qualified. A private group's password is kept only as a bcrypt
-- hash; its realtime channel is a digest of the group id and the password,
-- so only a join with the right password learns it. Membership is a
-- heartbeat: a member silent for 30 s is out, and a group left with nobody
-- goes (except the permanent Everyone, whose channel is the shared
-- realtime.channel of public.config).
--
-- Errors are raised as P0001 with one of these messages, which the app maps
-- to its own text: bad_name, name_taken, short_password, bad_member,
-- too_many_groups, no_group, wrong_password, not_owner, permanent.

create extension if not exists pgcrypto with schema extensions;

create table public.groups (
  id          uuid primary key default gen_random_uuid(),
  name        text not null,
  name_key    text not null unique,
  private     boolean not null,
  pass_hash   text,
  owner_hash  text,
  permanent   boolean not null default false,
  created_at  timestamptz not null default now()
);

create table public.group_members (
  group_id   uuid not null references public.groups (id) on delete cascade,
  member     text not null,
  handle     text not null default '',
  last_seen  timestamptz not null default now(),
  primary key (group_id, member)
);

alter table public.groups enable row level security;
alter table public.group_members enable row level security;
-- No policy: with row level security on and no policy, nothing is visible.
-- New tables may be exposed to the client roles by default: take it back.
revoke all on public.groups, public.group_members from anon, authenticated;

insert into public.groups (name, name_key, private, permanent)
values ('Everyone', 'everyone', false, true)
on conflict (name_key) do nothing;


-- Put a member in one group: out of every other one (a group left empty and
-- not permanent goes), in or renewed in this one. Internal: not granted.
create or replace function public._groups_move(p_group uuid, p_member text, p_handle text)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  delete from public.group_members gm
   where gm.member = p_member and gm.group_id <> p_group;
  delete from public.groups g
   where not g.permanent and g.id <> p_group
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
  insert into public.group_members as gm (group_id, member, handle, last_seen)
  values (p_group, p_member, left(btrim(coalesce(p_handle, '')), 32), now())
  on conflict (group_id, member)
  do update set handle = excluded.handle, last_seen = now();
end;
$$;

revoke execute on function public._groups_move(uuid, text, text) from public, anon, authenticated;


-- Every group, Everyone first then by name, with how many pilots are in it.
-- Members silent for 30 s and groups left empty are cleared first.
create or replace function public.groups_list()
returns table (id uuid, name text, private boolean, permanent boolean, pilots integer)
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
begin
  delete from public.group_members gm where gm.last_seen < now() - interval '30 seconds';
  delete from public.groups g
   where not g.permanent
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
  return query
    select g.id, g.name, g.private, g.permanent,
           (select count(*)::integer from public.group_members gm where gm.group_id = g.id)
      from public.groups g
     order by g.permanent desc, lower(g.name);
end;
$$;

revoke execute on function public.groups_list() from public;
grant execute on function public.groups_list() to anon, authenticated;


-- A new group, with its creator in it. Returns its id, its channel and the
-- owner token that later deletes it (only its digest is kept).
create or replace function public.groups_create(p_name text, p_private boolean, p_password text,
                                                p_member text, p_handle text)
returns table (id uuid, channel text, owner_token text)
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
declare
  v_name    text := btrim(coalesce(p_name, ''));
  v_private boolean := coalesce(p_private, false);
  v_token   text := gen_random_uuid()::text;
  v_id      uuid;
begin
  if p_member is null or p_member !~ '^[0-9a-f-]{8,64}$' then
    raise exception 'bad_member' using errcode = 'P0001';
  end if;
  if char_length(v_name) < 1 or char_length(v_name) > 32 or v_name ~ '[[:cntrl:]]' then
    raise exception 'bad_name' using errcode = 'P0001';
  end if;
  if v_private and coalesce(char_length(p_password), 0) < 6 then
    raise exception 'short_password' using errcode = 'P0001';
  end if;
  delete from public.group_members gm where gm.last_seen < now() - interval '30 seconds';
  delete from public.groups g
   where not g.permanent
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
  if (select count(*) from public.groups) >= 200 then
    raise exception 'too_many_groups' using errcode = 'P0001';
  end if;
  if exists (select 1 from public.groups g where g.name_key = lower(v_name)) then
    raise exception 'name_taken' using errcode = 'P0001';
  end if;
  begin
    insert into public.groups as g (name, name_key, private, pass_hash, owner_hash)
    values (v_name, lower(v_name), v_private,
            case when v_private then extensions.crypt(p_password, extensions.gen_salt('bf')) end,
            encode(extensions.digest(v_token, 'sha256'), 'hex'))
    returning g.id into v_id;
  exception when unique_violation then
    raise exception 'name_taken' using errcode = 'P0001';
  end;
  perform public._groups_move(v_id, p_member, p_handle);
  return query select
    v_id,
    case when v_private
         then 'grp-' || encode(extensions.digest(v_id::text || ':' || p_password, 'sha256'), 'hex')
         else 'grp-' || v_id::text end,
    v_token;
end;
$$;

revoke execute on function public.groups_create(text, boolean, text, text, text) from public;
grant execute on function public.groups_create(text, boolean, text, text, text) to anon, authenticated;


-- Into a group (null: Everyone), out of any other. Returns its channel: null
-- for Everyone (the app uses the shared realtime.channel).
create or replace function public.groups_join(p_group uuid, p_password text, p_member text, p_handle text)
returns text
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
declare
  v_group public.groups%rowtype;
begin
  if p_member is null or p_member !~ '^[0-9a-f-]{8,64}$' then
    raise exception 'bad_member' using errcode = 'P0001';
  end if;
  if p_group is null then
    select * into v_group from public.groups g where g.permanent order by g.created_at limit 1;
  else
    select * into v_group from public.groups g where g.id = p_group;
  end if;
  if not found then
    raise exception 'no_group' using errcode = 'P0001';
  end if;
  if v_group.private and (p_password is null or v_group.pass_hash is null
                          or extensions.crypt(p_password, v_group.pass_hash) <> v_group.pass_hash) then
    raise exception 'wrong_password' using errcode = 'P0001';
  end if;
  perform public._groups_move(v_group.id, p_member, p_handle);
  if v_group.permanent then
    return null;
  end if;
  if v_group.private then
    return 'grp-' || encode(extensions.digest(v_group.id::text || ':' || p_password, 'sha256'), 'hex');
  end if;
  return 'grp-' || v_group.id::text;
end;
$$;

revoke execute on function public.groups_join(uuid, text, text, text) from public;
grant execute on function public.groups_join(uuid, text, text, text) to anon, authenticated;


-- Still here (null: Everyone). True: renewed; false: the group no longer
-- exists; null: the group exists but this member is not in it (it was
-- pruned, or it moved elsewhere): the app joins again, with the password a
-- private group needs. It only renews, never moves a member: a heartbeat
-- still on its way after a JOIN must not pull the member back.
create or replace function public.groups_heartbeat(p_group uuid, p_member text, p_handle text)
returns boolean
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
declare
  v_id uuid;
begin
  if p_member is null or p_member !~ '^[0-9a-f-]{8,64}$' then
    raise exception 'bad_member' using errcode = 'P0001';
  end if;
  if p_group is null then
    select g.id into v_id from public.groups g where g.permanent order by g.created_at limit 1;
  else
    select g.id into v_id from public.groups g where g.id = p_group;
  end if;
  if v_id is null then
    return false;
  end if;
  update public.group_members gm
     set last_seen = now(), handle = left(btrim(coalesce(p_handle, '')), 32)
   where gm.group_id = v_id and gm.member = p_member;
  if not found then
    return null;
  end if;
  return true;
end;
$$;

revoke execute on function public.groups_heartbeat(uuid, text, text) from public;
grant execute on function public.groups_heartbeat(uuid, text, text) to anon, authenticated;


-- Out of a group; the group goes when that leaves it empty (Everyone stays).
create or replace function public.groups_leave(p_group uuid, p_member text)
returns void
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
begin
  if p_member is null or p_member !~ '^[0-9a-f-]{8,64}$' then
    raise exception 'bad_member' using errcode = 'P0001';
  end if;
  delete from public.group_members gm where gm.group_id = p_group and gm.member = p_member;
  delete from public.groups g
   where g.id = p_group and not g.permanent
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
end;
$$;

revoke execute on function public.groups_leave(uuid, text) from public;
grant execute on function public.groups_leave(uuid, text) to anon, authenticated;


-- The creator deletes a group, with whoever is in it (they go back to
-- Everyone at their next heartbeat). Everyone itself cannot be deleted.
create or replace function public.groups_delete(p_group uuid, p_owner_token text)
returns void
language plpgsql
security definer
set search_path = ''
as $$
#variable_conflict use_column
declare
  v_group public.groups%rowtype;
begin
  select * into v_group from public.groups g where g.id = p_group;
  if not found then
    raise exception 'no_group' using errcode = 'P0001';
  end if;
  if v_group.permanent then
    raise exception 'permanent' using errcode = 'P0001';
  end if;
  if p_owner_token is null or v_group.owner_hash is null
     or encode(extensions.digest(p_owner_token, 'sha256'), 'hex') <> v_group.owner_hash then
    raise exception 'not_owner' using errcode = 'P0001';
  end if;
  delete from public.groups g where g.id = p_group;
end;
$$;

revoke execute on function public.groups_delete(uuid, text) from public;
grant execute on function public.groups_delete(uuid, text) to anon, authenticated;
