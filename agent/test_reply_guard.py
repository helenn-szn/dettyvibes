# Slow work must not leave ASI:One hanging: holding reply first, real answer after.
import os, time, asyncio
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_agent.py')).read().split("A.now = lambda")[0])
from uagents_core.contrib.protocols.chat import ChatMessage, TextContent
sent = []
async def fake_send(to, m):
    sent.append((time.time(), type(m).__name__, " ".join(getattr(c, "text", "") for c in getattr(m, "content", []))))
ctx.send = fake_send
A.track_shipmas_user = lambda s: None
A.REPLY_SLA = 0.3
def slow(ctx_, sender, text):
    time.sleep(1.0); return "Here is your flyer"
A.handle_text = slow
t0 = time.time()
msg = ChatMessage(timestamp=A.now(), msg_id=A.uuid4(), content=[TextContent(type="text", text="make me a flyer")])
asyncio.run(A.on_chat(ctx, "agent1qtest", msg))
for ts, kind, txt in sent: print(round(ts - t0, 2), kind, txt[:60])
texts = [x[2] for x in sent if x[1] == "ChatMessage"]
assert sent[0][1] == "ChatAcknowledgement"
assert "takes a little longer" in texts[0] and texts[1] == "Here is your flyer", texts
assert sent[1][0] - t0 < 0.8
print("REPLY GUARD TEST PASSED")
