create or replace function public.dm_get(p_key text, p_other uuid, p_after bigint) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only chat with your friends.'; end if;
  return coalesce((select json_agg(json_build_object('id', id, 'mine', sender = me, 'body', body, 'at', created_at) order by id) from (
    select * from dms where a = least(me,p_other) and b = greatest(me,p_other) and id > coalesce(p_after,0) order by id desc limit 100) t), '[]'::json);
end $$;
create or replace function public.dm_send(p_key text, p_other uuid, p_body text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int; b text := btrim(coalesce(p_body,''));
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only chat with your friends.'; end if;
  if length(b) < 1 then raise exception 'Type a message.'; end if;
  select count(*) into n from dms where sender = me and created_at > now() - interval '5 minutes';
  if n > 40 then raise exception 'Slow down a bit.'; end if;
  insert into dms(a, b, sender, body) values (least(me,p_other), greatest(me,p_other), me, left(b, 1000));
  return json_build_object('ok', true);
end $$;;
