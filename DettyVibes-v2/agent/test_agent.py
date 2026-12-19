import sys, json, uuid, re
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent as A
from datetime import datetime, timezone
T = {"parties": [], "guests": [], "events": [
 {"id":"e1","title":"Flytime Fest Day 3","kind":"concert","area":"Victoria Island","address":"Eko Convention Centre","lat":6.4253,"lng":3.4302,"starts_at":"2026-12-24T18:00:00+00:00","price_min_ngn":None,"party_id":None,"source_url":"https://x"},
 {"id":"e2","title":"Davido","kind":"concert","area":"Iganmu","address":"National Theatre","lat":6.4746,"lng":3.3750,"starts_at":"2026-12-19T18:00:00+00:00","price_min_ngn":None,"party_id":None,"source_url":"https://y"}]}
def cond(row, k, v):
    op, val = v.split('.',1)
    rv = row.get(k)
    if op=='eq': return str(rv)==val
    if op=='neq': return str(rv)!=val
    if op=='gte': return rv and rv>=val
    if op=='lt': return rv and rv<val
    if op=='is': return rv is None
    return True
def fake_db(method, path, params=None, body=None, prefer=''):
    rows = T[path]; params = params or {}
    sel = [r for r in rows if all(cond(r,k,v) for k,v in params.items() if k not in ('select','order','limit'))]
    if method=='GET':
        out=[dict(r) for r in sel]
        if 'parties(*)' in params.get('select',''):
            for r in out: r['parties']=dict(next(p for p in T['parties'] if p['id']==r['party_id']))
        return out
    if method=='POST':
        r=dict(body); r.setdefault('id',str(uuid.uuid4()))
        if path=='parties': r.update(code='ABC123', host_key='hk1', is_public=False); r.setdefault('starts_at',None)
        if path=='guests': r.update(token='tok'+r['name'], status='added')
        rows.append(r); return [r]
    if method=='PATCH':
        for r in sel: r.update(body)
        return [dict(r) for r in sel]
A.db = fake_db
sent=[]
A.send_email = lambda to,s,t: sent.append((to,s,t))
A.reply_email = lambda mid,t: sent.append(('reply',mid,t))
intents = []
A.llm_json = lambda sys_, user: intents.pop(0)
class Store(dict):
    def get(self,k): return super().get(k)
    def set(self,k,v): self[k]=v
class Ctx:
    storage=Store()
    class logger:
        error=staticmethod(print); warning=staticmethod(print); info=staticmethod(print)
ctx=Ctx()
def say(text, intent):
    intents.append(intent); out=A.handle_text(ctx,'user1',text); print('>>',text,'\n',out,'\n----')
A.now = lambda: datetime(2026,12,18,10,tzinfo=timezone.utc)
say("what's happening near Yaba", {"action":"find_events","area":"Yaba"})
say("plan a christmas hangout", {"action":"create_party","party":{"theme":"hangout","title":"Tunmi's Christmas Hangout","date":"2026-12-26","time":"16:00","area":"Surulere","place":"12 Adeniran Ogunsanya St","budget_ngn":100000,"guest_limit":15,"host_name":"Tunmise","host_email":"t@x.com"}})
say("guests", {"action":"add_guests","guests":[{"name":"Tola","email":"tola@a.com"},{"name":"Emeka","email":"emeka@a.com"},{"name":"Ada","email":"ada@a.com"},{"name":"Bisi","email":None}]})
say("send", {"action":"send_invites"})
for g in T['guests']: g.update(status='coming', bringing='jollof')
say("status", {"action":"status"})
say("public", {"action":"make_public"})
say("near surulere", {"action":"find_events","area":"Surulere"})
say("santa", {"action":"secret_santa","santa_budget_ngn":10000})
print(len(sent), 'emails'); print(sent[0][2][:300])
# guest email reply
intents.append({"status":"coming","party_size":2,"bringing":"chicken","answer":"Wonderful!"})
A.mail = lambda m,p,body=None,params=None: {"extracted_text":"Yes I'm coming with my sister, bringing chicken"}
A.handle_guest_email(ctx, {"from":"Tola <tola@a.com>","message_id":"m1","preview":"yes"})
print([ (g['name'],g['status'],g.get('party_size'),g.get('bringing')) for g in T['guests']]); print(sent[-2:])
