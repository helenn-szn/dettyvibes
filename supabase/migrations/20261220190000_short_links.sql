-- Short links: dettyvibes.vercel.app/s/<code> -> a long DettyVibes link (flyers, invites, events).
create table if not exists public.short_links (
  code text primary key check (code ~ '^[a-z0-9]{6,12}$'),
  url text not null check (url like 'https://dettyvibes.vercel.app/%'),
  created_at timestamptz default now()
);
alter table public.short_links enable row level security;  -- no policies: only Femi (service key) writes

create or replace function public.resolve_link(p_code text)
returns text language sql stable security definer set search_path = public as $$
  select url from short_links where code = lower(p_code) limit 1;
$$;
revoke all on function public.resolve_link(text) from public;
grant execute on function public.resolve_link(text) to anon, authenticated;
