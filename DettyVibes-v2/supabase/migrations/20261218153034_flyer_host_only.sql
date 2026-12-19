CREATE OR REPLACE FUNCTION public.add_event_flyer(p_id uuid, p_flyer_url text, p_host_key text)
 RETURNS json LANGUAGE plpgsql SECURITY DEFINER SET search_path TO 'public'
AS $function$
declare e events;
begin
  select * into e from events where id = p_id;
  if not found then raise exception 'Event not found.'; end if;
  if coalesce(p_flyer_url,'') !~* '^https://zvqgpdqgurnnrbllwouz\.supabase\.co/storage/v1/object/public/flyers/' then raise exception 'Bad flyer link.'; end if;
  -- Only the event's own host (holding its host key) can set or change the flyer.
  if e.host_key is null or coalesce(p_host_key,'') <> e.host_key then raise exception 'Only the host can change this flyer.'; end if;
  update events set flyer_url = p_flyer_url where id = p_id;
  return json_build_object('ok', true);
end $function$;;
