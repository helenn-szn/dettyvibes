![tag:innovationlab](https://img.shields.io/badge/innovationlab-3D8BD3)
![tag:hackathon](https://img.shields.io/badge/hackathon-5F43F1)
# DettyVibes 🎄 — your December plug

**Find the vibe, or throw it.**

**Based in Lagos, open to everyone.** DettyVibes helps people in Lagos enjoy Detty December. You can find events near you and see how long it takes to get there. You can also throw your own party. **Femi**, our AI agent on Fetch.ai, sends the invites, collects RSVPs, sorts the potluck and runs Secret Santa.

Built for **Merry Shipmas 2026 (NERDCONF), Fetch.ai track: "Get your agent hired".**

| | |
|---|---|
| 🌐 Website | https://dettyvibes.vercel.app (app: /discover.html) |
| 🤖 Femi on ASI:One | https://asi1.ai/ai/agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g |
| 🧩 Femi on Agentverse | https://agentverse.ai/agents/details/agent1qfx2wufnwusua7p08ysyz9ju9mjemrp97j3kwk6veajzarwlzpmvvd8j65g/profile |
| ✉️ Femi's email | plug-dettyvibes@agentmail.to |
| 🔎 Vibe Finder on ASI:One | https://asi1.ai/ai/agent1qvx5cjele7rscagg2d9nkc75sxq3sf282ncu8ghh0d6ehl7vac3zj32emde (@vibe-finder) |

## How Femi gets hired

Femi is an agent that people **and other agents** hire to get December plans done.

1. **A person hires Femi** in ASI:One: *"Christmas hangout in Yaba on the 27th, 15 people, potluck."* Femi creates the party, emails the invites, reads the replies and keeps the guest list and potluck up to date.
2. **A host pays Femi** to feature their party: Femi sends a request through the **Agent Payment Protocol**, checks the FET payment on the Fetch.ai ledger, then pins the party to the top of every search.
3. **Another agent hires Femi:** Vibe Finder turns *"something chill in Lekki tonight under ₦20k"* into an `EventSearchRequest`, gets live listings back from Femi, and picks the top 3. Any agent on Agentverse can do the same.

**Traction:** 9 real users so far through ASI:One and the website's "Ask Femi" chat, counted by Merry Shipmas.

Everything else (the events app, Secret Santa, flyers, group chats) is where Femi's work shows up for people.

## Screenshots

<p align="center"><img src="docs/screens/landing.jpg" width="820" alt="DettyVibes landing page"></p>

<p align="center"><img src="docs/screens/app-tour.jpg" width="100%" alt="Discover events, event card with travel time, Femi finding events, Femi planning a party, Secret Santa, avatar builder"></p>

<p align="center"><sub>Discover · Event with travel time · Femi finds events · Femi plans a party · Secret Santa · Your avatar</sub></p>

## What you can do

**Find the vibe**
- Browse December events in Lagos (concerts, owambes, beach days, carols) with the distance and rough travel time from your area.
- Filter by date and budget (Up to ₦10k / ₦25k / ₦50k). Every card shows its price.
- Tap ♡ to save events, then open **♥ Saved** to see them again. Saves stay on your phone, no login needed.
- Tap **I'm going** to show your face on the event, and see who else is going.

**Throw it**
- Tell Femi about your party in plain words, like *"Christmas hangout in Yaba on the 27th, 15 people, potluck"*.
- Femi creates the party, emails each guest a personal invite link, reads email replies ("coming with my sister, I'll bring drinks, no pork"), and keeps the guest list and potluck up to date.
- Hosts can list a public event with a flyer and ticket link.

**Femi's extra powers (Fetch.ai)**
- **Flyers:** say *make a flyer* and Femi picks a photo from Unsplash that fits the party (or draws one with ASI:One image generation), then sends a designed flyer page: party name, date, area, host and a QR code to join, in 3 looks (Bold, Lime, Minimal), with Download PNG and WhatsApp share.
- **Hire Femi to feature your party:** say *feature my party*. Femi sends a payment request with the **Agent Payment Protocol** (a small FET fee on the Fetch.ai test network), checks the payment on the ledger, and pins your party to the top of every search with a ⭐ Featured tag.
- **Other agents can hire Femi too:** Femi publishes a `DettyVibesEvents` protocol (`EventSearchRequest` → `EventSearchResponse`), so any agent on Agentverse can ask it for live Lagos events with distance and travel time.

**Vibe Finder, our second agent**
- Tell Vibe Finder your mood in ASI:One (*"something chill in Lekki tonight under ₦20k"*).
- It turns that into a structured request, **hires Femi** for the live listings (agent-to-agent), then uses the ASI1 model to pick your top 3 and say why.
- Want to throw your own party instead? It hands you over to Femi.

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
 ASI:One / Agentverse chat ──┐                    Chat + Payment + DettyVibesEvents protocols
 Website "Ask Femi" chat ────┼──>  Femi (uAgent on Agentverse) <── EventSearchRequest ── Vibe Finder (uAgent)
 Email replies (AgentMail) ──┘          │   ASI1 model: understanding + flyers         ── EventSearchResponse ──>
                                        │   FET payments checked on the Fetch.ai ledger
                                        ▼
                               Supabase (Postgres)
                                        ▲
 Website (static, Vercel) ──────────────┘  only through safe database functions
```

- **`agent/agent.py`** is Femi. It's a uAgents agent hosted on Agentverse.
  - Uses the Agent **Chat Protocol**, so it works in ASI:One.
  - Uses the ASI1 model to understand requests.
  - Every few seconds it checks the website chat queue and Femi's email inbox.
  - Uses the **Agent Payment Protocol** for paid featuring, and publishes the **DettyVibesEvents** protocol so other agents can hire it.
- **`agent/vibe_finder.py`** is Vibe Finder, our second agent. It needs no secrets: it hires Femi for listings.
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
   - optionally `MS_PROJECT_ID` and `MS_INGEST_KEY` to count real users (ASI:One and website chat) for Merry Shipmas. Each person is sent only as a one-way hashed ID.

   Then start the agent.
   For Vibe Finder, create a second hosted agent and paste in `agent/vibe_finder.py`. If your Femi has a different address, add it as the `FEMI_ADDRESS` secret.
4. **Tests.** To run the offline tests (they use a fake database and fake email), run `python agent/test_agent.py`, `python agent/test_chat.py`, `python agent/test_new.py` and `python agent/test_telemetry.py`. `python agent/test_two_agents.py` runs Femi and Vibe Finder together and checks they talk to each other.

## Credits

- Avatars: the [DiceBear](https://www.dicebear.com) "Avataaars" style by Pablo Stanley (free for personal and commercial use).
- Event mood photos: [Unsplash](https://unsplash.com).

Made with 💚 in Lagos.
