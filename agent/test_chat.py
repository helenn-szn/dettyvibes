import sys, asyncio
import os; exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_agent.py')).read().split("A.now = lambda")[0])
T['chat_messages']=[{"id":1,"session":"abc","role":"user","body":"what's on near yaba","status":"new"}]
intents.append({"action":"find_events","area":"Yaba"})
import agent as A2
asyncio.run(A.answer_app_chat(ctx))
for m in T['chat_messages']: print(m['role'], m['status'], m['body'][:80].replace('\n',' '))
