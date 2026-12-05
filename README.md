# Dukaan Team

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

## Run (after the foundation lands)

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GEMINI_API_KEY = "..."
pytest -q
python -m dukaan_team.run_demo --days 2
streamlit run app.py
```

## Team workflow

- `main` is always runnable. Foundation merges first.
- One agent per person, branch `agent/<name>`, PR to `main`.
- You may touch only your agent's files (see the shared contract).
- Integration happens together at the end.
