-- Groups made for orders: their creator presses an action, and the game of
-- every member does it (docs/superpowers/specs/2026-12-25-orders-group-design.md).
--
-- An order travels on the group's channel, signed by its creator's app. The key
-- that checks it is kept here, with the group: a group with one takes orders,
-- from its creation and for good. The key that signs never leaves the creator's
-- PC. groups_clock is the time they all go by.
--
-- groups_list gives one more column and groups_create takes one more argument,
-- which `create or replace` cannot change: both are dropped and made again, with
-- their grants. PostgREST finds a function by the names of its arguments, and the
-- new one has a default, so an app older than this goes on calling them.
--
-- One more error: bad_orders_key.

alter table public.groups add column orders_key text
  constraint groups_orders_key_is_a_key check (orders_key ~ '^[A-Za-z0-9+/]{43}=$');


-- As before, and which ones take orders.
drop function public.groups_list();

create function public.groups_list()
returns table (id uuid, name text, private boolean, permanent boolean, pilots integer, orders boolean)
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
           (select count(*)::integer from public.group_members gm where gm.group_id = g.id),
           g.orders_key is not null
      from public.groups g
     order by g.permanent desc, lower(g.name);
end;
$$;

revoke execute on function public.groups_list() from public;
grant execute on function public.groups_list() to anon, authenticated;


-- As before, and with a key the group takes orders.
drop function public.groups_create(text, boolean, text, text, text);

create function public.groups_create(p_name text, p_private boolean, p_password text,
                                     p_member text, p_handle text, p_orders_key text default null)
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
  if p_orders_key is not null and p_orders_key !~ '^[A-Za-z0-9+/]{43}=$' then
    raise exception 'bad_orders_key' using errcode = 'P0001';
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
    insert into public.groups as g (name, name_key, private, pass_hash, owner_hash, orders_key)
    values (v_name, lower(v_name), v_private,
            case when v_private then extensions.crypt(p_password, extensions.gen_salt('bf')) end,
            encode(extensions.digest(v_token, 'sha256'), 'hex'),
            p_orders_key)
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

revoke execute on function public.groups_create(text, boolean, text, text, text, text) from public;
grant execute on function public.groups_create(text, boolean, text, text, text, text) to anon, authenticated;


-- The key that checks a group's orders; null when it takes none, or is gone.
create function public.groups_orders_key(p_group uuid)
returns text
language sql
stable
security definer
set search_path = ''
as $$
  select g.orders_key from public.groups g where g.id = p_group;
$$;

revoke execute on function public.groups_orders_key(uuid) from public;
grant execute on function public.groups_orders_key(uuid) to anon, authenticated;


-- The time all of them go by, in milliseconds since 1970: the one it is when
-- this line runs, not the one at which the call began.
create function public.groups_clock()
returns double precision
language sql
volatile
security definer
set search_path = ''
as $$
  select extract(epoch from clock_timestamp())::double precision * 1000;
$$;

revoke execute on function public.groups_clock() from public;
grant execute on function public.groups_clock() to anon, authenticated;
