"""
Vibe Finder: the DettyVibes discovery agent. "What should I do tonight?"

A second Fetch.ai agent that works with Femi (agent-to-agent):
  1. You tell Vibe Finder what you're in the mood for, in ASI:One ("something chill in Lekki tonight under 20k").
  2. It turns that into a structured EventSearchRequest and hires Femi for the live Lagos listings.
  3. Femi answers with an EventSearchResponse (events, distance, travel time, featured parties).
  4. Vibe Finder uses the ASI:One model to pick the top 3 for your mood, and says why.
  Want to throw your own party instead? It hands you over to Femi.

No secrets needed: the AI is ASI:One (asi1), which Agentverse gives hosted agents automatically.
"""
import json
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from uuid import uuid4

from openai import OpenAI
import os
from uagents import Agent, Context, Model, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    StartSessionContent,
    TextContent,
    chat_protocol_spec,
)

FEMI = os.environ.get("FEMI_ADDRESS", "agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g")
FEMI_CHAT = f"https://asi1.ai/ai/{FEMI}"
LAGOS = timezone(timedelta(hours=1))
WAIT_SECONDS = 45


# ---------------------------------------------------------------- the "hire Femi" messages (same as in Femi's code)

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


agent = Agent()
chat = Protocol(spec=chat_protocol_spec)
events_proto = Protocol(name="DettyVibesEvents", version="1.0.0")


# ---------------------------------------------------------------- helpers

def env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def reply_msg(text: str, end: bool = False) -> ChatMessage:
    content = [TextContent(type="text", text=text)]
    if end:
        content.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content)


def llm(system: str, user: str, max_tokens: int = 600) -> str:
    client = OpenAI(api_key=env("ASI1_API_KEY") or env("ASI_ONE_API_KEY"), base_url=env("ASI1_BASE_URL") or "https://api.asi1.ai/v1")
    r = client.chat.completions.create(model=os.environ.get("ASI1_MODEL", "asi1"), max_tokens=max_tokens, temperature=0.3,
                                       messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    return (r.choices[0].message.content or "").strip()


def llm_json(system: str, user: str) -> dict:
    m = re.search(r"\{.*\}", llm(system, user), re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        return {}


def naira(n) -> str:
    return f"\u20a6{int(n):,}" if n not in (None, "") else ""


HELLO = ("Hey! I'm **Vibe Finder** \U0001F50E, the DettyVibes discovery agent. Tell me your mood and I'll find your plan.\n\n"
         "Try: *something chill in Lekki tonight*, *a big concert this weekend under ₦30k*, or *where can I party near Yaba on Saturday?*\n\n"
         "I get live Lagos listings by hiring **Femi**, our party-planning agent. Want to throw your own party? "
         f"Femi's got you: {FEMI_CHAT}")


ASK_PROMPT = """You turn a Lagos night-out request into search filters. Reply with ONE JSON object only:
{"intent": "find" | "plan" | "chat",
 "area": place in Lagos or null, "kind": "concert"|"party"|"festival"|"carol"|"beach"|"food"|null,
 "date_from": "YYYY-MM-DD" or null, "date_to": "YYYY-MM-DD" or null, "budget_max_ngn": number or null,
 "mood": a few words about the vibe they want, or null,
 "reply": for "chat" only: a short friendly answer (max 2 sentences)}
"plan" means they want to host or organise their own party. Today is {today} (Lagos). "tonight" = today only.
"this weekend" = the coming Saturday and Sunday. Only fill what they said."""

PICK_PROMPT = """You are Vibe Finder, a fun Lagos Gen Z guide (light slang, warm, short). From the EVENTS list (JSON),
pick the best 3 (or fewer) for the user's request and mood. For each: the title in bold, when, where, the travel time if given,
the price if given, the link, and ONE short line on why it fits them. Featured events are paid placements:
mention "featured" if you pick one, but only pick it if it really fits. Use ONLY facts from the list, never invent any.
Keep it under 140 words."""


def pending(ctx: Context) -> dict:
    raw = ctx.storage.get("pending")
    try:
        return json.loads(raw) if isinstance(raw, str) else (raw or {})
    except json.JSONDecodeError:
        return {}


def save_pending(ctx: Context, p: dict):
    ctx.storage.set("pending", json.dumps(p))


def plain_list(resp: EventSearchResponse) -> str:
    """Used if the AI can't pick: Femi's top results as they are."""
    lines = [f"Here's what's on{f' near **{resp.area_label}**' if resp.area_label else ''}:", ""]
    for n, e in enumerate(resp.events[:3], 1):
        extra = " \u00b7 ".join(x for x in [e.travel, f"from {naira(e.price_min_ngn)}" if e.price_min_ngn else None] if x)
        lines.append(f"{n}. **{e.title}**\n   {e.when} \u00b7 {e.address or e.area or ''}" + (f"\n   {extra}" if extra else "") + f"\n   {e.url}")
    return "\n".join(lines)


# ---------------------------------------------------------------- chat (people in ASI:One)

@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if not text:
        if not any(isinstance(c, StartSessionContent) for c in msg.content):
            await ctx.send(sender, reply_msg(HELLO))
        return
    try:
        ask = llm_json(ASK_PROMPT.replace("{today}", datetime.now(LAGOS).strftime("%A %d %B %Y")), text)
    except Exception as e:
        ctx.logger.warning(f"understanding failed: {e}")
        ask = {"intent": "find"}
    if ask.get("intent") == "plan":
        await ctx.send(sender, reply_msg("Ooh, you're throwing it! \U0001F389 That's Femi's department: invites, RSVPs, potluck, "
                                         f"Secret Santa, even a flyer. Tell Femi what you're planning here: {FEMI_CHAT}"))
        return
    if ask.get("intent") == "chat" and ask.get("reply"):
        await ctx.send(sender, reply_msg(ask["reply"] + "\n\nWhen you're ready, tell me your area and your mood. \U0001F50E"))
        return
    rid = uuid4().hex
    p = pending(ctx)
    p[rid] = {"sender": sender, "text": text[:400], "mood": ask.get("mood"), "at": datetime.now(timezone.utc).isoformat()}
    save_pending(ctx, p)
    budget = ask.get("budget_max_ngn")
    await ctx.send(FEMI, EventSearchRequest(request_id=rid, area=ask.get("area"), kind=ask.get("kind"),
                                            date_from=ask.get("date_from"), date_to=ask.get("date_to"),
                                            budget_max_ngn=int(budget) if isinstance(budget, (int, float)) else None, limit=8))
    ctx.logger.info(f"asked Femi for events ({rid[:8]})")


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


# ---------------------------------------------------------------- Femi's answer comes back

@events_proto.on_message(EventSearchResponse)
async def on_events(ctx: Context, sender: str, resp: EventSearchResponse):
    if sender != FEMI:
        return
    p = pending(ctx)
    job = p.pop(resp.request_id, None)
    save_pending(ctx, p)
    if not job:
        return
    if resp.error:
        out = "Femi's listings are acting up rn. \U0001F605 Try me again in a minute?"
    elif not resp.events:
        out = ("Nothing on for that yet. \U0001F914 Why not throw your own? Femi will plan it with you, invites and all: " + FEMI_CHAT)
    else:
        events = [e.dict() for e in resp.events]
        try:
            out = llm(PICK_PROMPT, f"User asked: {job['text']}\nMood: {job.get('mood')}\nEVENTS: {json.dumps(events)}")
        except Exception as e:
            ctx.logger.warning(f"picking failed: {e}")
            out = ""
        out = out or plain_list(resp)
        out += f"\n\nListings by Femi \U0001F91D DettyVibes. Throwing your own? {FEMI_CHAT}"
    await ctx.send(job["sender"], reply_msg(out))


@agent.on_interval(period=10.0)
async def give_up_waiting(ctx: Context):
    p = pending(ctx)
    late = [rid for rid, job in p.items()
            if (datetime.now(timezone.utc) - datetime.fromisoformat(job["at"])).total_seconds() > WAIT_SECONDS]
    for rid in late:
        job = p.pop(rid)
        await ctx.send(job["sender"], reply_msg("Femi's taking too long to answer, abeg try again in a minute. \U0001F64F "
                                                f"Or ask Femi directly: {FEMI_CHAT}"))
    if late:
        save_pending(ctx, p)


agent.include(chat, publish_manifest=True)
agent.include(events_proto, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
