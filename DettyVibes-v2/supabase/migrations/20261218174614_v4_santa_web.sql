create table if not exists public.santa_groups (
  id uuid primary key default gen_random_uuid(),
  code text not null unique default upper(encode(gen_random_bytes(4),'hex')),
  admin_key text not null unique default encode(gen_random_bytes(18),'hex'),
  name text not null, organiser text, budget_ngn int, exchange_at date, note text,
  drawn_at timestamptz, created_at timestamptz not null default now());
create table if not exists public.santa_members (
  id uuid primary key default gen_random_uuid(),
  group_id uuid not null references public.santa_groups(id) on delete cascade,
  key text not null unique default encode(gen_random_bytes(18),'hex'),
  name text not null, wishlist text, avatar jsonb not null default '{}'::jsonb,
  gift_for uuid references public.santa_members(id) on delete set null,
  bought boolean not null default false, created_at timestamptz not null default now());
create index if not exists santa_members_group_idx on public.santa_members(group_id);
alter table public.santa_groups enable row level security;
alter table public.santa_members enable row level security;
revoke all on public.santa_groups, public.santa_members from anon, authenticated;

create or replace function public.santa_create(p_name text, p_organiser text, p_budget int, p_exchange date, p_note text)
returns json language plpgsql security definer set search_path = public as $$
declare g santa_groups; n int;
begin
  if length(btrim(coalesce(p_name,''))) < 2 then raise exception 'Give your Secret Santa a name.'; end if;
  select count(*) into n from santa_groups where created_at > now() - interval '10 minutes';
  if n > 40 then raise exception 'Too many new groups right now. Try again in a few minutes.'; end if;
  insert into santa_groups(name, organiser, budget_ngn, exchange_at, note)
  values (left(btrim(p_name),60), left(nullif(btrim(coalesce(p_organiser,'')),''),40), case when p_budget > 0 then least(p_budget, 10000000) end, p_exchange, left(nullif(btrim(coalesce(p_note,'')),''),300))
  returning * into g;
  return json_build_object('code', g.code, 'admin_key', g.admin_key);
end $$;

create or replace function public.santa_public(p_code text) returns json language sql security definer set search_path = public as $$
  select json_build_object('name', g.name, 'organiser', g.organiser, 'budget_ngn', g.budget_ngn, 'exchange_at', g.exchange_at, 'note', g.note,
    'drawn', g.drawn_at is not null, 'count', (select count(*) from santa_members m where m.group_id = g.id),
    'members', coalesce((select json_agg(json_build_object('name', split_part(m.name,' ',1), 'avatar', m.avatar) order by m.created_at) from santa_members m where m.group_id = g.id), '[]'::json))
  from santa_groups g where g.code = upper(btrim(p_code))
$$;

create or replace function public.santa_join(p_code text, p_name text, p_wishlist text, p_avatar jsonb)
returns json language plpgsql security definer set search_path = public as $$
declare g santa_groups; m santa_members; n int;
begin
  select * into g from santa_groups where code = upper(btrim(coalesce(p_code,'')));
  if not found then raise exception 'This Secret Santa link is not valid.'; end if;
  if g.drawn_at is not null then raise exception 'Names have already been drawn for this group.'; end if;
  if length(btrim(coalesce(p_name,''))) < 1 then raise exception 'Add your name.'; end if;
  select count(*) into n from santa_members where group_id = g.id;
  if n >= 60 then raise exception 'This group is full.'; end if;
  insert into santa_members(group_id, name, wishlist, avatar)
  values (g.id, left(btrim(p_name),40), left(nullif(btrim(coalesce(p_wishlist,'')),''),500), clean_avatar(coalesce(p_avatar,'{}')))
  returning * into m;
  return json_build_object('key', m.key);
end $$;

create or replace function public.santa_me(p_key text) returns json language sql security definer set search_path = public as $$
  select json_build_object('name', m.name, 'wishlist', m.wishlist, 'avatar', m.avatar, 'bought', m.bought,
    'group', json_build_object('name', g.name, 'code', g.code, 'organiser', g.organiser, 'budget_ngn', g.budget_ngn, 'exchange_at', g.exchange_at, 'note', g.note, 'drawn', g.drawn_at is not null,
      'count', (select count(*) from santa_members x where x.group_id = g.id)),
    'giftee', (select json_build_object('name', t.name, 'wishlist', t.wishlist, 'avatar', t.avatar) from santa_members t where t.id = m.gift_for))
  from santa_members m join santa_groups g on g.id = m.group_id where m.key = p_key and coalesce(p_key,'') <> ''
$$;

create or replace function public.santa_update(p_key text, p_wishlist text, p_bought boolean) returns json language plpgsql security definer set search_path = public as $$
begin
  update santa_members set wishlist = left(nullif(btrim(coalesce(p_wishlist,'')),''),500), bought = coalesce(p_bought, bought)
  where key = p_key and coalesce(p_key,'') <> '';
  if not found then raise exception 'This link is not valid any more.'; end if;
  return json_build_object('ok', true);
end $$;

create or replace function public.santa_admin(p_admin text) returns json language sql security definer set search_path = public as $$
  select json_build_object('name', g.name, 'code', g.code, 'organiser', g.organiser, 'budget_ngn', g.budget_ngn, 'exchange_at', g.exchange_at, 'note', g.note, 'drawn', g.drawn_at is not null,
    'members', coalesce((select json_agg(json_build_object('id', m.id, 'name', m.name, 'avatar', m.avatar, 'has_wishlist', m.wishlist is not null, 'bought', m.bought) order by m.created_at) from santa_members m where m.group_id = g.id), '[]'::json))
  from santa_groups g where g.admin_key = p_admin and coalesce(p_admin,'') <> ''
$$;

create or replace function public.santa_draw(p_admin text) returns json language plpgsql security definer set search_path = public as $$
declare g santa_groups; ids uuid[]; n int; i int;
begin
  select * into g from santa_groups where admin_key = p_admin and coalesce(p_admin,'') <> '';
  if not found then raise exception 'This organiser link is not valid.'; end if;
  if g.drawn_at is not null then raise exception 'Names were already drawn.'; end if;
  select array_agg(id order by random()) into ids from santa_members where group_id = g.id;
  n := coalesce(array_length(ids,1),0);
  if n < 3 then raise exception 'You need at least 3 people to draw names.'; end if;
  for i in 1..n loop
    update santa_members set gift_for = ids[case when i = n then 1 else i + 1 end] where id = ids[i];
  end loop;
  update santa_groups set drawn_at = now() where id = g.id;
  return json_build_object('ok', true, 'count', n);
end $$;

create or replace function public.santa_remove(p_admin text, p_member uuid) returns json language plpgsql security definer set search_path = public as $$
declare g santa_groups;
begin
  select * into g from santa_groups where admin_key = p_admin and coalesce(p_admin,'') <> '';
  if not found then raise exception 'This organiser link is not valid.'; end if;
  if g.drawn_at is not null then raise exception 'Names were already drawn, so nobody can be removed now.'; end if;
  delete from santa_members where id = p_member and group_id = g.id;
  return json_build_object('ok', true);
end $$;

grant execute on function public.santa_create(text,text,int,date,text), public.santa_public(text), public.santa_join(text,text,text,jsonb),
  public.santa_me(text), public.santa_update(text,text,boolean), public.santa_admin(text), public.santa_draw(text), public.santa_remove(text,uuid) to anon, authenticated;;
