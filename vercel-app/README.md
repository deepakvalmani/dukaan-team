# KaamCrew lite (Vercel)

FastAPI + single HTML page version of the chef dashboard, built to run as a Vercel Python
function. Same agent, guards and store as the Streamlit app (copied in, see below).

## Deploy on Vercel

1. Vercel -> Add New Project -> import `deepakvalmani/dukaan-team`.
2. **Root Directory**: `vercel-app`. Framework preset: **FastAPI** (auto-detected from `index.py`).
3. Environment Variables: `GEMINI_API_KEY` = your key, `GEMINI_MODEL` = `gemini-3.5-flash-lite`.
4. Deploy. Open the URL: `/` is the landing page, `/app` is the dashboard,
   `/health` shows whether the key was picked up.

State is a SQLite file in `/tmp`, so it resets whenever Vercel recycles the function
(after idle time or a redeploy). Click **Reset demo** if things look stale.

## Local run

```
cd vercel-app
pip install -r requirements.txt
uvicorn index:app --reload --port 8000
```

## Keeping it in sync

`agents.py`, `store.py`, `customer_agent.py`, `prompts/customer_agent.md` and `demo/menu.json`
are copies of the root files. After changing the originals, re-copy them here.
