-- A JOIN first drops the members silent for 30 s and the groups left empty,
-- as the list does. The list is not the only way back in: an app that
-- crashed, or that quit without reaching the server, re-enters its last group
-- at start, and without this it would bring a dead group back to life.
--
-- A LEAVE with no group (null) leaves Everyone, as JOIN and the heartbeat
-- read it: the app leaves whatever group it is in when it quits.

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
  delete from public.group_members gm where gm.last_seen < now() - interval '30 seconds';
  delete from public.groups g
   where not g.permanent
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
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


create or replace function public.groups_leave(p_group uuid, p_member text)
returns void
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
    v_id := p_group;
  end if;
  delete from public.group_members gm where gm.group_id = v_id and gm.member = p_member;
  delete from public.groups g
   where g.id = v_id and not g.permanent
     and not exists (select 1 from public.group_members gm where gm.group_id = g.id);
end;
$$;
revoke execute on function public.groups_leave(uuid, text) from public;
grant execute on function public.groups_leave(uuid, text) to anon, authenticated;
