create table public.chat_messages (
  id bigserial primary key,
  session text not null,
  role text not null check (role in ('user','plug')),
  body text not null,
  status text not null default 'new',
  created_at timestamptz default now()
);
create index on public.chat_messages (status, created_at) where role = 'user';
create index on public.chat_messages (session, id);
alter table public.chat_messages enable row level security;

create or replace function public.send_chat(p_session text, p_body text)
returns bigint language plpgsql security definer set search_path = public as $$
declare n integer; new_id bigint;
begin
  if p_session !~ '^[a-z0-9]{24,48}$' then raise exception 'bad session'; end if;
  if length(trim(coalesce(p_body,''))) = 0 then raise exception 'empty message'; end if;
  select count(*) into n from chat_messages where session = p_session and role = 'user' and created_at > now() - interval '10 minutes';
  if n >= 25 then raise exception 'Slow down a bit, then try again.'; end if;
  insert into chat_messages (session, role, body) values (p_session, 'user', left(trim(p_body), 1500)) returning id into new_id;
  return new_id;
end $$;

create or replace function public.get_chat(p_session text, p_after bigint)
returns setof chat_messages language sql security definer set search_path = public as $$
  select * from chat_messages where session = p_session and id > coalesce(p_after, 0) order by id limit 100;
$$;

revoke all on function public.send_chat(text,text), public.get_chat(text,bigint) from public;
grant execute on function public.send_chat(text,text), public.get_chat(text,bigint) to anon, authenticated;;
