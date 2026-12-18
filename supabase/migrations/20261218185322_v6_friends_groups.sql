
-- friend requests reuse swipes: liked=true is a request, two liked rows on the same event = friends
create or replace function public.friend_people(p_key text, p_event uuid) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); on_ boolean;
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  select meet into on_ from going where profile_id = me and event_id = p_event;
  return json_build_object('meet', coalesce(on_, false), 'going', on_ is not null,
    'adult', (select adult_at is not null from profiles where id = me),
    'others', (select count(*) from going g join profiles p on p.id = g.profile_id where g.event_id = p_event and g.meet and g.profile_id <> me and p.adult_at is not null),
    'people', case when coalesce(on_, false) then coalesce((select json_agg(x) from (
      select p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.bio, p.area,
        case when is_match(me, p.id) then 'friends'
             when exists(select 1 from swipes s where s.from_id = me and s.to_id = p.id and s.event_id = p_event and s.liked) then 'sent'
             when exists(select 1 from swipes s where s.from_id = p.id and s.to_id = me and s.event_id = p_event and s.liked) then 'incoming'
             else 'none' end as status
      from going g join profiles p on p.id = g.profile_id
      where g.event_id = p_event and g.meet and p.id <> me and p.adult_at is not null and not is_blocked(me, p.id)
      order by g.created_at desc limit 60) x), '[]'::json) else '[]'::json end);
end $$;

create or replace function public.friend_requests(p_key text) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  return coalesce((select json_agg(x order by x.at desc) from (
    select distinct on (p.id) p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.bio, s.event_id, e.title as event, s.created_at as at
    from swipes s join profiles p on p.id = s.from_id join events e on e.id = s.event_id
    where s.to_id = me and s.liked and not is_match(me, p.id) and not is_blocked(me, p.id)
      and not exists(select 1 from swipes m where m.from_id = me and m.to_id = p.id and m.event_id = s.event_id)
    order by p.id, s.created_at desc) x), '[]'::json);
end $$;

create or replace function public.friend_respond(p_key text, p_from uuid, p_event uuid, p_accept boolean) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if not exists(select 1 from swipes where from_id = p_from and to_id = me and event_id = p_event and liked) then raise exception 'This friend request is no longer there.'; end if;
  insert into swipes(from_id, to_id, event_id, liked) values (me, p_from, p_event, p_accept)
  on conflict (from_id, to_id, event_id) do update set liked = excluded.liked, created_at = now();
  return json_build_object('friends', is_match(me, p_from));
end $$;

-- clearer wording for direct messages
create or replace function public.dm_get(p_key text, p_other uuid, p_after bigint) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only message your friends.'; end if;
  return coalesce((select json_agg(json_build_object('id', id, 'mine', sender = me, 'body', body, 'at', created_at) order by id) from (
    select * from dms where a = least(me,p_other) and b = greatest(me,p_other) and id > coalesce(p_after,0) order by id desc limit 100) t), '[]'::json);
end $$;
create or replace function public.dm_send(p_key text, p_other uuid, p_body text) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int; b text := btrim(coalesce(p_body,''));
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only message your friends.'; end if;
  if length(b) < 1 then raise exception 'Type a message.'; end if;
  select count(*) into n from dms where sender = me and created_at > now() - interval '5 minutes';
  if n > 40 then raise exception 'Slow down a bit.'; end if;
  insert into dms(a, b, sender, body) values (least(me,p_other), greatest(me,p_other), me, left(b, 1000));
  return json_build_object('ok', true);
end $$;

-- group chat per event, for people going (18+)
create table public.event_msgs(
  id bigserial primary key,
  event_id uuid not null references public.events(id) on delete cascade,
  profile_id uuid not null references public.profiles(id) on delete cascade,
  body text not null, hidden boolean not null default false,
  created_at timestamptz not null default now());
create index event_msgs_event_idx on public.event_msgs(event_id, id);
create table public.msg_reports(
  msg_id bigint not null references public.event_msgs(id) on delete cascade,
  reporter uuid not null references public.profiles(id) on delete cascade,
  reason text, created_at timestamptz not null default now(),
  primary key (msg_id, reporter));
alter table public.event_msgs enable row level security;
alter table public.msg_reports enable row level security;

create or replace function public.group_state(p_key text, p_event uuid) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  return json_build_object(
    'profile', me is not null,
    'going', me is not null and exists(select 1 from going where profile_id = me and event_id = p_event),
    'adult', coalesce((select adult_at is not null from profiles where id = me), false),
    'members', (select count(*) from going g join profiles p on p.id = g.profile_id where g.event_id = p_event and p.adult_at is not null),
    'title', (select title from events where id = p_event),
    'starts_at', (select starts_at from events where id = p_event));
end $$;

create or replace function public.group_join(p_key text, p_event uuid, p_adult boolean) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if not exists(select 1 from events where id = p_event) then raise exception 'Event not found.'; end if;
  if not coalesce(p_adult,false) and (select adult_at from profiles where id = me) is null then raise exception 'Group chats are for 18+ only.'; end if;
  update profiles set adult_at = coalesce(adult_at, now()) where id = me;
  insert into going(profile_id, event_id) values (me, p_event) on conflict (profile_id, event_id) do nothing;
  return json_build_object('ok', true);
end $$;

create or replace function public.group_get(p_key text, p_event uuid, p_after bigint) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null or not exists(select 1 from going where profile_id = me and event_id = p_event)
     or (select adult_at from profiles where id = me) is null then raise exception 'Join this group chat first.'; end if;
  return coalesce((select json_agg(x order by x.id) from (
    select m.id, m.profile_id = me as mine, m.profile_id as pid, split_part(p.name,' ',1) as name, p.avatar, m.body, m.created_at as at
    from event_msgs m join profiles p on p.id = m.profile_id
    where m.event_id = p_event and m.id > coalesce(p_after,0) and not m.hidden and not is_blocked(me, m.profile_id)
    order by m.id desc limit 100) x), '[]'::json);
end $$;

create or replace function public.group_send(p_key text, p_event uuid, p_body text) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int; b text := btrim(coalesce(p_body,''));
begin
  if me is null or not exists(select 1 from going where profile_id = me and event_id = p_event)
     or (select adult_at from profiles where id = me) is null then raise exception 'Join this group chat first.'; end if;
  if length(b) < 1 then raise exception 'Type a message.'; end if;
  select count(*) into n from event_msgs where profile_id = me and created_at > now() - interval '1 minute';
  if n >= 15 then raise exception 'Slow down a bit.'; end if;
  insert into event_msgs(event_id, profile_id, body) values (p_event, me, left(b, 1000));
  return json_build_object('ok', true);
end $$;

create or replace function public.group_report(p_key text, p_msg bigint, p_reason text) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int;
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  insert into msg_reports(msg_id, reporter, reason) values (p_msg, me, left(nullif(btrim(coalesce(p_reason,'')),''),500)) on conflict do nothing;
  select count(*) into n from msg_reports where msg_id = p_msg;
  if n >= 3 then update event_msgs set hidden = true where id = p_msg; end if;
  return json_build_object('ok', true);
end $$;

create or replace function public.my_groups(p_key text) returns json
language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then return '[]'::json; end if;
  return coalesce((select json_agg(x order by x.last_at desc nulls last, x.starts_at) from (
    select e.id, e.title, e.starts_at,
      (select count(*) from going g2 join profiles p2 on p2.id = g2.profile_id where g2.event_id = e.id and p2.adult_at is not null) as members,
      (select split_part(p.name,' ',1) || ': ' || m.body from event_msgs m join profiles p on p.id = m.profile_id where m.event_id = e.id and not m.hidden and not is_blocked(me, m.profile_id) order by m.id desc limit 1) as last,
      (select m.created_at from event_msgs m where m.event_id = e.id and not m.hidden order by m.id desc limit 1) as last_at
    from going g join events e on e.id = g.event_id
    where g.profile_id = me and e.starts_at > now() - interval '3 days') x), '[]'::json);
end $$;

revoke all on function public.friend_people(text,uuid), public.friend_requests(text), public.friend_respond(text,uuid,uuid,boolean),
  public.group_state(text,uuid), public.group_join(text,uuid,boolean), public.group_get(text,uuid,bigint), public.group_send(text,uuid,text),
  public.group_report(text,bigint,text), public.my_groups(text) from public;
grant execute on function public.friend_people(text,uuid), public.friend_requests(text), public.friend_respond(text,uuid,uuid,boolean),
  public.group_state(text,uuid), public.group_join(text,uuid,boolean), public.group_get(text,uuid,bigint), public.group_send(text,uuid,text),
  public.group_report(text,bigint,text), public.my_groups(text) to anon, authenticated;;
