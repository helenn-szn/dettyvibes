# Long DettyVibes links in Femi's replies become SITE_URL/s/<code>; short ones stay; no table = no change.
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_agent.py')).read().split("A.now = lambda")[0])
os.environ["SUPABASE_SERVICE_KEY"] = os.environ.get("SUPABASE_SERVICE_KEY") or "test"
saved = []
real_db = A.db
def fake_db(method, path, params=None, body=None, prefer=""):
    if path == "short_links":
        saved.extend(body); return None
    return real_db(method, path, params, body, prefer)
A.db = fake_db
S = A.SITE_URL
flyer = S + "/flyer.html?t=Yaba+Christmas+Hangout&d=2026-12-27T16%3A00&a=Yaba&h=Ada&s=lime&bg=https%3A%2F%2Fimages.unsplash.com%2Fphoto-123"
event = S + "/e.html?id=544aefd7-d1c4-4f7e-a649-7ee73bf08eee"
short = S + "/p.html?c=F59F16"
text = f"Your flyer: {flyer}.\nEvent: {event}\nJoin: {short}"
out = A.shorten_links(text)
print(out)
assert flyer not in out and event not in out and short in out, out
assert len(saved) == 2 and all(r["url"].startswith(S + "/") and len(r["code"]) == 8 for r in saved)
assert out.count(S + "/s/") == 2 and out.split("Your flyer: ")[1].split("\n")[0].endswith("."), "keeps the full stop after the link"
assert A.shorten_links(text) == out and len(saved) == 2, "second time uses the cache, no new rows"
def broken(*a, **k): raise RuntimeError("relation short_links does not exist")
A._SHORT.clear(); A.db = broken
assert A.shorten_links(text) == text, "without the table the full links stay"
print("SHORT LINK TEST PASSED")
