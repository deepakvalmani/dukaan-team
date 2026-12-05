# Brief: Screens (Streamlit UI)

Paste this whole file, plus `00-shared-contract.md`, into your chat. Build
only the screens. You read the store; you never run agents directly except
through `core.orchestrator.run_event_tick / run_day_tick`.

## Files you own

`screens/inbox.py`, `screens/needs_you.py`, `screens/stock.py`,
`screens/finance.py`, `screens/brief.py`, `screens/settings.py` (the
foundation ships a generated version; you may improve it), and
`screens/_components.py`. `app.py` already routes to
`screens.<name>.render(store, state)`.

## Sidebar (in `app.py`, already there)

Shop name, day counter, **Upload export** (calls `core.ingest.
ingest_whatsapp_export(store, file)` then `run_event_tick`), **Next day ▶**
(`run_day_tick`, then loads `demo/day_{n+1}.json` if present and runs the
event tick), **Fast-forward to day 7**, screen switcher.

## Screens

**Inbox** — today's events, newest first. Each row: sender (name or phone),
text, classification chip with colour (order=mint, question/lead=marigold,
scam/harassment=rose, payment=grey), confidence, and the reply row if any:
`sent` (grey "Auto-sent 7:43 pm"), `pending` (draft text + buttons Send /
Edit / Dismiss → `store.update_reply(status, edited_by_owner, text)`), none.
"Why?" expander shows the audit rows for that event.

**Needs you** — three lists with counts: pending orders (editable qty,
variant, price, address; Confirm → status confirmed + `add_correction` for
every changed field; Cancel), drafts awaiting send (same buttons as Inbox),
open flags (evidence, copy complaint draft, Mark handled / Not a problem →
`flags.status`). Header counter: "Messages today: 47 · You touched: 4"
(computed as in the Daily Brief brief).

**Stock** — table: product, variant, stock, sold 7d, velocity/day, days to
stock-out (bar, red under warning), reorder point. Recommendations panel
from `settings["inventory.recommendations"]` joined with
`settings["finance.reorder_notes"]`. Actions: Adjust stock (reason
required), Record purchase (creates an `expenses` row with category
purchase and items), Add product.

**Finance** — tiles today / week / month from `settings["finance.summary"]`
(revenue, COGS, expenses, profit); COD pending with aging; margin per
product bar chart (one scale, labelled); underpricing suggestions; Add
expense form; Export CSV button (ledger).

**Brief & Activity** — today's brief text; weekly learnings when present;
a chat box → `agents.daily_brief.handle_owner_command` and show the reply;
live activity log = today's audit rows (agent, action, reason) with Undo
where `undo_json` exists (`store.apply_undo(audit_id)`).

**Settings** — one tab per agent generated from `REGISTRY` (bool→toggle,
int/float→slider or number, enum→select, list→multiselect or editable
list, str→text, time→time). Customer Agent tab additionally renders the
mode matrix (rows = message types, columns = auto/draft/off radio) and the
standard answers editor. "Reset to defaults" per tab. Every change calls
`store.set_setting(key, value, day, reason="settings screen")`.

## Rules

- Roman Urdu label under each English label where the registry provides one.
- Big buttons, no keyboard required (demo on a projector).
- Never block on an LLM call in the UI thread without a spinner.
- Works with stub agents (foundation) before real agents land.

## Tests (`tests/test_screens_smoke.py`)

Use `streamlit.testing.v1.AppTest`: app loads; each screen renders without
exception on a seeded store at day 1 and day 7 (fixtures provide seeded
stores); Needs-you counter matches a known fixture; Settings change writes
a setting.

## Done when

All screens render on the 7-day fixture store, the demo script in the
design doc §13 can be clicked through without touching the terminal.
