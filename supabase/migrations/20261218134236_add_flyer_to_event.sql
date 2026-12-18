create or replace function public.add_event_flyer(p_id uuid, p_flyer_url text, p_host_key text)
returns json language plpgsql security definer set search_path = public as $$
declare e events;
begin
  select * into e from events where id = p_id;
  if not found then raise exception 'Event not found.'; end if;
  if coalesce(p_flyer_url,'') !~* '^https://zvqgpdqgurnnrbllwouz\.supabase\.co/storage/v1/object/public/flyers/' then raise exception 'Bad flyer link.'; end if;
  -- Hosted events: only their host can change the flyer. Listings: a flyer can be added once.
  if e.source = 'host' then
    if coalesce(p_host_key,'') <> e.host_key then raise exception 'Only the host can change this flyer.'; end if;
  elsif e.flyer_url is not null then
    raise exception 'This event already has a flyer.';
  end if;
  update events set flyer_url = p_flyer_url where id = p_id;
  return json_build_object('ok', true);
end $$;
revoke all on function public.add_event_flyer(uuid,text,text) from public;
grant execute on function public.add_event_flyer(uuid,text,text) to anon, authenticated;;
