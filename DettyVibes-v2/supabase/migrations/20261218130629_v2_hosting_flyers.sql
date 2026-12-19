alter table public.events
  add column if not exists flyer_url text,
  add column if not exists ticket_url text,
  add column if not exists price_text text,
  add column if not exists host_name text,
  add column if not exists host_key text default encode(gen_random_bytes(12),'hex'),
  add column if not exists source text default 'listing';

-- Hide the edit key from the public list
revoke select on public.events from anon, authenticated;
grant select (id, title, kind, area, address, city, lat, lng, starts_at, ends_at, price_min_ngn, price_max_ngn, description, source_url, party_id, is_christmas, created_at, flyer_url, ticket_url, price_text, host_name, source) on public.events to anon, authenticated;

create or replace function public.create_event(p_title text, p_kind text, p_starts_at timestamptz, p_address text, p_area text, p_lat double precision, p_lng double precision,
  p_price_text text, p_ticket_url text, p_flyer_url text, p_description text, p_host_name text)
returns json language plpgsql security definer set search_path = public as $$
declare e events;
begin
  if length(trim(coalesce(p_title,''))) < 3 then raise exception 'Give your event a name.'; end if;
  if p_starts_at is null or p_starts_at < now() - interval '1 day' then raise exception 'Pick a date that has not passed.'; end if;
  if p_lat is null or p_lng is null or p_lat not between 3 and 15 or p_lng not between 2 and 15 then raise exception 'Pick the event area so people nearby can find it.'; end if;
  if coalesce(p_ticket_url,'') <> '' and p_ticket_url !~* '^https://' then raise exception 'The ticket link must start with https://'; end if;
  if coalesce(p_flyer_url,'') <> '' and p_flyer_url !~* ('^https://zvqgpdqgurnnrbllwouz\.supabase\.co/storage/v1/object/public/flyers/') then raise exception 'Bad flyer link.'; end if;
  insert into events (title, kind, starts_at, address, area, lat, lng, price_text, ticket_url, flyer_url, description, host_name, source, source_url)
  values (left(trim(p_title),90), coalesce(nullif(p_kind,''),'party'), p_starts_at, left(p_address,160), left(p_area,60), p_lat, p_lng,
          left(nullif(trim(p_price_text),''),40), nullif(trim(p_ticket_url),''), nullif(p_flyer_url,''), left(nullif(trim(p_description),''),1200), left(nullif(trim(p_host_name),''),60), 'host', null)
  returning * into e;
  return json_build_object('id', e.id, 'host_key', e.host_key);
end $$;
revoke all on function public.create_event(text,text,timestamptz,text,text,double precision,double precision,text,text,text,text,text) from public;
grant execute on function public.create_event(text,text,timestamptz,text,text,double precision,double precision,text,text,text,text,text) to anon, authenticated;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('flyers','flyers', true, 5242880, array['image/jpeg','image/png','image/webp'])
on conflict (id) do update set public = true, file_size_limit = 5242880, allowed_mime_types = array['image/jpeg','image/png','image/webp'];

create policy "anyone can upload a flyer" on storage.objects for insert to anon, authenticated with check (bucket_id = 'flyers');;
