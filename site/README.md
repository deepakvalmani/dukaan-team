# KaamCrew landing page (Vercel)

Static page that pitches KaamCrew and links to (or embeds) the chef dashboard
running on Streamlit Community Cloud. No build step.

## Deploy

1. Deploy the dashboard first (see `../docs/DEPLOY.md`) and copy its URL.
2. In `index.html`, set `DASHBOARD_URL` (near the bottom) to that URL.
3. Either:
   - **Vercel website:** New Project -> import `deepakvalmani/dukaan-team` ->
     set **Root Directory** to `site` -> Framework preset "Other" -> Deploy.
   - **CLI:** `npm i -g vercel`, then from this folder run `vercel --prod`.

Open `https://<your-site>.vercel.app?embed=1` to show the dashboard inside the page.
