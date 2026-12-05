# Shared contract — read this before your agent brief

Every agent is built in its own chat by one person, against this contract.
If you follow it, your agent plugs into the orchestrator with one line.
The full design is in `docs/superpowers/specs/2026-12-05-dukaan-team-design.md`;
your brief quotes the parts you need.

## Repo rules

- Branch: `agent/<your-agent>` off `main`. Open a PR when done.
- You may create or edit ONLY:
  - `agents/<your_agent>.py`
  - `prompts/<your_agent>.md`
  - `tests/test_<your_agent>.py`
  - `tests/fixtures/<your_agent>/*` (your own fixture data)
  - one line in `agents/__init__.py` registering your agent
- Do not edit `core/`, `screens/`, `demo/`, or another agent. If `core/`
  is missing something you need, post in the group and the foundation owner
  adds it; do not work around it.
- Python 3.11+. `pip install -r requirements.txt`. Set `GEMINI_API_KEY`.
- Run tests: `pytest tests/test_<your_agent>.py -v`.
- Run the whole demo: `python -m dukaan_team.run_demo --days 2`.

## The interface every agent implements

```python
# agents/<your_agent>.py
from core.context import RunContext, AgentResult
from core.store import Store

NAME = "<your_agent>"           # e.g. "inventory"
TICKS = {"event"} | {"day"} | {"weekly"}   # which ticks you run on

def run(store: Store, ctx: RunContext) -> AgentResult:
    ...
```

Register it: in `agents/__init__.py` add `from . import <your_agent>` and
append the module to `REGISTRY` in the position the orchestrator order says
(chat_analyzer, customer_agent, inventory, finance, leads, daily_brief).

### RunContext (you receive)

| field | type | meaning |
|---|---|---|
| `day` | int | simulated day counter, 1-based |
| `tick` | `"event" \| "day" \| "weekly"` | why you are being run |
| `events` | list[Event] | on an event tick: the new events; else `[]` |
| `settings` | dict | your agent's keys (`"inventory.*"`) plus `"shop.*"` and `"learn.*"`, already merged with defaults |
| `llm` | LLM | see below |
| `log` | logger | use it; do not print |

### Store (you read/write)

Typed helpers over SQLite; the schema is in `core/schema.sql`. The ones you
will use are listed in your brief. All writes go through the Store, which
writes the audit row for you when you pass `reason=`.

```python
store.get_setting(key, default=None) / store.set_setting(key, value, day, reason)
store.get_customer_by_phone(phone) -> Customer | None
store.upsert_customer(**fields) -> Customer
store.get_product_by_alias(text) -> Product | None      # exact alias/name/sku match
store.list_products(active=True) -> list[Product]
store.adjust_stock(product_id, delta, day, reason)
store.add_order(**fields) -> Order ; store.update_order(order_id, day, reason, **fields)
store.list_orders(status=None, since_day=None) -> list[Order]
store.add_reply(**fields) -> Reply ; store.list_replies(day=None, status=None)
store.add_lead(**fields) ; store.list_leads(status="open")
store.add_ledger(day, kind, amount, ref_type, ref_id, category=None, note=None)
store.ledger_sum(kind, since_day=None, until_day=None) -> int
store.add_flag(**fields) ; store.list_flags(day=None, status="open")
store.add_correction(**fields) ; store.recent_corrections(agent, n) -> list[Correction]
store.log_audit(day, agent, action, entity, entity_id, inputs, decision, reason, undo=None)
store.add_reminder(due_day, kind, payload) ; store.due_reminders(day)
store.save_brief(day, text, sections, weekly_learnings=None)
store.mark_event_processed(event_id, classification, confidence, extracted)
```

Dataclasses (`core/models.py`): `Event, Customer, Product, Order, Reply,
Lead, Flag, Correction`. Field names match the schema columns in the design
doc §6.

### LLM

```python
result = ctx.llm.json(
    system=open("prompts/<your_agent>.md").read(),
    user=json.dumps(payload),
    schema=YourPydanticModel,     # or a JSON schema dict
    model="fast" | "strong",      # fast = classification; strong = extraction, drafts
)
```
Returns an instance of your schema. Raises `LLMError` on failure after 2
retries; catch it, log, and degrade (skip the item, mark it `pending_confirm`),
never crash the tick. Every classify/extract schema must include
`confidence: float` in `[0, 1]`.

### AgentResult (you return)

```python
AgentResult(
    writes=int,                       # rows you created/updated
    escalations=[{"kind": "order_pending", "entity": "order", "id": 12, "reason": "conf 0.71"}],
    summary="7 messages: 3 orders (1 pending), 2 questions, 1 scam flagged",
)
```

## Rules that apply to every agent

1. Read every threshold and behaviour from `ctx.settings`. No magic numbers.
2. Idempotent: running the same tick twice must not double-write. Check
   before you insert (e.g. an order for the same `source_event_id`).
3. Below-threshold confidence never enters the books silently: route to
   `pending_confirm` / `flags` / `draft`.
4. Never auto-send anything on `scam`, `harassment`, `dispute`.
5. Inject the last `ctx.settings["<agent>.corrections_window"]` corrections
   (default 20) for your agent into your prompt when relevant.
6. Roman Urdu where the seller or customer writes Roman Urdu; mirror the
   language of the thread. Short sentences, no formal Urdu script.
7. Log one audit row per decision with a human-readable `reason`.
8. Tests run with `ctx.llm` replaced by `FakeLLM` (`tests/conftest.py`)
   that returns canned JSON; your tests must not call the network.

## Fixtures you can rely on (from `demo/`)

- `demo/catalogue.json`: 6 products × variants with cost, price, stock,
  aliases, supplier.
- `demo/day_1.json` … `demo/day_7.json`: events per day
  (`{day, ts, channel, sender_phone, sender_name, text}`).
- `demo/customers_seed.json`: 12 customers, two with history.
- `tests/conftest.py`: `store()` fixture = fresh SQLite seeded with the
  catalogue and customers; `ctx(day, tick, events=[], settings={})` fixture;
  `FakeLLM(responses: list[dict])`.

## Definition of done (every agent)

- `pytest tests/test_<your_agent>.py -v` green, ≥ 6 tests, including one
  idempotency test and one low-confidence routing test.
- `python -m dukaan_team.run_demo --days 2 --only <your_agent>` runs without
  error and prints your summaries.
- `prompts/<your_agent>.md` exists and the system prompt reads its
  behaviour from settings passed in the user payload (not hard-coded).
- PR description: what it does, what it does not do yet, sample output.
