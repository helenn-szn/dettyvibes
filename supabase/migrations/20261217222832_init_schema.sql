create extension if not exists pgcrypto;

create table public.parties (
  id uuid primary key default gen_random_uuid(),
  code text unique not null default upper(substr(encode(gen_random_bytes(4),'hex'),1,6)),
  host_key text unique not null default encode(gen_random_bytes(12),'hex'),
  host_sender text,
  host_name text,
  host_email text,
  title text not null,
  theme text default 'hangout',
  starts_at timestamptz,
  place text,
  area text,
  city text default 'Lagos',
  lat double precision,
  lng double precision,
  budget_ngn integer,
  guest_limit integer,
  is_public boolean default false,
  notes text,
  checklist jsonb default '[]'::jsonb,
  santa_budget_ngn integer,
  santa_drawn_at timestamptz,
  status text default 'planning',
  created_at timestamptz default now()
);

create table public.guests (
  id uuid primary key default gen_random_uuid(),
  party_id uuid not null references public.parties(id) on delete cascade,
  token text unique not null default encode(gen_random_bytes(10),'hex'),
  name text not null,
  email text,
  status text default 'added' check (status in ('added','invited','coming','maybe','not_coming')),
  party_size integer default 1,
  diet text,
  bringing text,
  note text,
  santa_for uuid,
  source text default 'invite',
  invited_at timestamptz,
  replied_at timestamptz,
  nudged_at timestamptz,
  created_at timestamptz default now(),
  unique (party_id, email)
);

create table public.events (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  kind text,
  area text,
  address text,
  city text default 'Lagos',
  lat double precision,
  lng double precision,
  starts_at timestamptz,
  ends_at timestamptz,
  price_min_ngn integer,
  price_max_ngn integer,
  description text,
  source_url text,
  party_id uuid references public.parties(id) on delete cascade,
  is_christmas boolean default true,
  created_at timestamptz default now()
);

alter table public.parties enable row level security;
alter table public.guests enable row level security;
alter table public.events enable row level security;

-- Anyone may read the public events list. Parties and guests are only reached through the functions below.
create policy "events are public" on public.events for select to anon, authenticated using (true);

-- Guest opens their invite link
create or replace function public.get_invite(p_token text)
returns json language sql security definer set search_path = public as $$
  select json_build_object(
    'guest', json_build_object('name', g.name, 'status', g.status, 'party_size', g.party_size, 'diet', g.diet, 'bringing', g.bringing, 'note', g.note),
    'party', json_build_object('title', p.title, 'theme', p.theme, 'starts_at', p.starts_at, 'place', case when g.status = 'coming' then p.place else null end, 'area', p.area, 'city', p.city, 'host_name', p.host_name, 'notes', p.notes, 'santa_budget_ngn', p.santa_budget_ngn),
    'bringing', (select coalesce(json_agg(x.bringing), '[]'::json) from guests x where x.party_id = p.id and x.status = 'coming' and coalesce(x.bringing,'') <> '' and x.id <> g.id),
    'coming', (select coalesce(sum(x.party_size),0) from guests x where x.party_id = p.id and x.status = 'coming')
  )
  from guests g join parties p on p.id = g.party_id where g.token = p_token;
$$;

-- Guest answers from the web page
create or replace function public.rsvp(p_token text, p_status text, p_size integer, p_diet text, p_bringing text, p_note text)
returns json language plpgsql security definer set search_path = public as $$
begin
  if p_status not in ('coming','maybe','not_coming') then raise exception 'bad status'; end if;
  update guests set status = p_status,
    party_size = greatest(1, least(coalesce(p_size,1), 10)),
    diet = left(nullif(trim(p_diet),''), 200),
    bringing = left(nullif(trim(p_bringing),''), 200),
    note = left(nullif(trim(p_note),''), 500),
    replied_at = now()
  where token = p_token;
  if not found then raise exception 'invite not found'; end if;
  return get_invite(p_token);
end $$;

-- A public party page anyone can open
create or replace function public.get_public_party(p_code text)
returns json language sql security definer set search_path = public as $$
  select json_build_object('code', p.code, 'title', p.title, 'theme', p.theme, 'starts_at', p.starts_at, 'area', p.area, 'city', p.city, 'host_name', p.host_name, 'notes', p.notes, 'guest_limit', p.guest_limit,
    'coming', (select coalesce(sum(x.party_size),0) from guests x where x.party_id = p.id and x.status = 'coming'))
  from parties p where p.code = upper(p_code) and p.is_public;
$$;

-- Someone who found a public party joins it
create or replace function public.join_public_party(p_code text, p_name text, p_email text, p_size integer)
returns json language plpgsql security definer set search_path = public as $$
declare p parties; t text; n integer;
begin
  select * into p from parties where code = upper(p_code) and is_public;
  if not found then raise exception 'party not found'; end if;
  if length(trim(coalesce(p_name,''))) < 2 or p_email !~* '^[^@\s]+@[^@\s]+\.[^@\s]+$' then raise exception 'name and email needed'; end if;
  select coalesce(sum(party_size),0) into n from guests where party_id = p.id and status = 'coming';
  if p.guest_limit is not null and n + greatest(1, least(coalesce(p_size,1),5)) > p.guest_limit then raise exception 'party is full'; end if;
  insert into guests (party_id, name, email, status, party_size, source, replied_at)
  values (p.id, left(trim(p_name),80), lower(trim(p_email)), 'coming', greatest(1, least(coalesce(p_size,1),5)), 'public', now())
  on conflict (party_id, email) do update set status = 'coming', party_size = excluded.party_size, replied_at = now()
  returning token into t;
  return json_build_object('token', t);
end $$;

-- Host dashboard link
create or replace function public.get_host_view(p_key text)
returns json language sql security definer set search_path = public as $$
  select json_build_object(
    'party', to_jsonb(p) - 'host_key' - 'host_sender',
    'guests', (select coalesce(json_agg(json_build_object('name', g.name, 'status', g.status, 'party_size', g.party_size, 'diet', g.diet, 'bringing', g.bringing, 'note', g.note, 'source', g.source, 'replied_at', g.replied_at) order by g.created_at), '[]'::json) from guests g where g.party_id = p.id)
  ) from parties p where p.host_key = p_key;
$$;

revoke all on function public.get_invite(text), public.rsvp(text,text,integer,text,text,text), public.get_public_party(text), public.join_public_party(text,text,text,integer), public.get_host_view(text) from public;
grant execute on function public.get_invite(text), public.rsvp(text,text,integer,text,text,text), public.get_public_party(text), public.join_public_party(text,text,text,integer), public.get_host_view(text) to anon, authenticated;;
