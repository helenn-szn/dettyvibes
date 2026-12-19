# Runs Femi + Vibe Finder + a pretend ASI:One user together, offline, and checks the agent-to-agent round trip.
import os, asyncio, logging
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_agent.py')).read().split("A.now = lambda")[0])
logging.disable(logging.WARNING)
T['chat_messages'] = []
os.environ["SUPABASE_SERVICE_KEY"] = "x"
os.environ["FEMI_ADDRESS"] = A.agent.address
import vibe_finder as V
from uagents import Agent, Bureau, Protocol
V.llm_json = lambda sys_, user: {"intent": "find", "area": "Yaba", "kind": "concert", "mood": "loud"}
seen_events = []
def fake_pick(sys_, user):
    seen_events.append(user); return "1. **Davido** fits your loud mood. https://dettyvibes.vercel.app/e.html?id=e2"
V.llm = fake_pick

user = Agent(name="tester", seed="dettyvibes test user seed 1")
uchat = Protocol(spec=V.chat_protocol_spec)
got = []
@uchat.on_message(V.ChatMessage)
async def on_reply(ctx, sender, msg):
    got.append((sender, msg.content[0].text))
@uchat.on_message(V.ChatAcknowledgement)
async def on_ack(ctx, sender, msg): pass
user.include(uchat)
@user.on_event("startup")
async def ask(ctx):
    await ctx.send(V.agent.address, V.reply_msg("any loud concert near Yaba?"))

loop = A.agent._loop
b = Bureau(agents=[A.agent, V.agent, user], loop=loop)
async def main():
    task = asyncio.create_task(b.run_async())
    for _ in range(40):
        await asyncio.sleep(0.25)
        if got: break
    task.cancel()
loop.run_until_complete(main())
print("user got:", got)
assert got and got[0][0] == V.agent.address, "no reply from Vibe Finder"
assert "Davido" in got[0][1] and "Listings by Femi" in got[0][1]
assert "Davido" in seen_events[0], "Finder's AI should have seen Femi's real events"
print("TWO-AGENT ROUND TRIP PASSED")
