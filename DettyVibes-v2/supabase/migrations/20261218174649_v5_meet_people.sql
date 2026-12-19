alter table public.going add column if not exists meet boolean not null default false;
alter table public.profiles add column if not exists adult_at timestamptz;
create table if not exists public.swipes (
  from_id uuid not null references public.profiles(id) on delete cascade,
  to_id uuid not null references public.profiles(id) on delete cascade,
  event_id uuid not null references public.events(id) on delete cascade,
  liked boolean not null, created_at timestamptz not null default now(),
  primary key (from_id, to_id, event_id));
create table if not exists public.dms (
  id bigserial primary key,
  a uuid not null references public.profiles(id) on delete cascade,
  b uuid not null references public.profiles(id) on delete cascade,
  sender uuid not null references public.profiles(id) on delete cascade,
  body text not null, created_at timestamptz not null default now());
create index if not exists dms_pair_idx on public.dms(a, b, id);
create table if not exists public.blocks (
  blocker uuid not null references public.profiles(id) on delete cascade,
  blocked uuid not null references public.profiles(id) on delete cascade,
  reason text, created_at timestamptz not null default now(), primary key (blocker, blocked));
alter table public.swipes enable row level security; alter table public.dms enable row level security; alter table public.blocks enable row level security;
revoke all on public.swipes, public.dms, public.blocks from anon, authenticated;

create or replace function public.pid_of(p_key text) returns uuid language sql stable security definer set search_path = public as $$
  select id from profiles where key = p_key and coalesce(p_key,'') <> '' $$;
create or replace function public.is_blocked(x uuid, y uuid) returns boolean language sql stable security definer set search_path = public as $$
  select exists(select 1 from blocks where (blocker = x and blocked = y) or (blocker = y and blocked = x)) $$;
create or replace function public.is_match(x uuid, y uuid) returns boolean language sql stable security definer set search_path = public as $$
  select exists(select 1 from swipes s1 join swipes s2 on s2.from_id = s1.to_id and s2.to_id = s1.from_id and s2.event_id = s1.event_id
    where s1.from_id = x and s1.to_id = y and s1.liked and s2.liked) and not is_blocked(x, y) $$;
revoke execute on function public.pid_of(text), public.is_blocked(uuid,uuid), public.is_match(uuid,uuid) from anon, authenticated, public;

create or replace function public.meet_set(p_key text, p_event uuid, p_on boolean, p_adult boolean) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if p_on and not coalesce(p_adult,false) and (select adult_at from profiles where id = me) is null then raise exception 'Meeting people is for 18+ only.'; end if;
  if p_on and coalesce(p_adult,false) then update profiles set adult_at = coalesce(adult_at, now()) where id = me; end if;
  insert into going(profile_id, event_id, meet) values (me, p_event, p_on)
  on conflict (profile_id, event_id) do update set meet = excluded.meet;
  return json_build_object('meet', p_on);
end $$;

create or replace function public.meet_deck(p_key text, p_event uuid) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); on_ boolean;
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  select meet into on_ from going where profile_id = me and event_id = p_event;
  return json_build_object('meet', coalesce(on_, false), 'going', on_ is not null,
    'adult', (select adult_at is not null from profiles where id = me),
    'others', (select count(*) from going g where g.event_id = p_event and g.meet and g.profile_id <> me),
    'deck', case when coalesce(on_, false) then coalesce((select json_agg(x) from (
      select p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.bio, p.area,
        exists(select 1 from swipes s where s.from_id = p.id and s.to_id = me and s.event_id = p_event and s.liked) as likes_you
      from going g join profiles p on p.id = g.profile_id
      where g.event_id = p_event and g.meet and p.id <> me and p.adult_at is not null
        and not exists(select 1 from swipes s where s.from_id = me and s.to_id = p.id and s.event_id = p_event)
        and not is_blocked(me, p.id)
      order by g.created_at desc limit 30) x), '[]'::json) else '[]'::json end);
end $$;

create or replace function public.meet_swipe(p_key text, p_event uuid, p_to uuid, p_like boolean) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int;
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  if not exists(select 1 from going where profile_id = me and event_id = p_event and meet) then raise exception 'Turn on meeting people for this event first.'; end if;
  if not exists(select 1 from going where profile_id = p_to and event_id = p_event and meet) then raise exception 'This person is not open to meeting right now.'; end if;
  select count(*) into n from swipes where from_id = me and created_at > now() - interval '1 hour';
  if n > 150 then raise exception 'Slow down a bit.'; end if;
  insert into swipes(from_id, to_id, event_id, liked) values (me, p_to, p_event, p_like)
  on conflict (from_id, to_id, event_id) do update set liked = excluded.liked, created_at = now();
  return json_build_object('match', p_like and is_match(me, p_to));
end $$;

create or replace function public.my_matches(p_key text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  return coalesce((select json_agg(x order by x.last_at desc nulls last) from (
    select distinct on (p.id) p.id, split_part(p.name,' ',1) as name, p.avatar, p.vibes, p.bio, e.title as event, e.id as event_id,
      (select body from dms d where d.a = least(me,p.id) and d.b = greatest(me,p.id) order by d.id desc limit 1) as last,
      (select created_at from dms d where d.a = least(me,p.id) and d.b = greatest(me,p.id) order by d.id desc limit 1) as last_at
    from swipes s1 join swipes s2 on s2.from_id = s1.to_id and s2.to_id = s1.from_id and s2.event_id = s1.event_id and s2.liked
      join profiles p on p.id = s1.to_id join events e on e.id = s1.event_id
    where s1.from_id = me and s1.liked and not is_blocked(me, p.id)
    order by p.id, e.starts_at) x), '[]'::json);
end $$;

create or replace function public.dm_get(p_key text, p_other uuid, p_after bigint) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only chat with your matches.'; end if;
  return coalesce((select json_agg(json_build_object('id', id, 'mine', sender = me, 'body', body, 'at', created_at) order by id) from (
    select * from dms where a = least(me,p_other) and b = greatest(me,p_other) and id > coalesce(p_after,0) order by id desc limit 100) t), '[]'::json);
end $$;

create or replace function public.dm_send(p_key text, p_other uuid, p_body text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key); n int; b text := btrim(coalesce(p_body,''));
begin
  if me is null or not is_match(me, p_other) then raise exception 'You can only chat with your matches.'; end if;
  if length(b) < 1 then raise exception 'Type a message.'; end if;
  select count(*) into n from dms where sender = me and created_at > now() - interval '5 minutes';
  if n > 40 then raise exception 'Slow down a bit.'; end if;
  insert into dms(a, b, sender, body) values (least(me,p_other), greatest(me,p_other), me, left(b, 1000));
  return json_build_object('ok', true);
end $$;

create or replace function public.meet_block(p_key text, p_other uuid, p_reason text) returns json language plpgsql security definer set search_path = public as $$
declare me uuid := pid_of(p_key);
begin
  if me is null then raise exception 'Make your profile first.'; end if;
  insert into blocks(blocker, blocked, reason) values (me, p_other, left(nullif(btrim(coalesce(p_reason,'')),''),500))
  on conflict (blocker, blocked) do update set reason = coalesce(excluded.reason, blocks.reason);
  return json_build_object('ok', true);
end $$;

grant execute on function public.meet_set(text,uuid,boolean,boolean), public.meet_deck(text,uuid), public.meet_swipe(text,uuid,uuid,boolean),
  public.my_matches(text), public.dm_get(text,uuid,bigint), public.dm_send(text,uuid,text), public.meet_block(text,uuid,text) to anon, authenticated;;
