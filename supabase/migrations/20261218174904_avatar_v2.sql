create or replace function public.clean_avatar(a jsonb) returns jsonb language sql immutable as $$
  select case when (a->>'v') = '2' then jsonb_build_object('v', 2,
    'skin', least(greatest(coalesce((a->>'skin')::int,1),0),6),
    'hair', least(greatest(coalesce((a->>'hair')::int,16),0),18),
    'hairColor', least(greatest(coalesce((a->>'hairColor')::int,0),0),7),
    'clothes', least(greatest(coalesce((a->>'clothes')::int,0),0),5),
    'color', least(greatest(coalesce((a->>'color')::int,0),0),7),
    'glasses', least(greatest(coalesce((a->>'glasses')::int,0),0),4),
    'beard', least(greatest(coalesce((a->>'beard')::int,0),0),3),
    'eyes', least(greatest(coalesce((a->>'eyes')::int,0),0),4),
    'mouth', least(greatest(coalesce((a->>'mouth')::int,0),0),3),
    'bg', least(greatest(coalesce((a->>'bg')::int,0),0),4))
  else jsonb_build_object(
    'skin', least(greatest(coalesce((a->>'skin')::int,2),0),5),
    'hair', least(greatest(coalesce((a->>'hair')::int,0),0),6),
    'hairColor', least(greatest(coalesce((a->>'hairColor')::int,0),0),5),
    'top', least(greatest(coalesce((a->>'top')::int,0),0),5),
    'acc', least(greatest(coalesce((a->>'acc')::int,1),0),5),
    'bg', least(greatest(coalesce((a->>'bg')::int,0),0),4),
    'face', least(greatest(coalesce((a->>'face')::int,0),0),2)) end
$$;;
