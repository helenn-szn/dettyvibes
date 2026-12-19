# How Femi works

Femi is the DettyVibes AI agent. It runs on **Fetch.ai Agentverse** as a hosted agent written with the **uAgents** framework. The code is in [`agent/agent.py`](../agent/agent.py).

<p align="center"><img src="screens/asione.jpg" width="300" alt="Femi on ASI:One"></p>

## In plain words

Femi is like a friend who knows every party in Lagos and also happens to be a great party planner.

1. You talk to it in normal words, in ASI:One, in the DettyVibes website chat, or by email.
2. Femi's AI brain (the **ASI1** model from Fetch.ai) works out what you want, for example "find events", "plan a party" or "send the invites".
3. Femi then does the job itself: it looks up events, saves your party, emails your guests, reads their replies and keeps your guest list up to date.

## Three ways in, one brain

```
 ASI:One  ──(Fetch.ai Chat Protocol)──┐
                                      │
 Website "Ask Femi" chat ──(queue)────┼──►  handle_text()  ──►  understand()  ──►  ASI1 model
                                      │          │                 returns one JSON "intent"
 Guest email replies ──(AgentMail)────┘          ▼
                                       do_find_events / do_create_party / do_add_guests /
                                       do_send_invites / do_status / do_make_public /
                                       do_secret_santa / ...
                                                 │
                                                 ▼
                                    Supabase (events, parties, guests)
                                    AgentMail (invite emails)
```

| Door | How it reaches Femi | Code |
|---|---|---|
| **ASI:One** | Fetch.ai **Agent Chat Protocol** (`ChatMessage` / `ChatAcknowledgement`) | `on_chat()` |
| **Website chat** | The site writes your message to a `chat_messages` table. Femi checks it every 3 seconds and writes the answer back. | `answer_app_chat()` (interval 3 s) |
| **Email** | Guests reply to their invite. Femi reads its AgentMail inbox every minute. | `check_mail()` (interval 60 s) |

All three end up in the same function, `handle_text()`, so Femi behaves the same everywhere and remembers each person's current party (`load_session` / `save_session`).

## Step 1: understand (the AI part)

`understand()` sends the message, the last few lines of the chat and today's date (Lagos time) to the **ASI1** model with a short instruction (`INTENT_PROMPT`). The model must reply with **one JSON object**, for example:

```json
{ "action": "create_party",
  "party": { "title": "Christmas Hangout", "date": "2026-12-27", "time": "16:00",
             "area": "Yaba", "guest_limit": 15, "theme": "hangout", "host_name": "Helen" } }
```

Possible actions: `find_events`, `create_party`, `update_party`, `add_guests`, `send_invites`, `status`, `make_public`, `secret_santa`, `switch_party`, `help`, `chat`.

The prompt also gives Femi its voice: a friendly Lagos Gen Z plug ("say less", "no cap", "we move"), short and warm.

## Step 2: act (plain code, no guessing)

Once the intent is known, normal code does the work, so facts are never made up:

- **Find the vibe** (`do_find_events`): reads upcoming events from the database, works out distance from the user's area and a rough travel time, and lists the best matches with links.
- **Throw it** (`do_create_party`, `do_update_party`): saves the party with a short party code, adds a checklist that fits the theme, and gives the host a private live guest-list page.
- **Invites** (`do_add_guests`, `do_send_invites`): each guest gets a personal email with a one-tap RSVP link.
- **Reading replies** (`handle_guest_email`): when a guest replies "yes, coming with my sister, I'll bring drinks, no pork", a second small AI prompt (`REPLY_PROMPT`) pulls out status, party size, what they're bringing and diet notes. Femi saves them and sends a friendly reply.
- **Potluck**: Femi tracks who is bringing what and suggests the missing dish to the next guest who says yes.
- **Nudges** (`nudge_quiet_guests`): guests who haven't replied after 36 hours get one gentle reminder.
- **Public parties** (`do_make_public`): a host can let others join. The party then appears in "Find the vibe" for people nearby, which connects the two halves of the app.
- **Secret Santa** (`do_secret_santa`): once at least 3 guests say yes, draws names in a circle (so nobody gets themselves) and emails each person their match privately. Not even the host sees the pairs.

## Safety

- Secrets (database key, email key) live only in **Agentverse Agent Secrets**, never in code.
- The website can only reach the database through a small set of safe database functions. Row-level security is on for every table.
- Femi only emails addresses a host typed in, and only answers guest emails that match an invited guest.

## Tests

`agent/test_agent.py` and `agent/test_chat.py` walk Femi through whole conversations offline, with a fake database, fake email and a fake AI, and print every reply: finding events, creating a party, adding guests, sending invites and reading guest replies.
