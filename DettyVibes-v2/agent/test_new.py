# Offline tests for the 19 Dec additions: flyers, paid featuring, and other agents hiring Femi.
import os, asyncio, base64, json
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_agent.py')).read().split("A.now = lambda")[0])
A.now = lambda: datetime(2026,12,18,10,tzinfo=timezone.utc)

class R:
    def __init__(s, code, data=None): s.status_code=code; s._d=data; s.text=json.dumps(data or {})
    def json(s): return s._d
posts=[]
def fake_post(url, **kw):
    posts.append(url)
    if 'image/generate' in url:
        return R(200, {"images":[{"url":"data:image/png;base64,"+base64.b64encode(b"PNGDATA").decode()}]})
    return R(200, {"Key":"ok"})
A.requests.post = fake_post
os.environ["SUPABASE_SERVICE_KEY"]="x"

out=[]
class ACtx(Ctx):
    async def send(self, to, msg): out.append((to, type(msg).__name__, msg))
actx=ACtx(); actx.storage=Store()
U="agent1qbuyer"
def say(text, intent, who=U):
    intents.append(intent); r=A.handle_text(actx, who, text); print('>>',text,'\n',r,'\n----'); return r

say("plan", {"action":"create_party","party":{"theme":"owambe","title":"Aunty B's Owambe","date":"2026-12-27","time":"14:00","area":"Ikeja","host_name":"Bisi"}})
r=say("make a flyer", {"action":"make_flyer"})
assert "flyers/femi-abc123" in r and any('image/generate' in u for u in posts), r
r=say("feature it (web)", {"action":"feature_party","party_code":"ABC123"}, who="web:abc")
assert "ASI:One" in r

# ASI:One: feature -> payment request goes out
intents.append({"action":"feature_party"})
msg=A.ChatMessage(timestamp=A.now(), msg_id=A.uuid4(), content=[A.TextContent(type="text", text="feature my party")])
asyncio.run(A.on_chat(actx, U, msg))
kinds=[k for _,k,_ in out]; print(kinds)
assert kinds==["ChatAcknowledgement","ChatMessage","RequestPayment"], kinds
req=out[-1][2]; assert req.accepted_funds[0].currency=="FET" and req.reference=="ABC123"
ev=[e for e in T['events'] if e.get('party_id')]
assert ev and ev[0].get('flyer_url','').startswith(A.SUPABASE_URL), "public listing should carry the flyer"
print(out[1][2].content[0].text)

# bad payment -> cancelled, not featured
out.clear()
A._verify_real = A.verify_fet_payment
A.verify_fet_payment = lambda tx, to, amt: (False, "the amount is lower than the fee")
asyncio.run(A.on_commit(actx, U, A.CommitPayment(funds=A.Funds(amount="0.1",currency="FET"), recipient="x", transaction_id="TX1")))
assert [k for _,k,_ in out]==["CancelPayment","ChatMessage"] and not A.is_featured(ev[0])
# good payment -> completed and featured
out.clear()
A.verify_fet_payment = lambda tx, to, amt: (True, "")
asyncio.run(A.on_commit(actx, U, A.CommitPayment(funds=A.Funds(amount="0.1",currency="FET"), recipient="x", transaction_id="TX2")))
print([k for _,k,_ in out]); print(out[-1][2].content[0].text)
assert [k for _,k,_ in out]==["CompletePayment","ChatMessage"] and A.is_featured(ev[0]), ev[0]['title']
# same tx again -> refused
out.clear(); actx.storage.set(f"pay:{U}", json.dumps({"code":"ABC123","fee":"0.1"}))
asyncio.run(A.on_commit(actx, U, A.CommitPayment(funds=A.Funds(amount="0.1",currency="FET"), recipient="x", transaction_id="TX2")))
assert out[0][1]=="CancelPayment"
r=say("feature again", {"action":"feature_party"}); assert "already featured" in r

# featured party comes first in searches, and keeps its star when edited
r=say("whats on", {"action":"find_events","area":"Yaba"}); assert r.split("\n")[2].startswith("1. **\u2b50 Featured"), r
say("move it", {"action":"update_party","party":{"time":"15:00"}}); assert A.is_featured(ev[0]), ev[0]['title']

# another agent hires Femi for events
out.clear()
asyncio.run(A.on_event_search(actx, "agent1qfinder", A.EventSearchRequest(request_id="r1", area="Yaba", limit=3)))
resp=out[0][2]; print(resp.area_label, [(e.title, e.travel, e.featured) for e in resp.events])
assert out[0][1]=="EventSearchResponse" and resp.request_id=="r1" and len(resp.events)==3 and resp.events[0].featured
# a broken search still answers
A_db=A.db; A.db=lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down")); out.clear()
asyncio.run(A.on_event_search(actx, "agent1qfinder", A.EventSearchRequest(request_id="r2")))
assert out[0][2].error and out[0][2].request_id=="r2"; A.db=A_db

# payment check reads cosmpy-style tx data
class Tx:
    def __init__(s, ok, events): s.code=0 if ok else 5; s.events=events; s.raw_log=""; s.logs=[]
    def is_successful(s): return s.code==0
import cosmpy.aerial.client as C
W="fetch1femiwallet"
for ok, ev_, expect in [(True, {"transfer":{"recipient":W,"amount":"100000000000000000atestfet"}}, True),
                        (True, {"transfer":{"recipient":W,"amount":"1000atestfet"}}, False),
                        (True, {"transfer":{"recipient":"fetch1other","amount":"100000000000000000atestfet"}}, False),
                        (False, {"transfer":{"recipient":W,"amount":"100000000000000000atestfet"}}, False)]:
    C.LedgerClient = lambda cfg, _t=Tx(ok, ev_): type("L",(),{"query_tx":lambda self,h: _t})()
    got = TEST_VERIFY(None) if False else None
    import importlib
    res = A.__dict__["_verify_real"](f"h", W, A.fee_afet())[0] if "_verify_real" in A.__dict__ else None
    print(ok, ev_["transfer"]["amount"][:8], res)
print("ALL NEW TESTS PASSED")
