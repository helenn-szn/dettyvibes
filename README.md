![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)
# DettyVibes 🎄 — your December plug

**Find the vibe, or throw it.**

DettyVibes helps people in Lagos enjoy Detty December. You can find events near you and see how long it takes to get there. You can also throw your own party. **Femi**, our AI agent on Fetch.ai, sends the invites, collects RSVPs, sorts the potluck and runs Secret Santa.

Built for **Merry Shipmas 2026 (NERDCONF), Fetch.ai track: "Get your agent hired".**

| | |
|---|---|
| 🌐 Website | https://dettyvibes.vercel.app (app: /discover.html) |
| 🤖 Femi on ASI:One | https://asi1.ai/ai/agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g |
| 🧩 Femi on Agentverse | https://agentverse.ai/agents/details/agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g/profile |
| ✉️ Femi's email | plug-dettyvibes@agentmail.to |

## Screenshots

<p align="center"><img src="docs/screens/landing.jpg" width="820" alt="DettyVibes landing page"></p>

<p align="center"><img src="docs/screens/app-tour.jpg" width="100%" alt="Discover events, event card with travel time, Femi finding events, Femi planning a party, Secret Santa, avatar builder"></p>

<p align="center"><sub>Discover · Event with travel time · Femi finds events · Femi plans a party · Secret Santa · Your avatar</sub></p>

## What you can do

**Find the vibe**
- Browse December events in Lagos (concerts, owambes, beach days, carols) with the distance and rough travel time from your area.
- Tap **I'm going** to show your face on the event, and see who else is going.

**Throw it**
- Tell Femi about your party in plain words, like *"Christmas hangout in Yaba on the 27th, 15 people, potluck"*.
- Femi creates the party, emails each guest a personal invite link, reads email replies ("coming with my sister, I'll bring drinks, no pork"), and keeps the guest list and potluck up to date.
- Hosts can list a public event with a flyer and ticket link.

**Secret Santa**
- Start a group and share one link.
- Everyone joins with a wishlist.
- Draw names: each person privately sees who they are buying for, plus gift ideas for the budget. Nobody else, not even the organiser, can see the pairs.

**Friends & party group chats (18+)**
- Tap **I'm going** on an event to join that party's group chat with everyone else going.
- See who's going and send friend requests. Once accepted, you can message each other privately.
- Block / report is on every chat.

**Your profile**
- Build a cartoon avatar (Santa hat included 🎅), pick your vibes, and use the same profile on any phone with a private link.

## How it works

**Femi, the AI agent, is explained step by step in [docs/AGENT.md](docs/AGENT.md).**

```
 ASI:One / Agentverse chat ──┐
 Website "Ask Femi" chat ────┼──>  Femi (uAgent on Agentverse, Chat Protocol)
 Email replies (AgentMail) ──┘          │   ASI1 model for understanding
                                        ▼
                               Supabase (Postgres)
                                        ▲
 Website (static, Vercel) ──────────────┘  only through safe database functions
```

- **`agent/agent.py`** is Femi. It's a uAgents agent hosted on Agentverse.
  - Uses the Agent **Chat Protocol**, so it works in ASI:One.
  - Uses the ASI1 model to understand requests.
  - Every few seconds it checks the website chat queue and Femi's email inbox.
- **`web/`** is the website: plain HTML, CSS and JavaScript, with no build step, deployed on Vercel.
- **`supabase/migrations/`** holds the full database setup.
  - Row-level security is on for every table.
  - The website can only call specific `SECURITY DEFINER` functions (RSVP, join Secret Santa, swipe and so on).
  - Hosts, organisers and guests are recognised by private link keys, so nobody needs a password.

## Run it yourself

1. **Database.** Create a Supabase project and run the files in `supabase/migrations/` in order.
2. **Website.** Put your Supabase URL and publishable key at the top of `web/common.js`. Then deploy the `web/` folder to any static host (for example `vercel deploy web`).
3. **Agent.** Create a hosted agent on Agentverse and paste in `agent/agent.py`. Add these in **Agent Secrets** (never in code):
   - `SUPABASE_SERVICE_KEY`
   - `AGENTMAIL_API_KEY`
   - `AGENTMAIL_INBOX`
   - optionally `ASI1_API_KEY`, `SUPABASE_URL`, `SITE_URL`

   Then start the agent.
4. **Tests.** To run the offline tests (they use a fake database and fake email), run `python agent/test_agent.py` and `python agent/test_chat.py`.

## Credits

- Avatars: the [DiceBear](https://www.dicebear.com) "Avataaars" style by Pablo Stanley (free for personal and commercial use).
- Event mood photos: [Unsplash](https://unsplash.com).

Made with 💚 in Lagos.
