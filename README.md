# KaamCrew

Multi-agent back office for chat-based sellers. Six AI agents read a seller's
WhatsApp/Instagram chats and keep the orders, stock, books, leads and customer
replies, each configured by the seller. Built for the GDG on Campus @ KSBL
agentic-AI event, 5 December 2026.

**The problem.** A real business is running inside a chat app with no back
office: the seller is the order book, cashier, customer-service desk and
security guard, one message at a time.

**The solution.** Chat Analyzer extracts orders and flags danger · Customer
Agent answers routine questions within limits the seller sets · Inventory
tracks stock and predicts stock-outs · Finance keeps the books and margins ·
Leads finds who to follow up · Daily Brief reports each evening in Roman Urdu.

## Start here

| You want to | Read |
|---|---|
| Understand the product | `docs/superpowers/specs/2026-12-05-dukaan-team-design.md` |
| See the pitch | `docs/proposal/index.html` (open in a browser) |
| Build your agent | `docs/briefs/00-shared-contract.md`, then your brief in `docs/briefs/` |
| See the build order | `docs/superpowers/plans/2026-12-05-dukaan-team-build.md` |

## Run the MVP

```powershell
pip install -r requirements.txt
$env:GEMINI_API_KEY = "..."      # optional: without it the agents run on a heuristic fallback
streamlit run app.py
```

In the sidebar: **Fast-forward: do all for today**, then **Next day**, three times.
Files: `store.py` (SQLite + audit), `agents.py` (Chat Analyzer, Books, Daily
Brief), `app.py` (Streamlit), `demo/day_1..3.json`, `prompts/`.

The team briefs in `docs/briefs/` describe the full six-agent version to grow
this into after the event.

## Team workflow

- `main` is always runnable. Foundation merges first.
- One agent per person, branch `agent/<name>`, PR to `main`.
- You may touch only your agent's files (see the shared contract).
- Integration happens together at the end.

## WhatsApp sandbox

The Twilio WhatsApp sandbox lets any phone that has joined it chat with the
Customer Agent. `webhook.py` receives Twilio's form posts, calls
`customer_agent.handle_inbound`, and answers with TwiML. It shares
`dukaan.sqlite` with the Streamlit app, so sandbox chats appear on the board.

Setup (once, about 10 minutes):

1. Create a free Twilio account (a phone number is needed for verification).
2. Console → Messaging → Try it out → **Send a WhatsApp message**. Note the
   sandbox number (+1 415 523 8886) and the join code (`join <two-words>`).
3. From your phone, WhatsApp the sandbox number with the join code. Ask a
   teammate to join too; the judge's phone joins during the demo.
4. Console → Account Info: copy **Account SID** and **Auth Token** into
   `.env` (never commit it):
   ```
   TWILIO_ACCOUNT_SID=AC...
   TWILIO_AUTH_TOKEN=...
   TWILIO_WHATSAPP_FROM=whatsapp:+14155238886
   ```
5. Install ngrok (`winget install ngrok.ngrok`) and sign in:
   `ngrok config add-authtoken <token>`.
6. `pip install -r requirements.txt` (fastapi, uvicorn, twilio,
   python-multipart are listed there).

Run:

```powershell
uvicorn webhook:app --port 8000 --reload
```

```powershell
ngrok http 8000
```

Paste `https://<ngrok>/twilio` into Sandbox settings → **When a message
comes in** (POST) and save. Send "hi" from your phone; the reply arrives on
WhatsApp and the chat shows in the Live chat tab after a refresh.

Check: `GET http://localhost:8000/health` returns `{"ok": true, "llm": ..., "twilio": ...}`.
Send a test message: `python scripts/send_test.py +92300XXXXXXX`.
If ngrok restarts, paste the new URL into the sandbox settings again. If
Twilio misbehaves on stage, the Live chat tab uses the same `handle_inbound`
call.

## KaamCrew for Home Chefs (web app)

`vercel-app/` is the multi-tenant web app: Google sign-in, a setup wizard per kitchen,
the AI order assistant inside each chef's rules, a public chat link per shop and a
"Connect WhatsApp" page (routes coming soon). MongoDB Atlas holds the data.

```powershell
pip install -r vercel-app/requirements.txt
cd vercel-app; uvicorn index:app --reload --port 8000
python scripts/e2e_demo.py          # from the repo root, prints OK
python -m pytest vercel-app/tests -q
```

See [vercel-app/README.md](vercel-app/README.md) for the layout and
[docs/DEPLOY.md](docs/DEPLOY.md) for the Vercel + Atlas + Google setup and env vars.

## Deploy

See [docs/DEPLOY.md](docs/DEPLOY.md): the web app goes on Vercel + MongoDB Atlas; the
Streamlit dashboard goes on Streamlit Community Cloud (free) or Render/Railway.
