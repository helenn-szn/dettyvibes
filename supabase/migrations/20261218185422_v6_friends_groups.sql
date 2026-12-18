create table if not exists public.friend_requests (
  from_id uuid not null references public.profiles(id) on delete cascade,
  to_id uuid not null references public.profiles(id) on delete cascade,
  event_id uuid references public.events(id) on delete set null,
  status text not null default 'pending' check (status in ('pending','accepted','declined')),
  created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
  primary key (from_id, to_id), check (from_id <> to_id));
create table if not exists public.group_msgs (
  id bigserial primary key,
  event_id uuid not null references public.events(id) on delete cascade,
  sender uuid not null references public.profiles(id) on delete cascade,
  body text not null, created_at timestamptz not null default now());
create index if not exists group_msgs_ev_idx on public.group_msgs(event_id, id);
alter table public.friend_requests enable row level security; alter table public.group_msgs enable row level security;
revoke all on public.friend_requests, public.group_msgs from anon, authenticated;

-- carry old mutual likes over as friendships
insert into public.friend_requests(from_id, to_id, event_id, status)
select distinct on (least(s1.from_id,s1.to_id), greatest(s1.from_id,s1.to_id)) s1.from_id, s1.to_id, s1.event_id, 'accepted'
from public.swipes s1 join public.swipes s2 on s2.from_id = s1.to_id and s2.to_id = s1.from_id and s2.liked
where s1.liked on conflict do nothing;

create or replace function public.is_match(x uuid, y uuid) returns boolean language sql stable security definer set search_path = public as $$
  select exists(select 1 from friend_requests f where f.status = 'accepted' and ((f.from_id = x and f.to_id = y) or (f.from_id = y and f.to_id = x)))
    and not is_blocked(x, y) $$;
create or replace function public.fr_status(me uuid, o uuid) returns text language sql stable security definer set search_path = public as $$
  select case when is_match(me, o) then 'friends'
    when exists(select 1 from friend_requests where from_id = me and to_id = o and status = 'pending') then 'sent'
    when exists(select 1 from friend_requests where from_id = o and to_id = me and status = 'pending') then 'received'
    else 'none' end $$;
revoke execute on function public.is_match(uuid,uuid), public.fr_status(uuid,uuid) from anon, authenticated, public;

create or replace function public.people_going(p_key text, p_event uuid) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  return json_build_object(
    'going', exists(select 1 from going where profile_id = me and event_id = p_event),
    'adult', (select adult_at is not null from profiles where id = me),
    'people', coalesce((select json_agg(x) from (
      select p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.bio, p.area, fr_status(me, p.id) as status
      from going g join profiles p on p.id = g.profile_id
      where g.event_id = p_event and p.id <> me and not is_blocked(me, p.id)
      order by (fr_status(me, p.id) = 'received') desc, g.created_at desc limit 200) x), '[]'::json));
end $$;

create or replace function public.friend_request(p_key text, p_to uuid, p_event uuid, p_adult boolean) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int;
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if p_to = me or is_blocked(me, p_to) then raise exception 'You can''t add this person.'; end if;
  if coalesce(p_adult,false) then update profiles set adult_at = coalesce(adult_at, now()) where id = me; end if;
  if (select adult_at from profiles where id = me) is null then raise exception 'Adding friends is for 18+ only.'; end if;
  select count(*) into n from friend_requests where from_id = me and created_at > now() - interval '1 hour';
  if n > 60 then raise exception 'Slow down a bit.'; end if;
  if exists(select 1 from friend_requests where from_id = p_to and to_id = me and status = 'pending') then
    update friend_requests set status = 'accepted', updated_at = now() where from_id = p_to and to_id = me;
  elsif not exists(select 1 from friend_requests where ((from_id = me and to_id = p_to) or (from_id = p_to and to_id = me)) and status = 'accepted') then
    insert into friend_requests(from_id, to_id, event_id) values (me, p_to, p_event)
    on conflict (from_id, to_id) do update set status = case when friend_requests.status = 'declined' then 'pending' else friend_requests.status end, updated_at = now();
  end if;
  return json_build_object('status', fr_status(me, p_to));
end $$;

create or replace function public.friend_respond(p_key text, p_from uuid, p_accept boolean) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  update friend_requests set status = case when p_accept then 'accepted' else 'declined' end, updated_at = now()
  where from_id = p_from and to_id = me and status = 'pending';
  if p_accept then update profiles set adult_at = coalesce(adult_at, now()) where id = me; end if;
  return json_build_object('status', fr_status(me, p_from));
end $$;

create or replace function public.my_friends(p_key text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  return json_build_object(
    'requests', coalesce((select json_agg(x) from (
      select p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.area, e.title as event
      from friend_requests f join profiles p on p.id = f.from_id left join events e on e.id = f.event_id
      where f.to_id = me and f.status = 'pending' and not is_blocked(me, p.id) order by f.created_at desc) x), '[]'::json),
    'friends', coalesce((select json_agg(x order by x.last_at desc nulls last) from (
      select p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, e.title as event,
        (select body from dms d where d.a = least(me,p.id) and d.b = greatest(me,p.id) order by d.id desc limit 1) as last,
        (select created_at from dms d where d.a = least(me,p.id) and d.b = greatest(me,p.id) order by d.id desc limit 1) as last_at
      from friend_requests f join profiles p on p.id = case when f.from_id = me then f.to_id else f.from_id end
        left join events e on e.id = f.event_id
      where (f.from_id = me or f.to_id = me) and f.status = 'accepted' and not is_blocked(me, p.id)) x), '[]'::json),
    'groups', coalesce((select json_agg(x order by x.last_at desc nulls last, x.starts_at) from (
      select e.id, e.title, e.starts_at, e.area,
        (select count(*) from going g2 where g2.event_id = e.id) as members,
        (select split_part(p.name,' ',1) || ': ' || m.body from group_msgs m join profiles p on p.id = m.sender where m.event_id = e.id and not is_blocked(me, m.sender) order by m.id desc limit 1) as last,
        (select m.created_at from group_msgs m where m.event_id = e.id order by m.id desc limit 1) as last_at
      from going g join events e on e.id = g.event_id
      where g.profile_id = me and e.starts_at > now() - interval '3 days') x), '[]'::json));
end $$;

-- keep the old name working for older pages
create or replace function public.my_matches(p_key text) returns json language sql security definer set search_path = public as $$
  select my_friends(p_key)->'friends' $$;

create or replace function public.group_get(p_key text, p_event uuid, p_after bigint) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if not exists(select 1 from going where profile_id = me and event_id = p_event) then raise exception 'Tap I''m going on the event to join its group chat.'; end if;
  return json_build_object(
    'event', (select json_build_object('id', id, 'title', title, 'starts_at', starts_at, 'area', area) from events where id = p_event),
    'members', (select count(*) from going where event_id = p_event),
    'faces', coalesce((select json_agg(x) from (select split_part(p.name,' ',1) as name, p.avatar from going g join profiles p on p.id = g.profile_id where g.event_id = p_event order by g.created_at desc limit 6) x), '[]'::json),
    'msgs', coalesce((select json_agg(json_build_object('id', t.id, 'mine', t.sender = me, 'from', t.sender, 'name', split_part(p.name,' ',1), 'avatar', p.avatar, 'body', t.body, 'at', t.created_at) order by t.id) from (
      select * from group_msgs m where m.event_id = p_event and m.id > coalesce(p_after,0) and not is_blocked(me, m.sender) order by m.id desc limit 150) t
      join profiles p on p.id = t.sender), '[]'::json));
end $$;

create or replace function public.group_send(p_key text, p_event uuid, p_body text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int; b text := btrim(coalesce(p_body,''));
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if not exists(select 1 from going where profile_id = me and event_id = p_event) then raise exception 'Tap I''m going on the event to join its group chat.'; end if;
  if length(b) < 1 then raise exception 'Type a message.'; end if;
  select count(*) into n from group_msgs where sender = me and created_at > now() - interval '5 minutes';
  if n > 30 then raise exception 'Slow down a bit.'; end if;
  insert into group_msgs(event_id, sender, body) values (p_event, me, left(b, 1000));
  return json_build_object('ok', true);
end $$;

grant execute on function public.people_going(text,uuid), public.friend_request(text,uuid,uuid,boolean), public.friend_respond(text,uuid,boolean),
  public.my_friends(text), public.my_matches(text), public.group_get(text,uuid,bigint), public.group_send(text,uuid,text) to anon, authenticated;
update public.dms set body = body where false;;
