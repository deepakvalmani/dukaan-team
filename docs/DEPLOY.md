# Deploying KaamCrew (chef dashboard)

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
