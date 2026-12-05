# KaamCrew for Home Chefs (web app)

FastAPI app that runs as one Vercel Python function. Real chefs sign in with Google, set up
their kitchen in a four-step wizard, and get an AI order assistant that negotiates inside
their rules. "Try the demo" creates a throwaway copy of Amna's Kitchen (24 h) without Google.

## Layout

| File | What it does |
|---|---|
| `index.py` | `create_app(mstore)`; connects Mongo (`MONGODB_URI`) or falls back to mongomock in memory |
| `config.py` | `.env` loading, `BASE_URL`, cookie settings |
| `auth.py` | server-side sessions (`kc_session` cookie, sha256 in Mongo), Google OAuth, CSRF, `bind()` sets the agent clock to the shop's timezone |
| `shops.py` | per-shop default rules, slugs, `create_shop`, `create_demo_shop` from `demo/snapshot.json`, `delete_shop`, demo purge |
| `mongo_store.py` | `MongoStore` (users, sessions, shops, rate limits) and `ShopStore` (one shop's menu, rules, customers, chats, orders, audit) with the same method names as the SQLite `store.py`, so `customer_agent.py` runs unchanged |
| `wizard.py`, `routes_setup.py` | setup wizard: shop, menu, delivery, style |
| `routes_public.py` | landing, login, Google callback, demo login, logout, public chat `/c/{slug}`, WhatsApp webhook `/hook/{slug}/{secret}`, `/health` |
| `routes_pages.py` | signed-in pages under `/app/*` |
| `routes_api.py` | JSON API under `/api/*` (board state, chat, decide, menu, rules, settings) |
| `strings_ui.py` | dashboard labels and the activity humaniser |
| `templates/`, `static/` | Jinja pages, `kc.css`, `app.js` (dashboard), `chat.js` (public chat) |
| `tests/` | pytest suite on mongomock; `python -m pytest vercel-app/tests -q` from the repo root |

Copied from the repo root by `python scripts/sync_vercel_app.py` (do not edit here):
`agents.py`, `store.py`, `customer_agent.py`, `agent_strings.py`, `prompts/customer_agent.md`,
`demo/menu.json`. `demo/snapshot.json` is built by `python scripts/make_demo_snapshot.py`.

## Local run

```
pip install -r vercel-app/requirements.txt
cd vercel-app
uvicorn index:app --reload --port 8000
```

Open <http://localhost:8000>, click **Try the demo**. Without `MONGODB_URI` everything lives in
memory and disappears on restart. Then `python scripts/e2e_demo.py` from the repo root runs a
full order through the assistant and prints `OK`.

## Deploy

See [docs/DEPLOY.md](../docs/DEPLOY.md), section "Production (Vercel + MongoDB Atlas + Google)".
