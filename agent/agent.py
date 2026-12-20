"""
Femi: the DettyVibes AI. Find the vibe, or throw it.

An Agentverse hosted agent (Fetch.ai) that people chat with in ASI:One.
  - Find the vibe: December events near you, with distance and rough travel time.
  - Throw the vibe: plan a party, invite guests by email, read their replies,
    keep the headcount, balance the potluck, run Secret Santa.
  - Public parties show up for people searching nearby: the two halves feed each other.
  - The same brain answers in ASI:One and inside the DettyVibes website (chat_messages table).

Data lives in Supabase. Email goes through AgentMail. The AI is ASI:One (asi1),
which Agentverse gives hosted agents automatically.

Secrets to add in the Agentverse editor (Agent Secrets):
  SUPABASE_SERVICE_KEY   Supabase > Project settings > API keys > service_role (secret)
  AGENTMAIL_API_KEY      AgentMail > API keys
  AGENTMAIL_INBOX        e.g. plug-dettyvibes@agentmail.to
  SITE_URL               e.g. https://dettyvibes.vercel.app
  UNSPLASH_ACCESS_KEY    (optional) unsplash.com/developers > your app > Access Key, for flyer photos
  MS_PROJECT_ID, MS_INGEST_KEY   Merry Shipmas user counter: app.merryshipmas.com/ms/build > Connect your app
"""
from email.utils import getaddresses
import json
import math
import os
import random
import hashlib
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import asyncio
import base64
from typing import List, Optional

import requests
from openai import OpenAI
from uagents import Agent, Context, Model, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)
try:  # if this Agentverse image has no payment protocol, Femi still runs; only paid featuring is off
    from uagents_core.contrib.protocols.payment import (
        CancelPayment,
        CommitPayment,
        CompletePayment,
        Funds,
        RejectPayment,
        RequestPayment,
        payment_protocol_spec,
    )
    PAYMENTS = True
except ImportError:
    PAYMENTS = False


# ---------------------------------------------------------------- "hire Femi": messages other agents can send
# Any agent on Agentverse can ask Femi for Lagos December events with these. Vibe Finder (our second agent)
# uses them. Keep these classes identical in every agent that talks to Femi.

class EventSearchRequest(Model):
    request_id: str
    area: Optional[str] = None
    kind: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    budget_max_ngn: Optional[int] = None
    limit: int = 5


class EventInfo(Model):
    title: str
    starts_at: Optional[str] = None
    when: str = ""
    area: Optional[str] = None
    address: Optional[str] = None
    kind: Optional[str] = None
    price_min_ngn: Optional[int] = None
    km: Optional[float] = None
    travel: Optional[str] = None
    url: str = ""
    public_party: bool = False
    featured: bool = False


class EventSearchResponse(Model):
    request_id: str
    area_label: Optional[str] = None
    events: List[EventInfo] = []
    error: Optional[str] = None

# ---------------------------------------------------------------- settings

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://zvqgpdqgurnnrbllwouz.supabase.co").rstrip("/")
SITE_URL = os.environ.get("SITE_URL", "https://dettyvibes.vercel.app").rstrip("/")
LAGOS = timezone(timedelta(hours=1))
MODEL = os.environ.get("ASI1_MODEL", "asi1")


def env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


agent = Agent()
chat = Protocol(spec=chat_protocol_spec)


# ---------------------------------------------------------------- small helpers

def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def nice_when(s) -> str:
    dt = parse_dt(s)
    if not dt:
        return "date to be confirmed"
    dt = dt.astimezone(LAGOS)
    hour = dt.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    return f"{dt.strftime('%a')} {dt.day} {dt.strftime('%b')}, {hour.lower()}"


def naira(n) -> str:
    return f"\u20a6{int(n):,}" if n not in (None, "") else ""


def clean_email(s) -> str:
    s = str(s or "").strip().lower()
    return s if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", s) else ""


def reply_msg(text: str, end: bool = False) -> ChatMessage:
    content = [TextContent(type="text", text=shorten_links(text))]
    if end:
        content.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=now(), msg_id=uuid4(), content=content)


# ---------------------------------------------------------------- Supabase (REST)

def db(method: str, path: str, params=None, body=None, prefer: str = "return=representation"):
    key = env("SUPABASE_SERVICE_KEY")
    if not key:
        raise RuntimeError("SUPABASE_SERVICE_KEY is not set in Agent Secrets.")
    headers = {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Prefer": prefer}
    r = requests.request(method, f"{SUPABASE_URL}/rest/v1/{path}", params=params, json=body, headers=headers, timeout=20)
    if r.status_code >= 400:
        raise RuntimeError(f"Database error {r.status_code}: {r.text[:200]}")
    return r.json() if r.text else None


# ---------------------------------------------------------------- short links
# Long DettyVibes links (flyers, invites, host pages, events) become SITE_URL/s/<code>.
# Needs the short_links table (supabase/migrations/..._short_links.sql); without it the long link is kept.
_SHORT: dict = {}
_LONG_LINK = re.compile(re.escape(SITE_URL) + r"/[^\s)<>\]\"']+")


def short_code(url: str) -> str:
    n = int(hashlib.sha256(url.encode()).hexdigest(), 16)
    out = ""
    for _ in range(8):
        n, r = divmod(n, 36)
        out += "0123456789abcdefghijklmnopqrstuvwxyz"[r]
    return out


def shorten_links(text: str) -> str:
    if not text or not env("SUPABASE_SERVICE_KEY"):
        return text
    try:
        urls = {u.rstrip(".,!?;:") for u in _LONG_LINK.findall(text)}
        urls = {u for u in urls if len(u) > len(SITE_URL) + 24 and "/s/" not in u}
        new = [u for u in urls if u not in _SHORT]
        if new:
            db("POST", "short_links", {"on_conflict": "code"}, [{"code": short_code(u), "url": u} for u in new],
               prefer="resolution=ignore-duplicates,return=minimal")
            for u in new:
                _SHORT[u] = f"{SITE_URL}/s/{short_code(u)}"
        for u in sorted(urls, key=len, reverse=True):
            text = text.replace(u, _SHORT[u])
        return text
    except Exception:
        return text  # table missing or database busy: keep the full links


def get_party(code: str):
    rows = db("GET", "parties", {"code": f"eq.{str(code).upper()}", "select": "*"})
    return rows[0] if rows else None


def guests_of(party_id: str):
    return db("GET", "guests", {"party_id": f"eq.{party_id}", "select": "*", "order": "created_at.asc"}) or []


# ---------------------------------------------------------------- email (AgentMail)

def mail_inbox() -> str:
    return env("AGENTMAIL_INBOX")


def mail(method: str, path: str, body=None, params=None):
    key = env("AGENTMAIL_API_KEY")
    if not key or not mail_inbox():
        raise RuntimeError("AGENTMAIL_API_KEY and AGENTMAIL_INBOX must be set in Agent Secrets.")
    r = requests.request(method, f"https://api.agentmail.to/v0/inboxes/{requests.utils.quote(mail_inbox())}{path}",
                         json=body, params=params, headers={"Authorization": f"Bearer {key}"}, timeout=25)
    if r.status_code >= 400:
        raise RuntimeError(f"Email error {r.status_code}: {r.text[:200]}")
    return r.json() if r.text else {}


def html_email(text: str) -> str:
    safe = (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))
    safe = re.sub(r"(https://\S+)", r'<a href="\1" style="color:#7a4dff;font-weight:600">\1</a>', safe).replace("\n", "<br>")
    return ('<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;margin:auto;border-radius:18px;overflow:hidden;border:1px solid #e6e6e6">'
            '<div style="background:#0b0b0d;color:#fff;padding:16px 22px;font-size:22px;font-weight:800;letter-spacing:-.02em">detty'
            '<span style="background:#c6f432;color:#0b0b0d;padding:2px 10px;border-radius:10px;margin-left:4px">vibes</span>'
            '<span style="font-size:13px;font-weight:600;color:#c6f432;margin-left:10px">Femi \U0001F385</span></div>'
            f'<div style="padding:22px;font-size:16px;line-height:1.55;color:#1a1a1a;background:#fff">{safe}</div>'
            '<div style="background:#8f6bff;color:#fff;padding:10px 22px;font-size:13px;font-weight:600">Find the vibe, or throw it. \u00b7 dettyvibes.vercel.app</div></div>')


def send_email(to: str, subject: str, text: str):
    text = shorten_links(text)
    return mail("POST", "/messages/send", {"to": to, "subject": subject, "text": text, "html": html_email(text)})


def reply_email(message_id: str, text: str):
    text = shorten_links(text)
    return mail("POST", f"/messages/{requests.utils.quote(message_id)}/reply", {"text": text, "html": html_email(text)})


# ---------------------------------------------------------------- AI (ASI:One)

def llm(system: str, user: str, max_tokens: int = 700) -> str:
    client = OpenAI(api_key=env("ASI1_API_KEY"), base_url=env("ASI1_BASE_URL") or "https://api.asi1.ai/v1")
    r = client.chat.completions.create(model=MODEL, max_tokens=max_tokens, temperature=0.2,
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    return (r.choices[0].message.content or "").strip()


def llm_json(system: str, user: str) -> dict:
    raw = llm(system, user)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}


# ---------------------------------------------------------------- places and distance

AREAS = {
    "yaba": (6.5095, 3.3711), "akoka": (6.5180, 3.3900), "unilag": (6.5180, 3.3990), "surulere": (6.4991, 3.3550),
    "ikeja": (6.6018, 3.3515), "maryland": (6.5720, 3.3660), "ojota": (6.5870, 3.3800), "gbagada": (6.5550, 3.3920),
    "magodo": (6.6200, 3.3870), "ogba": (6.6280, 3.3430), "agege": (6.6150, 3.3200), "oshodi": (6.5550, 3.3430),
    "mushin": (6.5300, 3.3500), "ebute metta": (6.4860, 3.3820), "lagos island": (6.4541, 3.3947), "obalende": (6.4480, 3.4060),
    "ikoyi": (6.4520, 3.4350), "victoria island": (6.4281, 3.4219), "vi": (6.4281, 3.4219), "oniru": (6.4280, 3.4460),
    "lekki": (6.4474, 3.4723), "lekki phase 1": (6.4474, 3.4723), "chevron": (6.4380, 3.5200), "ajah": (6.4670, 3.5700),
    "sangotedo": (6.4700, 3.6300), "festac": (6.4660, 3.2830), "apapa": (6.4489, 3.3590), "ikorodu": (6.6194, 3.5105),
    "iganmu": (6.4746, 3.3750), "anthony": (6.5600, 3.3700), "ilupeju": (6.5530, 3.3570), "ketu": (6.5950, 3.3870),
    "berger": (6.6400, 3.3700), "ojodu": (6.6400, 3.3700), "egbeda": (6.5900, 3.2900), "ikotun": (6.5500, 3.2650),
}


def locate(area: str):
    """(lat, lng, label) for a place name, or None. Known Lagos areas first, then OpenStreetMap."""
    if not area:
        return None
    a = re.sub(r"[^a-z0-9 ]", "", area.lower()).strip()
    for name in sorted(AREAS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", a):
            lat, lng = AREAS[name]
            return lat, lng, area.strip().title() if len(name) > 2 else name.upper()
    try:
        r = requests.get("https://nominatim.openstreetmap.org/search",
                         params={"q": f"{area}, Nigeria", "format": "json", "limit": 1},
                         headers={"User-Agent": "DecemberPlug/1.0 (hackathon agent)"}, timeout=10)
        hits = r.json() if r.ok else []
        if hits:
            return float(hits[0]["lat"]), float(hits[0]["lon"]), area.strip().title()
    except Exception:
        pass
    return None


def km_between(a, b) -> float:
    (la1, lo1), (la2, lo2) = a, b
    p = math.pi / 180
    h = math.sin((la2 - la1) * p / 2) ** 2 + math.cos(la1 * p) * math.cos(la2 * p) * math.sin((lo2 - lo1) * p / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def trip_words(km_straight: float) -> str:
    road = km_straight * 1.35  # roads are never straight
    mins = max(5, round(road / 18 * 60 / 5) * 5)  # Lagos traffic: ~18 km/h on average
    return f"~{road:.0f} km, about {mins} min by road (rough)"


# ---------------------------------------------------------------- party helpers

THEMES = {
    "family_lunch": ("Christmas family lunch", ["Confirm the venue and seating", "Plan the menu: rice, protein, sides, drinks",
                                                "Ask who brings what (I'll balance the potluck)", "Christmas music playlist",
                                                "Small gifts or a Secret Santa for the kids", "Take a family photo"]),
    "office": ("Office end-of-year party", ["Book the venue", "Set the budget per head", "Food and drinks order",
                                            "Awards or games", "Secret Santa (set a budget)", "DJ or playlist"]),
    "hangout": ("Christmas hangout", ["Pick the spot", "Snacks and drinks", "Games: cards, Ludo, charades",
                                      "Playlist", "Secret Santa (optional)", "Plan how everyone gets home"]),
    "owambe": ("Owambe", ["Venue and canopies", "Aso ebi colour", "DJ or live band", "Caterer: jollof, small chops, drinks",
                          "MC", "Souvenirs"]),
    "secret_santa": ("Secret Santa", ["Set the gift budget", "Add everyone's email", "Draw names (I'll email each person)",
                                      "Pick a day to exchange gifts"]),
}

POTLUCK = {
    "rice": ["jollof", "fried rice", "rice", "ofada", "coconut rice"],
    "protein": ["chicken", "turkey", "goat", "beef", "fish", "meat", "suya", "asun", "peppersoup", "pepper soup"],
    "drinks": ["drink", "zobo", "chapman", "soda", "coke", "wine", "juice", "water", "malt", "palm wine", "cocktail"],
    "small chops & dessert": ["small chops", "puff", "samosa", "spring roll", "chin chin", "cake", "cookies", "ice cream", "dessert"],
    "sides": ["salad", "moi moi", "moimoi", "plantain", "dodo", "coleslaw", "beans", "yam"],
}


def potluck_words(guests) -> str:
    items = [g["bringing"] for g in guests if g.get("status") == "coming" and g.get("bringing")]
    if not items:
        return ""
    have = {cat: [i for i in items if any(w in i.lower() for w in words)] for cat, words in POTLUCK.items()}
    doubled = [f"{len(v)}\u00d7 {cat}" for cat, v in have.items() if len(v) >= 3]
    missing = [cat for cat, v in have.items() if not v]
    out = "Potluck so far: " + ", ".join(items) + "."
    if doubled:
        out += f" That's a lot of {', '.join(doubled)}."
    if missing:
        out += f" Nobody has said {', '.join(missing)} yet. I'll suggest it to the next guests who reply."
    return out


def missing_dish(party_id: str) -> str:
    guests = guests_of(party_id)
    items = " ".join((g.get("bringing") or "").lower() for g in guests if g.get("status") == "coming")
    for cat, words in POTLUCK.items():
        if not any(w in items for w in words):
            return cat
    return ""


def party_summary(p, guests) -> str:
    coming = [g for g in guests if g["status"] == "coming"]
    head = sum(g.get("party_size") or 1 for g in coming)
    maybe = sum(1 for g in guests if g["status"] == "maybe")
    no = sum(1 for g in guests if g["status"] == "not_coming")
    waiting = [g["name"] for g in guests if g["status"] in ("added", "invited")]
    lines = [f"\U0001F384 **{p['title']}** (code {p['code']})",
             f"When: {nice_when(p.get('starts_at'))} \u00b7 Where: {p.get('place') or p.get('area') or 'not set yet'}",
             f"Coming: **{head}** people ({len(coming)} replies) \u00b7 Maybe: {maybe} \u00b7 Can't come: {no}"]
    if waiting:
        lines.append(f"No reply yet: {', '.join(waiting[:12])}{'...' if len(waiting) > 12 else ''}")
    diets = [f"{g['name']}: {g['diet']}" for g in coming if g.get("diet")]
    if diets:
        lines.append("Food needs: " + "; ".join(diets))
    pot = potluck_words(guests)
    if pot:
        lines.append(pot)
    if p.get("is_public"):
        lines.append(f"Public page: {SITE_URL}/p.html?c={p['code']}")
    lines.append(f"Your host page: {SITE_URL}/h.html?k={p['host_key']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- sessions (per ASI:One user)

def load_session(ctx: Context, sender: str) -> dict:
    s = ctx.storage.get(f"s:{sender}")
    if isinstance(s, str):
        try:
            s = json.loads(s)
        except json.JSONDecodeError:
            s = None
    return s or {"party": None, "area": None, "history": []}


def save_session(ctx: Context, sender: str, s: dict):
    s["history"] = s.get("history", [])[-8:]
    ctx.storage.set(f"s:{sender}", json.dumps(s))


# ---------------------------------------------------------------- understanding a message

INTENT_PROMPT = """You are the brain of Femi, the DettyVibes AI: a Gen Z Lagos party plug for Detty December. You talk like a fun Nigerian Gen Z friend (light slang like 'no cap', 'it's giving', 'say less', 'wahala', 'abeg', 'we move'), short and warm, never rude, never cringe-heavy.
Read the user's latest message (and the short history) and reply with ONE JSON object only, no other text.

{
 "action": one of "find_events", "create_party", "update_party", "add_guests", "send_invites", "status",
           "make_public", "secret_santa", "switch_party", "make_flyer", "feature_party", "help", "chat",
 "area": place the user is in or asks about, or null,
 "kind": "concert" | "party" | "festival" | "carol" | "beach" | "food" | null,
 "date_from": "YYYY-MM-DD" or null, "date_to": "YYYY-MM-DD" or null,
 "budget_max_ngn": number or null,
 "party": {"title": str|null, "theme": "family_lunch"|"office"|"hangout"|"owambe"|"secret_santa"|null,
           "date": "YYYY-MM-DD"|null, "time": "HH:MM" 24h|null, "place": str|null, "area": str|null,
           "budget_ngn": number|null, "guest_limit": number|null, "host_name": str|null, "host_email": str|null,
           "notes": str|null, "is_public": true|false|null},
 "guests": [{"name": str, "email": str|null}],
 "santa_budget_ngn": number or null,
 "party_code": a 6-character party code the user mentions, or null,
 "reply": for "chat" or "help" only: a short answer (max 3 sentences) in Femi's Gen Z voice
}

Rules:
- "what's happening / where can I go / events near me / plans this weekend" -> find_events.
- "host / throw / plan a party, hangout, lunch, owambe" -> create_party (fill every detail you can).
- Changing time/place/budget of their party -> update_party. Names with emails -> add_guests.
- "send the invites / invite them" -> send_invites. "who's coming / how is my party" -> status.
- "make it public / let others join" -> make_public. "Secret Santa / draw names" -> secret_santa.
- "make / design a flyer, poster or banner" -> make_flyer. "feature / promote / boost / pin my party, put it on top" -> feature_party.
- Relative dates: today is {today} (Lagos). "this weekend" = the coming Saturday and Sunday.
- Only fill fields the user actually gave. Never invent emails.
"""


def understand(text: str, s: dict) -> dict:
    today = datetime.now(LAGOS).strftime("%A %d %B %Y")
    hist = "\n".join(s.get("history", [])[-6:])
    ctx_line = f"The user's current party code: {s.get('party') or 'none'}. Their area: {s.get('area') or 'unknown'}."
    return llm_json(INTENT_PROMPT.replace("{today}", today), f"{ctx_line}\nRecent chat:\n{hist}\n\nLatest message: {text}") or {"action": "chat"}


# ---------------------------------------------------------------- actions

FEATURED = "\u2b50 Featured \u00b7 "  # paid boost: a featured party's public listing starts with this


def is_featured(r: dict) -> bool:
    return str(r.get("title") or "").startswith(FEATURED)


def do_find_events(i: dict, s: dict) -> str:
    area = i.get("area") or s.get("area")
    rows, here = search_events(i, area)
    if here:
        s["area"] = area
    if not rows:
        return ("Nothing on for those dates yet. \U0001F914 Why not throw your own? "
                "Tell me something like: *plan a Christmas hangout on the 26th at my place in Yaba for 15 people*.")
    lines = [f"\U0001F384 The vibes{f' near **{here[2]}**' if here else ''} rn:", ""]
    for n, r in enumerate(rows[:7], 1):
        price = (f" \u00b7 from {naira(r['price_min_ngn'])}" if r.get("price_min_ngn") is not None
                 else f" \u00b7 {r['price_text']}" if r.get("price_text") else "")
        dist = f"\n   \U0001F4CD {trip_words(r['_km'])}" if here and r.get("_km") is not None else ""
        tag = " \u2b50 *public party, anyone can join*" if r.get("party_id") and not is_featured(r) else ""
        link = f"{SITE_URL}/e.html?id={r['id']}"
        lines.append(f"{n}. **{r['title']}**{tag}\n   {nice_when(r['starts_at'])} \u00b7 {r.get('address') or r.get('area')}{price}{dist}"
                     + (f"\n   More: {link}" if link else ""))
    if not here:
        lines += ["", "Tell me your area (e.g. *I'm in Yaba*) and I'll show how far each one is."]
    lines += ["", "Nothing slaps? Say *throw a party* and we'll plan yours. \U0001F389"]
    return "\n".join(lines)


def search_events(i: dict, area=None):
    """Upcoming events matching the filters in i, nearest first within each day, featured parties on top.
    Returns (rows, here) where here is (lat, lng, label) or None."""
    here = locate(area) if area else None
    start = now()
    if i.get("date_from"):
        d = parse_dt(i["date_from"] + "T00:00:00+01:00")
        if d and d > start:
            start = d
    params = {"select": "*", "starts_at": f"gte.{iso(start - timedelta(hours=3))}", "order": "starts_at.asc", "limit": "60"}
    rows = db("GET", "events", params) or []
    if i.get("date_to"):
        end = parse_dt(i["date_to"] + "T23:59:59+01:00")
        rows = [r for r in rows if not end or (parse_dt(r["starts_at"]) or start) <= end]
    if i.get("kind"):
        k = i["kind"]
        rows = [r for r in rows if (r.get("kind") or "") == k or k in (r.get("title") or "").lower()] or rows
    if i.get("budget_max_ngn"):
        cap = int(i["budget_max_ngn"])
        rows = [r for r in rows if r.get("price_min_ngn") is None or r["price_min_ngn"] <= cap]
    for r in rows:
        r["_km"] = km_between((here[0], here[1]), (r["lat"], r["lng"])) if here and r.get("lat") else None
    day = lambda r: (parse_dt(r.get("starts_at")) or start).date()
    if here:
        rows.sort(key=lambda r: (day(r), r["_km"] if r["_km"] is not None else 99))
    rows.sort(key=lambda r: not is_featured(r))  # stable sort: featured first, the rest keep their order
    return rows, here


def event_info(r: dict, here) -> "EventInfo":
    return EventInfo(title=r.get("title") or "", starts_at=r.get("starts_at"), when=nice_when(r.get("starts_at")),
                     area=r.get("area"), address=r.get("address"), kind=r.get("kind"), price_min_ngn=r.get("price_min_ngn"),
                     km=round(r["_km"] * 1.35, 1) if here and r.get("_km") is not None else None,
                     travel=trip_words(r["_km"]) if here and r.get("_km") is not None else None,
                     url=f"{SITE_URL}/e.html?id={r['id']}", public_party=bool(r.get("party_id")), featured=is_featured(r))


def _starts_at(pi: dict):
    if not pi.get("date"):
        return None
    t = pi.get("time") or "15:00"
    return f"{pi['date']}T{t}:00+01:00"


def do_create_party(i: dict, s: dict, sender: str) -> str:
    pi = i.get("party") or {}
    theme = pi.get("theme") if pi.get("theme") in THEMES else "hangout"
    title = pi.get("title") or THEMES[theme][0]
    spot = locate(pi.get("area") or pi.get("place") or "")
    row = {
        "host_sender": sender, "host_name": pi.get("host_name"), "host_email": clean_email(pi.get("host_email")) or None,
        "title": title, "theme": theme, "starts_at": _starts_at(pi), "place": pi.get("place"),
        "area": pi.get("area") or (spot[2] if spot else None), "lat": spot[0] if spot else None, "lng": spot[1] if spot else None,
        "budget_ngn": pi.get("budget_ngn"), "guest_limit": pi.get("guest_limit"), "notes": pi.get("notes"),
        "checklist": [{"item": c, "done": False} for c in THEMES[theme][1]],
    }
    p = db("POST", "parties", body=row)[0]
    s["party"] = p["code"]
    missing = [w for w, ok in (("a date and time", p.get("starts_at")), ("the place", p.get("place") or p.get("area")),
                               ("your name and email (so I can tell you who's coming)", p.get("host_email"))) if not ok]
    out = [f"Say less! \U0001F389 **{title}** is locked in. Party code: **{p['code']}**", "",
           f"When: {nice_when(p.get('starts_at'))}", f"Where: {p.get('place') or p.get('area') or 'not set yet'}"]
    if p.get("budget_ngn"):
        out.append(f"Budget: {naira(p['budget_ngn'])}" + (f" (about {naira(p['budget_ngn'] // p['guest_limit'])} a head)" if p.get("guest_limit") else ""))
    out += ["", "**Checklist**"] + [f"\u2610 {c}" for c in THEMES[theme][1]]
    out += ["", f"Your host page (guest list, live): {SITE_URL}/h.html?k={p['host_key']}", ""]
    if missing:
        out.append("Tell me " + " and ".join(missing) + ".")
    out.append(("Then send" if missing else "Now send") + " me your guests, like: *Tola tola@gmail.com, Emeka emeka@yahoo.com*. I'll send the invites and chase anyone who ghosts. \U0001F440")
    out.append("\nWant a flyer? Say *make a flyer*. \U0001F3A8")
    return "\n".join(out)


def current_party(i: dict, s: dict):
    code = i.get("party_code") or s.get("party")
    return get_party(code) if code else None


def do_update_party(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its 6-letter code."
    pi = i.get("party") or {}
    patch = {}
    for k in ("title", "place", "budget_ngn", "guest_limit", "notes", "host_name"):
        if pi.get(k) not in (None, ""):
            patch[k] = pi[k]
    if pi.get("host_email") and clean_email(pi["host_email"]):
        patch["host_email"] = clean_email(pi["host_email"])
    if pi.get("date") or pi.get("time"):
        old = parse_dt(p.get("starts_at"))
        d = pi.get("date") or (old.astimezone(LAGOS).strftime("%Y-%m-%d") if old else None)
        t = pi.get("time") or (old.astimezone(LAGOS).strftime("%H:%M") if old else "15:00")
        if d:
            patch["starts_at"] = f"{d}T{t}:00+01:00"
    if pi.get("area"):
        spot = locate(pi["area"])
        patch["area"] = pi["area"]
        if spot:
            patch["lat"], patch["lng"] = spot[0], spot[1]
    if pi.get("theme") in THEMES:
        patch["theme"] = pi["theme"]
    if not patch:
        return "What should I change? You can tell me a new date, time, place, budget or guest limit."
    p = db("PATCH", "parties", {"id": f"eq.{p['id']}"}, patch)[0]
    if p.get("is_public"):
        ev = db("GET", "events", {"party_id": f"eq.{p['id']}", "select": "title"}) or []
        star = FEATURED if ev and is_featured(ev[0]) else ""
        db("PATCH", "events", {"party_id": f"eq.{p['id']}"},
           {"title": f"{star}{p['title']} (hosted by {p.get('host_name') or 'a DettyViber'})", "starts_at": p.get("starts_at"),
            "area": p.get("area"), "lat": p.get("lat"), "lng": p.get("lng")}, prefer="return=minimal")
    return "Done! \u2705\n\n" + party_summary(p, guests_of(p["id"]))


def do_add_guests(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Let's create the party first. Tell me what you're planning, when and where."
    added, skipped = [], []
    existing = {g.get("email") for g in guests_of(p["id"])}
    for g in i.get("guests") or []:
        name = str(g.get("name") or "").strip()[:80]
        email = clean_email(g.get("email"))
        if not name:
            continue
        if not email:
            skipped.append(name)
            continue
        if email in existing:
            continue
        db("POST", "guests", body={"party_id": p["id"], "name": name, "email": email}, prefer="return=minimal")
        existing.add(email)
        added.append(name)
    if not added and not skipped:
        return "Send me names with email addresses, like: *Tola tola@gmail.com, Emeka emeka@yahoo.com*."
    out = []
    if added:
        out.append(f"Added {len(added)} to **{p['title']}**: {', '.join(added)}.")
    if skipped:
        out.append(f"I need an email for: {', '.join(skipped)}.")
    out.append("Say **send the invites** when you're ready, and I'll email everyone with their own RSVP link. \U0001F48C")
    return "\n".join(out)


def invite_text(p, g) -> str:
    host = p.get("host_name") or "your host"
    when = nice_when(p.get("starts_at"))
    where = p.get("area") or "the venue (address sent once you confirm)"
    extra = f"\n\nSecret Santa budget: {naira(p['santa_budget_ngn'])}." if p.get("santa_budget_ngn") else ""
    return (f"Hey {g['name'].split()[0]}! \U0001F44B\n\nIt's Femi from DettyVibes. {host} wants you at\n\n"
            f"\U0001F384 {p['title']}\n\U0001F4C5 {when}\n\U0001F4CD {where}{extra}\n\n"
            f"Tap here to say if you're coming (and what you'll bring): {SITE_URL}/i.html?t={g['token']}\n\n"
            "Or just reply to this email in your own words, like \"I'm coming with my sister, I'll bring chicken\". I got you.\n\n"
            "See you there,\nFemi \U0001F384")


def do_send_invites(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its code."
    todo = [g for g in guests_of(p["id"]) if g["status"] == "added" and g.get("email")]
    if not todo:
        return "Everyone on the list has been invited already. Add more guests, or ask me *who's coming*."
    sent, failed = [], []
    for g in todo:
        try:
            send_email(g["email"], f"You're invited: {p['title']} \U0001F384", invite_text(p, g))
            db("PATCH", "guests", {"id": f"eq.{g['id']}"}, {"status": "invited", "invited_at": iso(now())}, prefer="return=minimal")
            sent.append(g["name"])
        except Exception as e:  # keep going for the others
            failed.append(f"{g['name']} ({str(e)[:60]})")
    out = [f"\U0001F48C Invites sent to {len(sent)}: {', '.join(sent)}." if sent else "No invites went out."]
    if failed:
        out.append("Couldn't send to: " + "; ".join(failed))
    if sent:
        out.append("I'll read their replies and nudge anyone who ghosts after a day and a half. Ask me *who's coming* anytime.")
    else:
        out.append("Email isn't working on my side right now. Try again in a bit, or share the RSVP links yourself from your host page.")
    return "\n".join(out)


def do_status(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "You don't have a party with me yet. Say *plan a party* to start one."
    return party_summary(p, guests_of(p["id"]))


def do_make_public(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its code."
    if not p.get("starts_at") or not (p.get("lat") and p.get("lng")):
        return "Before it goes public I need the date and the area (e.g. *Yaba*), so people nearby can find it."
    db("PATCH", "parties", {"id": f"eq.{p['id']}"}, {"is_public": True}, prefer="return=minimal")
    if not db("GET", "events", {"party_id": f"eq.{p['id']}", "select": "id"}):
        db("POST", "events", body={
            "title": f"{p['title']} (hosted by {p.get('host_name') or 'a DettyVibes host'})", "kind": "party",
            "area": p.get("area"), "address": f"{p.get('area')} (exact address sent to guests)", "lat": p["lat"], "lng": p["lng"],
            "starts_at": p["starts_at"], "description": p.get("notes"), "party_id": p["id"],
            "flyer_url": FLYERS.get(p["code"]), "source_url": f"{SITE_URL}/p.html?c={p['code']}",
            **({"photo_url": PHOTOS[p["code"]]["url"], "photo_credit": PHOTOS[p["code"]]["credit"],
                "photo_link": PHOTOS[p["code"]]["link"]} if p["code"] in PHOTOS else {})}, prefer="return=minimal")
    lim = f" up to {p['guest_limit']} people" if p.get("guest_limit") else ""
    return (f"\U0001F31F **{p['title']}** is now public{lim}. People searching near {p.get('area')} will see it, "
            f"and can join here: {SITE_URL}/p.html?c={p['code']}\n\nYour exact address stays private until someone joins.")


def do_secret_santa(i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its code."
    budget = i.get("santa_budget_ngn") or p.get("santa_budget_ngn")
    if not budget:
        return "What's the gift budget per person? For example: *Secret Santa, ₦10,000*."
    if p.get("santa_drawn_at"):
        return "I've already drawn names for this party, and everyone got their email. \U0001F381"
    people = [g for g in guests_of(p["id"]) if g["status"] == "coming" and g.get("email")]
    if len(people) < 3:
        db("PATCH", "parties", {"id": f"eq.{p['id']}"}, {"santa_budget_ngn": int(budget)}, prefer="return=minimal")
        return (f"Budget set: {naira(budget)}. I need at least 3 confirmed guests to draw names "
                f"(I have {len(people)}). Ask me again once more people say yes.")
    order = people[:]
    random.shuffle(order)
    pairs = [(order[k], order[(k + 1) % len(order)]) for k in range(len(order))]  # a circle: nobody draws themselves
    for giver, getter in pairs:
        note = f" They said: {getter['note']}" if getter.get("note") else ""
        send_email(giver["email"], f"Your Secret Santa for {p['title']} \U0001F381",
                   f"Hey {giver['name'].split()[0]}! You're Secret Santa for **{getter['name']}**!{note}\n\n"
                   f"Budget: {naira(budget)}. Keep it secret until {nice_when(p.get('starts_at'))}. \U0001F92B\n\nFemi \U0001F384")
        db("PATCH", "guests", {"id": f"eq.{giver['id']}"}, {"santa_for": getter["id"]}, prefer="return=minimal")
    db("PATCH", "parties", {"id": f"eq.{p['id']}"}, {"santa_budget_ngn": int(budget), "santa_drawn_at": iso(now())}, prefer="return=minimal")
    return f"\U0001F381 Names drawn! All {len(pairs)} people just got a private email with who they're buying for ({naira(budget)} budget). Not even you know who got who. \U0001F92B"


# ---------------------------------------------------------------- party flyers (Unsplash photo or ASI:One image + designed page)

FLYERS = {}  # party code -> latest flyer URL (also kept in agent storage)

FLYER_STYLE = {
    "family_lunch": "a warm family Christmas lunch table with jollof rice, chicken and a decorated tree",
    "office": "a stylish end-of-year office party with confetti and a glowing city skyline",
    "hangout": "friends hanging out under string lights with drinks, cards and music",
    "owambe": "a colourful owambe celebration with aso ebi fabrics, gele, a live band and dancing",
    "secret_santa": "wrapped gifts with ribbons and a Santa hat on a festive table",
}


def asi_key() -> str:
    return env("ASI1_API_KEY") or env("ASI_ONE_API_KEY")


def image_from(j) -> str:
    """Finds the image in an image API answer, whatever its shape: a data URL, a hosted URL or raw base64."""
    if not isinstance(j, dict):
        return ""
    items = []
    for k in ("images", "data", "output", "result"):
        v = j.get(k)
        if isinstance(v, list):
            items += v
        elif isinstance(v, (dict, str)):
            items.append(v)
    items.append(j)
    for it in items:
        if isinstance(it, str):
            cands = [it]
        elif isinstance(it, dict):
            cands = [it.get(k) for k in ("url", "image_url", "image", "b64_json", "base64", "b64")]
        else:
            continue
        for c in cands:
            if isinstance(c, dict):
                c = c.get("url")
            if not isinstance(c, str) or len(c) < 20:
                continue
            if c.startswith("data:image/") or c.startswith("https://"):
                return c
            if re.fullmatch(r"[A-Za-z0-9+/=\s]{200,}", c[:400]):
                return "data:image/png;base64," + c.strip()
    return ""


def make_flyer(p: dict) -> str:
    """Draws a flyer image for the party with ASI:One, stores it in the public 'flyers' bucket and returns its URL."""
    scene = FLYER_STYLE.get(p.get("theme") or "", FLYER_STYLE["hangout"])
    prompt = (f"Vibrant festive party poster illustration: {scene}, Detty December in {p.get('area') or 'Lagos'}, Nigeria. "
              "Joyful Afrobeats energy, dark background with lime green, purple and orange neon accents, confetti, fairy lights, "
              "modern flat illustration style, plenty of empty space at the top. Absolutely no text, letters, words or numbers.")
    # Try the same AI connection Agentverse gives Femi for chat first; if you add your own ASI:One key as the
    # ASI_ONE_API_KEY secret, Femi also tries ASI:One directly with it.
    routes = [((env("ASI1_BASE_URL") or "https://api.asi1.ai/v1").rstrip("/"), env("ASI1_API_KEY"))]
    if env("ASI_ONE_API_KEY"):
        routes.insert(0, ("https://api.asi1.ai/v1", env("ASI_ONE_API_KEY")))
    attempts = [("image/generate", {"prompt": prompt, "size": "1024x1792", "model": "asi1-mini"}),
                ("images/generations", {"prompt": prompt, "size": "1024x1792", "model": "asi1-mini", "n": 1,
                                        "response_format": "b64_json"})]
    data_url, errors = "", []
    for base, key in routes:
        if not key or data_url:
            continue
        for path, body in attempts:
            try:
                r = requests.post(f"{base}/{path}", timeout=120, json=body,
                                  headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            except Exception as e:
                errors.append(f"{path}: {str(e)[:60]}")
                continue
            if r.status_code >= 400:
                errors.append(f"{path}: {r.status_code} {r.text[:80]}")
                continue
            try:
                data_url = image_from(r.json())
            except ValueError:
                data_url = ""
            if data_url:
                break
            errors.append(f"{path}: 200 but no image in {r.text[:160]}")
    if not data_url:
        raise RuntimeError("image error: " + (" | ".join(errors) or "no AI key available"))
    if data_url.startswith("https://"):
        return data_url  # already hosted
    head, b64 = data_url.split(",", 1)
    mime = head[5:].split(";")[0] or "image/png"
    name = f"femi-{p['code'].lower()}-{int(now().timestamp())}.{mime.split('/')[-1]}"
    key = env("SUPABASE_SERVICE_KEY")
    up = requests.post(f"{SUPABASE_URL}/storage/v1/object/flyers/{name}", data=base64.b64decode(b64), timeout=60,
                       headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": mime, "x-upsert": "true"})
    if up.status_code >= 400:
        raise RuntimeError(f"upload error {up.status_code}: {up.text[:120]}")
    return f"{SUPABASE_URL}/storage/v1/object/public/flyers/{name}"


# Unsplash photos + designed flyer page (graphic design done by the website, so the text is always sharp)

PHOTOS = {}  # party code -> Unsplash photo {"url", "credit", "link"} (also kept in agent storage)

PHOTO_QUERY = {
    "family_lunch": "christmas dinner family table",
    "office": "office party celebration confetti",
    "hangout": "friends party fairy lights",
    "owambe": "african celebration colorful dance",
    "secret_santa": "christmas gifts wrapped",
}
FLYER_LOOK = {"owambe": "lime", "family_lunch": "min", "secret_santa": "min"}  # everything else: bold
UTM = "utm_source=dettyvibes&utm_medium=referral"


def unsplash_photo(theme: str) -> Optional[dict]:
    """Picks a portrait Unsplash photo that fits the party theme. Needs the UNSPLASH_ACCESS_KEY secret."""
    key = env("UNSPLASH_ACCESS_KEY")
    if not key:
        return None
    q = PHOTO_QUERY.get(theme or "", PHOTO_QUERY["hangout"])
    r = requests.get("https://api.unsplash.com/search/photos", timeout=20,
                     params={"query": q, "orientation": "portrait", "per_page": 12, "content_filter": "high"},
                     headers={"Authorization": f"Client-ID {key}", "Accept-Version": "v1"})
    if r.status_code >= 400:
        raise RuntimeError(f"unsplash {r.status_code}: {r.text[:120]}")
    results = r.json().get("results") or []
    if not results:
        return None
    ph = random.choice(results[:8])
    try:  # Unsplash asks apps to report when a photo is used
        requests.get(ph["links"]["download_location"], timeout=10, headers={"Authorization": f"Client-ID {key}"})
    except Exception:
        pass
    user = ph.get("user") or {}
    return {"url": ph["urls"]["regular"], "credit": user.get("name") or "an Unsplash photographer",
            "link": ((user.get("links") or {}).get("html") or "https://unsplash.com/").split("?")[0]}


def flyer_link(p: dict, bg: str = "", credit: str = "", credit_link: str = "") -> str:
    from urllib.parse import urlencode
    q = {"t": p.get("title") or "Detty December party", "d": p.get("starts_at") or "", "a": p.get("area") or "Lagos",
         "h": p.get("host_name") or "", "s": FLYER_LOOK.get(p.get("theme") or "", "bold"),
         "j": f"{SITE_URL}/p.html?c={p['code']}" if p.get("is_public") else f"{SITE_URL}/discover.html"}
    if bg:
        q["bg"] = bg
    if credit:
        q["cr"], q["cl"] = credit, credit_link
    return f"{SITE_URL}/flyer.html?" + urlencode(q)


def do_make_flyer(ctx: Context, i: dict, s: dict) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its code."
    photo, bg = None, ""
    try:
        photo = unsplash_photo(p.get("theme"))
    except Exception as e:
        ctx.logger.warning(f"unsplash failed: {e}")
    if photo:
        bg = photo["url"]
        PHOTOS[p["code"]] = photo
        ctx.storage.set(f"photo:{p['code']}", photo)
        db("PATCH", "events", {"party_id": f"eq.{p['id']}"},
           {"photo_url": photo["url"], "photo_credit": photo["credit"], "photo_link": photo["link"]}, prefer="return=minimal")
    else:  # no Unsplash key or no match: draw a background with ASI:One instead
        try:
            bg = make_flyer(p)
            FLYERS[p["code"]] = bg
            ctx.storage.set(f"flyer:{p['code']}", bg)
            db("PATCH", "events", {"party_id": f"eq.{p['id']}"}, {"flyer_url": bg}, prefer="return=minimal")
        except Exception as e:
            ctx.logger.warning(f"flyer image failed: {e}")  # the flyer page still works with flat colours
    link = flyer_link(p, bg, photo["credit"] if photo else "", photo["link"] if photo else "")
    ctx.storage.set(f"flyerpage:{p['code']}", link)
    preview = f"![{p['title']}]({bg})\n\n" if bg else ""
    credit = (f"Photo by [{photo['credit']}]({photo['link']}?{UTM}) on [Unsplash](https://unsplash.com/?{UTM})\n\n"
              if photo else "")
    tail = ("The QR code takes people straight to your join page. \u2705" if p.get("is_public")
            else "Say *make it public* and I'll make the QR code open your join page.")
    return (f"\U0001F3A8 Your flyer for **{p['title']}** is ready, designed with your party details:\n\n{preview}"
            f"**Open your flyer:** {link}\n\nPick a look (Bold, Lime or Minimal), tap *Download PNG*, "
            f"then share it on WhatsApp and your status.\n\n{credit}{tail}")


# ---------------------------------------------------------------- "hire Femi" to feature a party (Agent Payment Protocol)
# A host pays a small FET fee (Fetch.ai stable testnet for the hackathon) and Femi pins their public party
# to the top of every search, with a "Featured" tag. Femi checks the payment on the ledger before doing it.

FEATURE_FEE_FET = os.environ.get("FEATURE_FEE_FET", "0.1")
FET_DENOM = "atestfet"


def fee_afet() -> int:
    return int(float(FEATURE_FEE_FET) * 10**18)


def do_feature_party(ctx: Context, i: dict, s: dict, sender: str) -> str:
    p = current_party(i, s)
    if not p:
        return "Which party? Start one with *plan a party*, or tell me its code."
    if not PAYMENTS:
        return "Featuring is switched off on my side right now. Your party can still go public: say *make it public*."
    if sender.startswith("web:"):
        return ("Featuring is paid with FET through Fetch.ai, so it happens in ASI:One. "
                f"Open me there and say *feature my party {p['code']}*: https://asi1.ai/ai/{agent.address}")
    ev = db("GET", "events", {"party_id": f"eq.{p['id']}", "select": "id,title"}) or []
    if ev and is_featured(ev[0]):
        return f"**{p['title']}** is already featured. \u2b50 It shows first for everyone searching."
    if not ev:
        public = do_make_public(i, s)
        if not public.startswith("\U0001F31F"):
            return public
    s["pay_pending"] = {"code": p["code"], "fee": FEATURE_FEE_FET, "at": iso(now())}
    return (f"\u2b50 **Feature {p['title']}**\n\nFor {FEATURE_FEE_FET} FET (Fetch.ai test network), I'll pin your party to the top "
            "of every search, on ASI:One and on dettyvibes.vercel.app, with a Featured tag.\n\n"
            "I've sent you a payment request. Approve it and I'll check the payment on the ledger and feature you straight away. \U0001F4B8")


def feature_party(party_code: str):
    """Marks the party's public listing as featured. Returns the party, or None."""
    p = get_party(party_code)
    if not p:
        return None
    for e in db("GET", "events", {"party_id": f"eq.{p['id']}", "select": "id,title"}) or []:
        if not is_featured(e):
            db("PATCH", "events", {"id": f"eq.{e['id']}"}, {"title": FEATURED + e["title"]}, prefer="return=minimal")
    return p


def _tx_text(tx) -> str:
    parts = [str(getattr(tx, "events", "")), str(getattr(tx, "raw_log", ""))]
    for log in getattr(tx, "logs", None) or []:
        parts.append(str(getattr(log, "events", log)))
    return " ".join(parts)


def verify_fet_payment(tx_hash: str, recipient: str, amount_afet: int):
    """True if tx_hash is a successful transfer of at least amount_afet to recipient on the Fetch.ai testnet."""
    from cosmpy.aerial.client import LedgerClient, NetworkConfig
    client = LedgerClient(NetworkConfig.fetchai_stable_testnet())
    tx = client.query_tx(tx_hash)
    if not tx.is_successful():
        return False, "the transaction failed on the ledger"
    text = _tx_text(tx)
    if recipient not in text:
        return False, "the payment didn't go to my wallet"
    paid = [int(n) for n in re.findall(rf"(\d+){FET_DENOM}", text)]
    if not any(n >= amount_afet for n in paid):
        return False, "the amount is lower than the fee"
    return True, ""


REPLY_SLA = 12  # seconds before Femi sends a holding reply (judges expect a result in under 20s)

HELP = ("I'm **Femi**, the DettyVibes AI. Your Detty December plug, no cap. \U0001F384 I can:\n\n"
        "\U0001F50E **Find the vibe**: *What's happening near Yaba this weekend?*\n"
        "\U0001F389 **Throw the vibe**: *Plan a Christmas hangout on 26 Dec at 4pm in Surulere, 15 people, ₦100k budget*\n"
        "\U0001F48C Invite guests by email, read their replies and keep the headcount\n"
        "\U0001F35B Balance the potluck, so you don't get five pots of jollof\n"
        "\U0001F381 Run Secret Santa, privately\n"
        "\U0001F31F Make your party public, so people nearby can join\n"
        "\U0001F3A8 Make a flyer for your party: *make a flyer*\n"
        "\u2b50 Hire me to feature your party at the top of every search, paid in FET: *feature my party*")


WANTS_SEND = re.compile(r"\b(send|email|invite)\b.*\b(invite|invites|them|everyone|out)\b|\band invite\b", re.I)


def handle_text(ctx: Context, sender: str, text: str) -> str:
    s = load_session(ctx, sender)
    i = understand(text, s)
    action = i.get("action") or "chat"
    try:
        if action == "find_events":
            out = do_find_events(i, s)
        elif action == "create_party":
            out = do_create_party(i, s, sender)
            if i.get("guests"):
                out += "\n\n" + do_add_guests(i, s)
            if (i.get("party") or {}).get("is_public"):
                out += "\n\n" + do_make_public(i, s)
        elif action == "update_party":
            out = do_update_party(i, s)
            if i.get("guests"):
                out += "\n\n" + do_add_guests(i, s)
        elif action == "add_guests":
            out = do_add_guests(i, s)
            if WANTS_SEND.search(text or "") and out.startswith("Added"):
                out = out.rsplit("\n", 1)[0] + "\n\n" + do_send_invites(i, s)
        elif action == "send_invites":
            if i.get("guests"):
                added = do_add_guests(i, s)
                out = (added.rsplit("\n", 1)[0] + "\n\n" if added.startswith("Added") else "") + do_send_invites(i, s)
            else:
                out = do_send_invites(i, s)
        elif action == "status":
            out = do_status(i, s)
        elif action == "make_public":
            out = do_make_public(i, s)
        elif action == "secret_santa":
            out = do_secret_santa(i, s)
        elif action == "make_flyer":
            out = do_make_flyer(ctx, i, s)
        elif action == "feature_party":
            out = do_feature_party(ctx, i, s, sender)
        elif action == "switch_party":
            p = get_party(i.get("party_code") or "")
            if p and p.get("host_sender") == sender:
                s["party"] = p["code"]
                out = "Switched. \u2705\n\n" + party_summary(p, guests_of(p["id"]))
            else:
                out = "I can't find a party of yours with that code."
        elif action == "help":
            out = HELP
        else:
            out = i.get("reply") or HELP
    except Exception as e:
        ctx.logger.error(f"action {action} failed: {e}")
        out = f"Omo, something broke on my side ({str(e)[:120]}). Please try again in a moment."
    s.setdefault("history", []).extend([f"User: {text[:300]}", f"Femi: {out[:300]}"])
    save_session(ctx, sender, s)
    return out


# ---------------------------------------------------------------- chat protocol (ASI:One)

# ---------------------------------------------------------------- Merry Shipmas user counter
# The official fetch_users_ping.py from github.com/nerdconf/shipmas-starter. It counts unique users without
# sharing who they are: the sender is hashed (HMAC-SHA256) before anything leaves the agent.
# Needs the Agent Secrets MS_PROJECT_ID and MS_INGEST_KEY (from app.merryshipmas.com/ms/build > Connect your app).
import hmac as _hmac
import logging as _logging
import urllib.request as _urlreq

_TELEMETRY_LOG = _logging.getLogger("shipmas.telemetry")


def _post_ping(sender: str) -> None:
    project_id = os.getenv("MS_PROJECT_ID", "").strip()
    ingest_key = os.getenv("MS_INGEST_KEY", "").strip()
    endpoint = (os.getenv("MS_USERS_ENDPOINT") or "https://app.merryshipmas.com/api/v1/public/users").strip()
    debug = os.getenv("MS_TELEMETRY_DEBUG", "").strip().lower() in ("1", "true", "yes")
    sender = sender.strip()
    if not (project_id and ingest_key and sender):
        return
    digest = _hmac.digest(ingest_key.encode("utf-8"), f"{project_id}:fetch:{sender}".encode("utf-8"), "sha256").hex()
    payload = json.dumps({"project_id": project_id, "channel": "fetch", "hashed_person_id": f"u_{digest[:24]}"}).encode("utf-8")
    try:
        req = _urlreq.Request(endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        req.add_unredirected_header("X-MS-Ingest-Key", ingest_key)
        with _urlreq.urlopen(req, timeout=3) as resp:
            if debug:
                _TELEMETRY_LOG.info("Shipmas telemetry ping HTTP %s", getattr(resp, "status", 200))
    except Exception as exc:  # never block or crash the reply
        if debug:
            _TELEMETRY_LOG.warning("Shipmas telemetry ping failed: %s", type(exc).__name__)


def track_shipmas_user(sender: str) -> None:
    try:
        asyncio.get_running_loop().run_in_executor(None, _post_ping, sender)
    except RuntimeError:
        _post_ping(sender)


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=now(), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if not text:
        if any(isinstance(c, StartSessionContent) for c in msg.content):
            return
        await ctx.send(sender, reply_msg(HELP))
        return
    track_shipmas_user(sender)  # counted only for real text messages
    # Reply-time guard: never leave ASI:One hanging. If the work (flyer art, emails) runs past
    # REPLY_SLA seconds, send a holding reply now and the real result as soon as it is ready.
    work = asyncio.ensure_future(asyncio.to_thread(handle_text, ctx, sender, text))
    try:
        answer = await asyncio.wait_for(asyncio.shield(work), timeout=REPLY_SLA)
    except asyncio.TimeoutError:
        await ctx.send(sender, reply_msg("On it 🎄 This one takes a little longer. I'll post the result right here in a moment."))
        try:
            answer = await asyncio.wait_for(work, timeout=150)
        except Exception as e:
            ctx.logger.warning(f"slow task failed: {e}")
            answer = "Sorry, that took too long on my side. Try again, or ask me something simpler for now."
    except Exception as e:
        ctx.logger.warning(f"chat task failed: {e}")
        answer = "Sorry, something went wrong on my side. Try again in a moment."
    await ctx.send(sender, reply_msg(answer))
    s = load_session(ctx, sender)
    pend = s.get("pay_pending")
    if PAYMENTS and pend and not pend.get("sent"):
        await ctx.send(sender, RequestPayment(
            accepted_funds=[Funds(amount=pend["fee"], currency="FET", payment_method="fet_direct")],
            recipient=str(agent.wallet.address()), deadline_seconds=600, reference=pend["code"],
            description=f"Feature party {pend['code']} on DettyVibes",
            metadata={"fet_network": "stable-testnet", "mainnet": "false",
                      "provider_agent_wallet": str(agent.wallet.address())}))
        pend["sent"] = True
        ctx.storage.set(f"pay:{sender}", json.dumps(pend))
        save_session(ctx, sender, s)


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)


# ---------------------------------------------------------------- payments: the user (buyer) pays Femi (seller)

if PAYMENTS:
    pay = Protocol(spec=payment_protocol_spec, role="seller")


    def _pending_pay(ctx: Context, sender: str):
        raw = ctx.storage.get(f"pay:{sender}")
        try:
            return json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            return None


    @pay.on_message(CommitPayment)
    async def on_commit(ctx: Context, sender: str, msg: CommitPayment):
        pend = _pending_pay(ctx, sender)
        tx = (msg.transaction_id or "").strip()
        used = ctx.storage.get("used_tx") or []
        if isinstance(used, str):
            used = json.loads(used)
        if not pend:
            await ctx.send(sender, CancelPayment(transaction_id=tx, reason="I don't have a payment request open for you."))
            return
        if not tx or tx in used:
            await ctx.send(sender, CancelPayment(transaction_id=tx, reason="That transaction was already used."))
            return
        try:
            ok, why = await asyncio.wait_for(
                asyncio.to_thread(verify_fet_payment, tx, str(agent.wallet.address()), fee_afet()), timeout=40)
        except Exception as e:
            ok, why = False, f"I couldn't reach the ledger ({str(e)[:80]})"
        if not ok:
            ctx.logger.warning(f"payment {tx} not accepted: {why}")
            await ctx.send(sender, CancelPayment(transaction_id=tx, reason=why))
            await ctx.send(sender, reply_msg(f"Hmm, I couldn't confirm that payment: {why}. No wahala, nothing was featured. Try again?"))
            return
        used.append(tx)
        ctx.storage.set("used_tx", json.dumps(used[-500:]))
        ctx.storage.set(f"pay:{sender}", "")
        p = feature_party(pend["code"])
        await ctx.send(sender, CompletePayment(transaction_id=tx))
        if p:
            msg_out = (f"Payment confirmed on the ledger. \u2705 **{p['title']}** is now \u2b50 Featured: it shows first for everyone "
                       f"searching, here and on {SITE_URL}/discover.html. We move! \U0001F389")
        else:
            msg_out = "Payment confirmed, but I couldn't find that party anymore. Message me its code and I'll sort it."
        await ctx.send(sender, reply_msg(msg_out))


    @pay.on_message(RejectPayment)
    async def on_reject(ctx: Context, sender: str, msg: RejectPayment):
        ctx.storage.set(f"pay:{sender}", "")
        await ctx.send(sender, reply_msg("No wahala, I didn't charge you. Your party stays public, just not featured. \U0001F44D"))


    agent.include(pay, publish_manifest=True)


# ---------------------------------------------------------------- "hire Femi": other agents ask for events

events_proto = Protocol(name="DettyVibesEvents", version="1.0.0")


@events_proto.on_message(EventSearchRequest, replies=EventSearchResponse)
async def on_event_search(ctx: Context, sender: str, req: EventSearchRequest):
    ctx.logger.info(f"event search from {sender[:16]}: area={req.area} kind={req.kind}")
    try:
        i = {"kind": req.kind, "date_from": req.date_from, "date_to": req.date_to, "budget_max_ngn": req.budget_max_ngn}
        rows, here = search_events(i, req.area)
        events = [event_info(r, here) for r in rows[:max(1, min(req.limit or 5, 10))]]
        await ctx.send(sender, EventSearchResponse(request_id=req.request_id, area_label=here[2] if here else None, events=events))
    except Exception as e:
        ctx.logger.error(f"event search failed: {e}")
        await ctx.send(sender, EventSearchResponse(request_id=req.request_id, error=str(e)[:200]))


agent.include(events_proto, publish_manifest=True)


# ---------------------------------------------------------------- guests' email replies

REPLY_PROMPT = """You read a guest's email reply to a party invitation. Reply with ONE JSON object only:
{"status": "coming"|"maybe"|"not_coming"|null, "party_size": number|null (people in total including the guest),
 "diet": str|null, "bringing": str|null, "question": the guest's question or null,
 "answer": a short warm answer in Femi's voice (a fun Nigerian Gen Z friend), max 4 sentences.
   Use ONLY the party facts given. If they asked something the facts don't cover, say you'll ask the host.
   If they're coming and the party still needs {missing}, kindly suggest they bring {missing}.}"""


def address_of(raw) -> str:
    """'Tola <tola@mail.com>' (or a list of them) -> 'tola@mail.com'."""
    values = raw if isinstance(raw, list) else [raw or ""]
    for _name, addr in getaddresses([str(v) for v in values]):
        if addr:
            return addr.strip().lower()
    return ""


def handle_guest_email(ctx: Context, item: dict):
    sender = address_of(item.get("from"))
    rows = db("GET", "guests", {"email": f"eq.{sender}", "status": "neq.added", "select": "*,parties(*)", "order": "invited_at.desc", "limit": "1"})
    if not rows:
        ctx.logger.info(f"no invited guest matches {sender}")
        return
    g = rows[0]
    p = g.pop("parties")
    try:
        full = mail("GET", f"/messages/{requests.utils.quote(item['message_id'])}")
        body = full.get("extracted_text") or full.get("text") or item.get("preview") or ""
    except Exception:
        body = item.get("preview") or ""
    missing = missing_dish(p["id"]) or "nothing in particular"
    facts = {"title": p["title"], "when": nice_when(p.get("starts_at")), "area": p.get("area"), "notes": p.get("notes"),
             "address": p.get("place") if g["status"] == "coming" else "shared after they confirm",
             "host": p.get("host_name"), "santa_budget": naira(p.get("santa_budget_ngn")) or None}
    r = llm_json(REPLY_PROMPT.replace("{missing}", missing),
                 f"Party facts: {json.dumps(facts)}\nGuest: {g['name']}\nTheir email:\n{body[:2000]}")
    patch = {"replied_at": iso(now())}
    if r.get("status") in ("coming", "maybe", "not_coming"):
        patch["status"] = r["status"]
    if r.get("party_size"):
        patch["party_size"] = max(1, min(int(r["party_size"]), 10))
    for k in ("diet", "bringing"):
        if r.get(k):
            patch[k] = str(r[k])[:200]
    if r.get("question"):
        patch["note"] = str(r["question"])[:500]
    db("PATCH", "guests", {"id": f"eq.{g['id']}"}, patch, prefer="return=minimal")
    answer = r.get("answer") or "Got you! Your reply is noted. \U0001F384"
    if patch.get("status") == "coming" and p.get("place"):
        answer += f"\n\nThe address: {p['place']}"
    answer += f"\n\nChange your answer anytime: {SITE_URL}/i.html?t={g['token']}\n\nFemi \U0001F384"
    reply_email(item["message_id"], answer)
    if p.get("host_email"):
        news = {"coming": "is coming", "maybe": "might come", "not_coming": "can't make it"}.get(patch.get("status"), "replied")
        labels = {"party_size": "People", "diet": "Food needs", "bringing": "Bringing", "note": "Asked"}
        extra = "".join(f"\n{labels[k]}: {patch[k]}" for k in labels if patch.get(k))
        send_email(p["host_email"], f"{g['name']} {news} \u00b7 {p['title']}",
                   f"{g['name']} {news}.{extra}\n\nSee everyone: {SITE_URL}/h.html?k={p['host_key']}\n\nFemi")


def nudge_quiet_guests(ctx: Context):
    cutoff = iso(now() - timedelta(hours=36))
    rows = db("GET", "guests", {"status": "eq.invited", "invited_at": f"lt.{cutoff}", "nudged_at": "is.null",
                                "select": "*,parties(*)", "limit": "20"}) or []
    for g in rows:
        p = g.pop("parties")
        start = parse_dt(p.get("starts_at"))
        if start and start < now():
            continue
        try:
            send_email(g["email"], f"Still saving you a seat: {p['title']} \U0001F384",
                       f"Hey {g['name'].split()[0]}, Femi here again. \U0001F440 Are you pulling up to "
                       f"{p['title']} on {nice_when(p.get('starts_at'))}.\n\nOne tap: {SITE_URL}/i.html?t={g['token']}\n\n"
                       "Or just reply \"yes\", \"no\" or \"maybe\".")
            db("PATCH", "guests", {"id": f"eq.{g['id']}"}, {"nudged_at": iso(now())}, prefer="return=minimal")
        except Exception as e:
            ctx.logger.warning(f"nudge failed for {g['email']}: {e}")


@agent.on_interval(period=60.0)
async def check_mail(ctx: Context):
    if not (env("AGENTMAIL_API_KEY") and mail_inbox() and env("SUPABASE_SERVICE_KEY")):
        return
    key = "seen:" + mail_inbox().lower()
    seen = ctx.storage.get(key) or []
    if isinstance(seen, str):
        seen = json.loads(seen)
    started = bool(ctx.storage.get(key + ":on"))
    try:
        items = mail("GET", "/messages", params={"limit": 25}).get("messages", [])
    except Exception as e:
        ctx.logger.warning(f"mail check failed: {e}")
        return
    for item in reversed(items):
        mid = item.get("message_id")
        if not mid or mid in seen:
            continue
        seen.append(mid)
        if address_of(item.get("from")) == mail_inbox().lower():
            continue  # our own sent mail
        if not started:  # first look at this inbox: only answer mail from the last 30 minutes
            when = parse_dt(item.get("timestamp") or item.get("created_at") or "")
            if not when or (now() - when).total_seconds() > 1800:
                continue
        ctx.logger.info(f"new mail from {address_of(item.get('from'))}")
        try:
            handle_guest_email(ctx, item)
        except Exception as e:
            ctx.logger.error(f"reply handling failed: {e}")
    ctx.storage.set(key, json.dumps(seen[-300:]))
    ctx.storage.set(key + ":on", "1")
    last = ctx.storage.get("last_nudge") or ""
    if not last or (now() - (parse_dt(last) or now())).total_seconds() > 3600:
        nudge_quiet_guests(ctx)
        ctx.storage.set("last_nudge", iso(now()))


# ---------------------------------------------------------------- in-app chat (DettyVibes website)
# The website writes messages to the chat_messages table; Femi answers them here with the same
# brain it uses in ASI:One, so there is one agent behind both doors.

@agent.on_interval(period=3.0)
async def answer_app_chat(ctx: Context):
    if not env("SUPABASE_SERVICE_KEY"):
        return
    try:
        rows = db("GET", "chat_messages", {"role": "eq.user", "status": "eq.new", "select": "id,session,body",
                                           "order": "id.asc", "limit": "5"}) or []
    except Exception as e:
        ctx.logger.warning(f"app chat check failed: {e}")
        return
    for m in rows:
        db("PATCH", "chat_messages", {"id": f"eq.{m['id']}", "status": "eq.new"}, {"status": "working"}, prefer="return=minimal")
        if (m.get("body") or "").strip():
            track_shipmas_user(f"web:{m['session']}")  # website chatters count too; key stays on Agentverse
        try:
            out = handle_text(ctx, f"web:{m['session']}", m["body"])
        except Exception as e:
            ctx.logger.error(f"app chat failed: {e}")
            out = "Omo, something broke on my side. Try again in a sec?"
        db("POST", "chat_messages", body={"session": m["session"], "role": "plug", "body": shorten_links(out), "status": "done"}, prefer="return=minimal")
        db("PATCH", "chat_messages", {"id": f"eq.{m['id']}"}, {"status": "done"}, prefer="return=minimal")


if __name__ == "__main__":
    agent.run()
