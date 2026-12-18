alter table public.events add column if not exists photo_url text, add column if not exists photo_credit text, add column if not exists photo_link text;
grant select (photo_url, photo_credit, photo_link) on public.events to anon, authenticated;;
