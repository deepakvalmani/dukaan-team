# Deploying KaamCrew

Two deployables live in this repo:

- **KaamCrew for Home Chefs** (`vercel-app/`): the FastAPI web app with Google sign-in,
  per-chef shops and the public chat link. Production target is Vercel + MongoDB Atlas.
  See the first section.
- **Streamlit demo dashboard** (`app.py`): the original single-shop hackathon dashboard.
  It cannot run on Vercel; the later sections cover Streamlit Cloud, Render and Railway.

## Production (Vercel + MongoDB Atlas + Google)

### 1. MongoDB Atlas (free M0)

1. <https://cloud.mongodb.com> -> Create a project -> **Build a Database** -> **M0 Free**,
   region closest to your users (Mumbai for Pakistan).
2. **Database Access** -> Add New Database User: password auth, role *Read and write to any
   database*. Keep the password.
3. **Network Access** -> Add IP Address -> **Allow access from anywhere** (`0.0.0.0/0`).
   Vercel functions have no fixed IP.
4. **Connect** -> Drivers -> copy the URI and fill in the user and password. That is
   `MONGODB_URI`. The app creates its collections and indexes on first start.

### 2. Google OAuth client

1. <https://console.cloud.google.com/apis/credentials> -> Create Credentials ->
   **OAuth client ID** -> Application type **Web application**.
2. Authorised JavaScript origin: `https://<app>.vercel.app`.
   Authorised redirect URI: `https://<app>.vercel.app/auth/google/callback`.
3. Copy the client ID and secret. Under **OAuth consent screen** add the `email` and
   `profile` scopes and, while in Testing, add your testers' Gmail addresses.

### 3. Vercel project

1. Vercel -> Add New Project -> import `deepakvalmani/dukaan-team`.
2. **Root Directory**: `vercel-app`. Framework preset: FastAPI (auto-detected).
   `vercel-app/vercel.json` only raises the function limit to 60 s for Gemini calls; the FastAPI preset routes every path to `index.py` by itself (an explicit rewrite breaks routing).
3. **Environment Variables** (all environments):

   | Variable | Value |
   |---|---|
   | `MONGODB_URI` | the Atlas URI from step 1 |
   | `MONGODB_DB` | `kaamcrew` (optional, default) |
   | `GEMINI_API_KEY` | your Gemini key |
   | `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
   | `GOOGLE_CLIENT_ID` | from step 2 |
   | `GOOGLE_CLIENT_SECRET` | from step 2 |
   | `SESSION_SECRET` | 32+ random characters (`python -c "import secrets;print(secrets.token_urlsafe(32))"`) |
   | `BASE_URL` | `https://<app>.vercel.app` (no trailing slash) |

4. **Deploy**, then redeploy once after adding variables (they are read at cold start).
5. Check `https://<app>.vercel.app/health`: `db: ok`, `google: true`, `llm: true`.

### 4. Smoke test

```
python scripts/e2e_demo.py https://<app>.vercel.app
```

It creates a demo kitchen, runs a three-line order through the assistant, confirms it as the
chef and prints `OK`. Then sign in with Google, finish the wizard, open **Settings** and share
your chat link (`/c/<your-slug>`).

Notes:
- Demo kitchens expire after 24 h and are purged on the next demo login.
- Without `GOOGLE_CLIENT_ID` the login page only offers the demo. Without `MONGODB_URI` data
  lives in memory and vanishes on every cold start: fine locally, never in production.
- WhatsApp routes are shown as "Coming soon"; the per-shop webhook
  `POST /hook/<slug>/<secret>` already accepts the AutoResponder-for-WA shape
  (`{"query": {"sender", "message"}}`) and answers `{"replies": [{"message": ...}]}`.

---

# Streamlit demo dashboard

The dashboard is a **Streamlit** app: a long-running Python server. It cannot run on
Vercel (Vercel only runs short serverless functions). Use one of the hosts below.
The repo works unchanged on all of them.

## Option A: Streamlit Community Cloud (free, 5 minutes) - recommended

1. Make sure the latest code is on GitHub `main` (it is: `git push origin main`).
2. Go to <https://share.streamlit.io> and sign in with the GitHub account that owns
   `deepakvalmani/dukaan-team`.
3. Click **Create app** -> **Deploy a public app from GitHub**.
   - Repository: `deepakvalmani/dukaan-team`
   - Branch: `main`
   - Main file path: `app.py`
   - Python version (under Advanced settings): `3.12`
4. Still in **Advanced settings -> Secrets**, paste (TOML format):

   ```toml
   GEMINI_API_KEY = "your-key"
   GEMINI_MODEL = "gemini-3.5-flash-lite"
   ```

   Twilio keys are optional and only needed for real WhatsApp:

   ```toml
   TWILIO_ACCOUNT_SID = "..."
   TWILIO_AUTH_TOKEN = "..."
   TWILIO_WHATSAPP_FROM = "whatsapp:+14155238886"
   ```

   `app.py` copies these into environment variables at start, so `agents.py` finds them.
5. Click **Deploy**. First build takes 2-3 minutes. You get a URL like
   `https://<app-name>.streamlit.app`.
6. Open the app, open the sidebar (top-left arrow) and click **Reset demo** once to
   load the menu and seed conversations.

Notes:
- The SQLite file lives on the app's disk and is **wiped on every redeploy or
  restart**. For a hackathon demo that is fine: click Reset demo again.
- Secrets never go in the repo. `.env` and `dukaan.sqlite` are gitignored.
- To update: push to `main`; Community Cloud redeploys automatically.

## Option B: Render (free tier, keeps running)

1. <https://render.com> -> **New** -> **Web Service** -> connect the GitHub repo.
2. Settings:
   - Runtime: Python 3
   - Build command: `pip install -r requirements.txt`
   - Start command:
     `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`
3. **Environment** tab: add `GEMINI_API_KEY` and `GEMINI_MODEL`.
4. Deploy. Free instances sleep after 15 minutes idle; the first visit takes ~30 s to wake.

## Option C: Railway

Same as Render: add the repo, set the start command above, add the two env vars.
Railway reads `$PORT` the same way.

## Twilio WhatsApp webhook (optional, separate service)

The webhook is a FastAPI app (`webhook.py`), not part of the Streamlit process.
Deploy it as a second Render/Railway service with start command

```
uvicorn webhook:app --host 0.0.0.0 --port $PORT
```

and point the Twilio Sandbox "When a message comes in" URL at
`https://<that-service>/whatsapp`. Both services need the same `GEMINI_API_KEY`;
they will **not** share the SQLite file across hosts, so for a real pilot put both
on one machine or move to a hosted database.

## Checklist before the demo

- [ ] `https://<app>.streamlit.app` loads and the top bar says **Assistant online**
- [ ] Reset demo clicked; Orders tab shows seeded cards
- [ ] Live chat: type `biryani kitne ki hai? 2 plate chahiye, 900 mein do do`
- [ ] Gemini key rotated after the event (it was shared on a laptop screen)
