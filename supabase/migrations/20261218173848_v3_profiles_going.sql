create table if not exists public.profiles (
  id uuid primary key default gen_random_uuid(),
  key text not null unique default encode(gen_random_bytes(18),'hex'),
  name text not null,
  avatar jsonb not null default '{}'::jsonb,
  area text,
  vibes text[] not null default '{}',
  bio text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists public.going (
  profile_id uuid not null references public.profiles(id) on delete cascade,
  event_id uuid not null references public.events(id) on delete cascade,
  created_at timestamptz not null default now(),
  primary key (profile_id, event_id)
);
create index if not exists going_event_idx on public.going(event_id);
alter table public.profiles enable row level security;
alter table public.going enable row level security;
revoke all on public.profiles from anon, authenticated;
revoke all on public.going from anon, authenticated;

create or replace function public.clean_avatar(a jsonb) returns jsonb language sql immutable as $$
  select jsonb_build_object(
    'skin', least(greatest(coalesce((a->>'skin')::int,2),0),5),
    'hair', least(greatest(coalesce((a->>'hair')::int,0),0),6),
    'hairColor', least(greatest(coalesce((a->>'hairColor')::int,0),0),5),
    'top', least(greatest(coalesce((a->>'top')::int,0),0),5),
    'acc', least(greatest(coalesce((a->>'acc')::int,1),0),5),
    'bg', least(greatest(coalesce((a->>'bg')::int,0),0),4),
    'face', least(greatest(coalesce((a->>'face')::int,0),0),2))
$$;

create or replace function public.save_profile(p_key text, p_name text, p_avatar jsonb, p_area text, p_vibes text[], p_bio text)
returns json language plpgsql security definer set search_path = public as $$
declare pr profiles; nm text := btrim(coalesce(p_name,''));
begin
  if length(nm) < 1 or length(nm) > 40 then raise exception 'Add a name (up to 40 letters).'; end if;
  if p_key is not null and p_key <> '' then
    update profiles set name = nm, avatar = clean_avatar(coalesce(p_avatar,'{}')), area = left(nullif(btrim(coalesce(p_area,'')),''),40),
      vibes = coalesce((select array_agg(left(v,24)) from unnest(coalesce(p_vibes,'{}')) with ordinality as t(v,n) where n <= 6), '{}'),
      bio = left(nullif(btrim(coalesce(p_bio,'')),''),160), updated_at = now()
    where key = p_key returning * into pr;
    if not found then raise exception 'This profile link is not valid any more.'; end if;
  else
    insert into profiles(name, avatar, area, vibes, bio)
    values (nm, clean_avatar(coalesce(p_avatar,'{}')), left(nullif(btrim(coalesce(p_area,'')),''),40),
      coalesce((select array_agg(left(v,24)) from unnest(coalesce(p_vibes,'{}')) with ordinality as t(v,n) where n <= 6), '{}'),
      left(nullif(btrim(coalesce(p_bio,'')),''),160))
    returning * into pr;
  end if;
  return json_build_object('id', pr.id, 'key', pr.key);
end $$;

create or replace function public.get_my_profile(p_key text) returns json language sql security definer set search_path = public as $$
  select json_build_object('id', p.id, 'name', p.name, 'avatar', p.avatar, 'area', p.area, 'vibes', p.vibes, 'bio', p.bio,
    'going', coalesce((select json_agg(json_build_object('id', e.id, 'title', e.title, 'starts_at', e.starts_at, 'area', e.area) order by e.starts_at)
      from going g join events e on e.id = g.event_id where g.profile_id = p.id and e.starts_at > now() - interval '6 hours'), '[]'::json))
  from profiles p where p.key = p_key and p_key is not null and p_key <> ''
$$;

create or replace function public.set_going(p_key text, p_event uuid, p_going boolean) returns json language plpgsql security definer set search_path = public as $$
declare pid uuid; n int;
begin
  select id into pid from profiles where key = p_key and p_key is not null and p_key <> '';
  if pid is null then raise exception 'Make your profile first.'; end if;
  if not exists (select 1 from events where id = p_event) then raise exception 'Event not found.'; end if;
  if p_going then
    select count(*) into n from going where profile_id = pid and created_at > now() - interval '1 hour';
    if n > 30 then raise exception 'Slow down a bit.'; end if;
    insert into going(profile_id, event_id) values (pid, p_event) on conflict do nothing;
  else
    delete from going where profile_id = pid and event_id = p_event;
  end if;
  return json_build_object('going', p_going, 'count', (select count(*) from going where event_id = p_event));
end $$;

create or replace function public.event_crowd(p_event uuid) returns json language sql security definer set search_path = public as $$
  select json_build_object('count', (select count(*) from going where event_id = p_event),
    'people', coalesce((select json_agg(x) from (select split_part(p.name,' ',1) as name, p.avatar, p.vibes from going g join profiles p on p.id = g.profile_id
      where g.event_id = p_event order by g.created_at desc limit 24) x), '[]'::json))
$$;

create or replace function public.going_counts(p_ids uuid[]) returns json language sql security definer set search_path = public as $$
  select coalesce(json_object_agg(event_id, c), '{}'::json) from (
    select event_id, count(*) c from going where event_id = any(p_ids[1:200]) group by event_id) t
$$;

grant execute on function public.save_profile(text,text,jsonb,text,text[],text), public.get_my_profile(text), public.set_going(text,uuid,boolean),
  public.event_crowd(uuid), public.going_counts(uuid[]) to anon, authenticated;
revoke execute on function public.clean_avatar(jsonb) from anon, authenticated;;
