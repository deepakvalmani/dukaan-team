# Home Chef Customer Agent — build plan

**Spec:** `docs/superpowers/specs/2026-12-05-homechef-design.md` (v3). Read it first.

**Goal:** one Customer Agent that negotiates food orders on WhatsApp inside the
chef's rules, hands complete orders to a chef dashboard for one-tap
confirmation, and relays the decision back. Demoable live in the simulator and
on the Twilio WhatsApp sandbox.

**Tech:** Python 3.11+, SQLite via `store.py`, Gemini `gemini-3.5-flash-lite`
via `agents.llm_json`, Streamlit 1.68 dashboard, FastAPI + ngrok for Twilio.

## Global constraints

- Reuse `store.py` (SQLite helpers, settings, audit) and `agents.llm_json` /
  `agents.llm_available` (dotenv, retries, fallback). Do not write a second
  LLM wrapper.
- Every price, capacity, time and transition check lives in code
  (`customer_agent.py` guards). The model only proposes.
- Nothing is sent to a customer without passing the guards; the chef is the
  only one who can confirm an order.
- Language: Roman Urdu + English. Signature from rule `chat.signature`.
- Never commit `.env`. Model and key come from `.env` (`GEMINI_API_KEY`,
  `GEMINI_MODEL`, Twilio vars in T2).
- Branch per person: `agent/<name>`. PRs to `main`. Small commits.
- `python -m pytest -q` must pass on `main` at each checkpoint.

## Files

| File | Owner | Role |
|---|---|---|
| `store.py` | Customer Agent | add tables: menu_items, rules, conversations, messages, orders (new), flags; helpers listed in brief 11 |
| `customer_agent.py` | Customer Agent | `handle_inbound`, `chef_decide`, guards, state machine |
| `prompts/customer_agent.md` | Customer Agent | system prompt (JSON output contract) |
| `demo/menu.json` | Menu content | menu items + rules + 2 seeded conversations |
| `demo/conversations/*.json` | Menu content / QA | scripted inbound sequences for tests and demo |
| `app.py` | Dashboard | Streamlit: Orders board, Live chat, Menu & rules, Activity, Settings |
| `ui/` (`board.py`, `chat.py`, `styles.py`) | Dashboard | components and CSS |
| `webhook.py` | Twilio | FastAPI inbound webhook + outbound sender |
| `tests/test_guards.py`, `tests/test_flow.py` | Customer Agent + QA | guard unit tests; scripted end-to-end run with LLM stubbed |
| `docs/pitch/*` | Pitch | script, slides copy, judge Q&A |

## Interfaces (frozen; see brief 10)

```python
customer_agent.handle_inbound(store, phone, name, text, channel="sim") -> dict
customer_agent.chef_decide(store, order_id, decision, eta_minutes=None, note="") -> dict
store.load_menu(path) ; store.menu_items() ; store.rule(key) ; store.set_rule(key, value)
store.get_or_create_conversation(phone, name, channel) ; store.conversation(id)
store.add_message(conversation_id, direction, text, state_after, reason, source)
store.messages(conversation_id, limit=10) ; store.update_conversation(id, **fields)
store.conversations(state=None) ; store.create_order(...) ; store.orders(status=None)
store.update_order(id, **fields) ; store.add_flag(conversation_id, kind, evidence)
store.audit(agent, action, entity, entity_id, reason) ; store.audit_rows(limit)
```

## Checkpoint T0 (target 40 min from kickoff) — demoable in the simulator

Done when: a judge can type the demo script in Live chat, see the counter at
floor price, the handoff card in *Awaiting you*, click Confirm, and see the
customer message. `pytest` green.

### Task 1 — Store schema + menu loader (Customer Agent, 10 min)
- Add tables from spec §6 to `store.py` `_init()`.
- `load_menu(path)` reads `demo/menu.json` → upserts `menu_items` and `rules`.
- Helpers in brief 11. Test: `tests/test_store.py::test_load_menu_and_rules`.

### Task 2 — Guards (Customer Agent, 10 min, TDD)
`customer_agent.py`:
```python
def apply_guards(store, conv: dict, proposal: dict, now: datetime) -> tuple[dict, list[str]]
```
Returns the corrected proposal and the list of guard reasons that fired.
Tests in `tests/test_guards.py`:
- `test_below_floor_is_countered` (unit_price 450, floor 500 → price 500, reason "floor")
- `test_capacity_cap` (qty 10, remaining 4 → qty 4 + reason)
- `test_time_too_soon_pushed` (requested now+10, prep 40 + buffer 15 → now+55)
- `test_unknown_area_offers_pickup`
- `test_max_rounds_hands_off` (rounds 3 → state ready_for_chef, offer attached)
- `test_scam_blocks` ("OTP bhejo" → state blocked, flag)
- `test_ready_requires_fields` (missing time → stays collecting_details)

### Task 3 — `handle_inbound` + prompt (Customer Agent, 10 min)
- Build payload: state, cart, rules, menu (compact), last 10 messages, now.
- `llm_json(system, user)` → proposal; on `RuntimeError` use
  `heuristic_turn()` (menu/price lookup + polite ask) so the demo never dies.
- `apply_guards` → save message pair, update conversation, create order on
  `ready_for_chef` → status `awaiting_chef`; audit each step.
- `tests/test_flow.py::test_demo_script` runs the 3-message demo with
  `llm_json` monkeypatched to canned proposals; asserts an `awaiting_chef`
  order with total ≥ floor total.

### Task 4 — `chef_decide` (Customer Agent, 5 min)
- confirm → order confirmed, `ready_at = now + eta`, conversation `confirmed`,
  message "Confirmed ✅ … {eta} min". counter → `countered`, message with new
  price/time, conversation back to `negotiating` with rounds reset to 0.
  reject → `rejected`, polite message with note.
- Returns `{"customer_message", "state"}`; for `channel == "whatsapp"` calls
  `outbound.send(phone, text)` if configured (T2), else just stores it.

### Task 5 — Dashboard T0 (Dashboard, 25 min, in parallel from minute 0)
- Against the frozen interface, using `demo/menu.json` and a stub
  `customer_agent` until Task 3 merges (brief 12 includes the stub).
- Tabs: **Orders** (4 columns, cards, drawer with Confirm/ETA, Counter,
  Reject), **Live chat** (customer picker, input, bubbles, state chip + reason),
  **Menu & rules** (read-only tables in T0), **Activity** (audit rows +
  today counters).
- Sidebar: shop name, LLM status (`agents.llm_available()`), "Reset demo"
  (delete sqlite, `load_menu`, replay `demo/conversations/seed_*.json`).

### Task 6 — Menu + seeds (Menu content, 15 min, parallel)
`demo/menu.json` with 8 items (brief 14), rules from spec §8, and
`demo/conversations/seed_confirmed.json`, `seed_negotiating.json`,
`demo_script.json`.

### Integration T0 (everyone, 10 min)
Merge order: store → agent → dashboard → content. Run
`streamlit run app.py`, walk the demo script live on flash-lite, fix
mismatches. Tag `t0`.

## Checkpoint T1 (+25 min) — robust UI

- Styled board (`ui/styles.py`): WhatsApp-green chat, column headers with
  counts, highlighted *Awaiting you*, margin chip (agreed vs floor), elapsed
  time, empty states, error toast when LLM falls back (shows reason).
- Menu & rules editor with validation (floor ≤ price, prep > 0, capacity ≥ 0,
  areas JSON) → `store.set_rule` / `store.upsert_menu_item`.
- Agent cards in Activity (Customer Agent → Guard → Chef) lighting up for the
  last turn.
- Cart editor in drawer (qty/price) before Confirm.
- Tests: `tests/test_menu_validation.py`.
- Tag `t1`.

## Checkpoint T2 (+20 min) — Twilio sandbox

- `webhook.py`: `POST /twilio` (form: From, Body, ProfileName) →
  `handle_inbound(channel="whatsapp")` → TwiML `<Response><Message>`.
  `GET /health`.
- `outbound.py`: `send(phone, text)` via Twilio REST; no-op with a log line
  when env vars missing.
- Run: `uvicorn webhook:app --port 8000` + `ngrok http 8000`; paste URL into
  the sandbox "When a message comes in".
- Dashboard Settings shows Twilio status (env present / last inbound ts).
- Judge's phone joins sandbox (`join <code>`), types the demo script.
- Tag `t2`.

## Demo rehearsal (10 min, QA)
Run `demo/conversations/demo_script.json` twice live; record a fallback
screen video; check the 3-minute script in spec §9 with a stopwatch.

## Risks
- Gemini quota: flash-lite only; retries + heuristic fallback; show the
  fallback reason in the UI, never a blank reply.
- Model inventing prices: guards rewrite the reply; test covers it.
- ngrok URL changes on restart: keep the ngrok tab open all session.
- Streamlit rerun flicker on chat: keep chat state in `st.session_state`,
  rerun only after the agent reply is stored.
