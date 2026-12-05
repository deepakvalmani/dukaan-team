# 10 · Shared contract (read first, everyone)

We are building **a Customer Agent for home chefs**. It talks to customers on
WhatsApp, negotiates inside the chef's rules, and hands complete orders to a
dashboard where the chef confirms, counters or rejects with one tap. The
chef has the final call; the agent does all the talking.

Spec: `docs/superpowers/specs/2026-12-05-homechef-design.md`.
Plan: `docs/superpowers/plans/2026-12-05-homechef-build.md`.

## Setup (5 min)

```powershell
git clone https://github.com/deepakvalmani/dukaan-team.git
cd dukaan-team
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # paste the team Gemini key; never commit .env
git checkout -b agent/<yourname>
```

Run the dashboard: `streamlit run app.py`. Run tests: `python -m pytest -q`.

## Rules of the road

1. One person per file area (see table). If you must touch another area,
   message the owner first.
2. Interfaces below are frozen. Need a change? Post it in the group, update
   this file, then change the code.
3. Commit every 10 minutes. Push often. PR to `main` when your checkpoint
   task is green.
4. Code enforces every rule; the model only proposes. If you find yourself
   trusting the model's price, stop.
5. No one types a customer message by hand in the demo except the judge.

## Ownership

| Area | Files | Brief |
|---|---|---|
| Customer Agent | `store.py` (new tables), `customer_agent.py`, `prompts/customer_agent.md`, `tests/test_guards.py`, `tests/test_flow.py` | 11 |
| Chef dashboard | `app.py`, `ui/*` | 12 |
| Twilio webhook | `webhook.py`, `outbound.py` | 13 |
| Menu content | `demo/menu.json`, `demo/conversations/*.json` | 14 |
| Pitch & demo | `docs/pitch/*`, proposal page | 15 |
| QA & video | `tests/test_flow.py` scenarios, rehearsal, video | 16 |

## Frozen interfaces

### Agent

```python
# customer_agent.py
def handle_inbound(store, phone: str, name: str | None, text: str, channel: str = "sim") -> dict:
    """One customer message in, one agent reply out. Returns:
    {"reply": str, "state": str, "conversation_id": int, "reason": str,
     "order_id": int | None, "guards": list[str], "source": "llm" | "fallback (..)"}"""

def chef_decide(store, order_id: int, decision: str, eta_minutes: int | None = None, note: str = "") -> dict:
    """decision in {"confirm", "counter", "reject"}. Returns
    {"customer_message": str, "state": str}"""
```

### Conversation states

`new, browsing, asking, building_cart, negotiating, collecting_details,
ready_for_chef, awaiting_chef, confirmed, rejected, closed, blocked`

### Order statuses

`awaiting_chef, confirmed, countered, rejected, delivered`

### Store helpers (SQLite, `store.py`)

```python
Store(path="dukaan.sqlite")
load_menu(path) -> None                 # demo/menu.json -> menu_items + rules
menu_items(available_only=False) -> list[dict]
menu_item(item_id) -> dict | None
upsert_menu_item(item: dict) -> int
rule(key, default=None) -> Any          # JSON-decoded
set_rule(key, value) -> None
all_rules() -> dict
get_or_create_conversation(phone, name, channel) -> dict
conversation(conversation_id) -> dict
conversations(state=None) -> list[dict]
update_conversation(conversation_id, **fields) -> None
add_message(conversation_id, direction, text, state_after=None, reason=None, source=None) -> int
messages(conversation_id, limit=10) -> list[dict]
create_order(conversation_id, customer_id, items, total, floor_total) -> int
orders(status=None) -> list[dict]
order(order_id) -> dict
update_order(order_id, **fields) -> None
add_flag(conversation_id, kind, evidence) -> int
flags(status="open") -> list[dict]
audit(agent, action, entity, entity_id, reason) -> None
audit_rows(limit=50) -> list[dict]
today_counts() -> dict   # {"conversations", "orders", "chef_actions", "auto_replies"}
reset_demo() -> None     # drop data, load_menu, replay demo/conversations/seed_*.json
```

`direction` is `"in"` (customer) or `"out"` (agent/chef).
`cart_json` is a list of `{"item_id", "name", "qty", "unit_price", "add_ons": [{"name","price"}]}`.
`delivery_json` is `{"mode": "delivery"|"pickup", "area": str|None, "address": str|None, "fee": int}`.

### Menu JSON (`demo/menu.json`)

```json
{
  "shop": {"name": "Amna's Kitchen", "signature": "- Amna's Kitchen"},
  "rules": {"negotiation.style": "bundle_first", "negotiation.max_discount_pct": 10,
            "negotiation.max_rounds": 3, "delivery.areas": {"Gulshan": 150},
            "delivery.pickup_allowed": true, "kitchen.hours": "11:00-22:00",
            "kitchen.buffer_minutes": 15, "kitchen.max_parallel_orders": 4,
            "chat.language": "roman_urdu", "chat.tone": "warm"},
  "items": [{
    "id": "biryani_chicken", "name": "Chicken Biryani", "description": "...",
    "price": 550, "floor_price": 500, "prep_minutes": 40,
    "ingredients": ["chicken", "basmati", "yogurt"], "allergens": ["dairy"],
    "add_ons": [{"name": "Raita", "price": 50}, {"name": "Shami", "price": 80}],
    "portions": ["single", "family (4)"], "daily_capacity": 20, "available_today": true
  }]
}
```

### LLM

Use `agents.llm_json(system: str, user: str) -> dict`. It loads `.env`,
retries, and raises `RuntimeError` after 3 failures. Model is
`gemini-3.5-flash-lite` (the only one with quota on our key). Always have a
non-LLM fallback path.

## Checkpoints

- **T0 (40 min)**: simulator demo works end to end. Everyone merges.
- **T1 (+25)**: styled UI, menu editor, cart editor.
- **T2 (+20)**: Twilio sandbox from a real phone.

Integration happens together on `main` at each checkpoint. Shout early if
you are blocked; do not wait for the checkpoint.
