# KaamCrew Accounts, Setup and Restyled Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the single-shop KaamCrew demo into a multi-chef product: Google sign-in, per-shop MongoDB data, a setup wizard, settings, a public chat link, a Connect WhatsApp page, and every screen in the landing-page design.

**Architecture:** One FastAPI app in `vercel-app/` (deployed to Vercel) serves Jinja2 pages plus JSON APIs. `MongoStore.for_shop(shop_id)` gives the unchanged `customer_agent` a shop-bound store with the same method names as the SQLite `Store`. Server-side sessions in MongoDB, cookie `kc_session`. The agent gains a language string table and nothing else.

**Tech Stack:** Python 3.12, FastAPI, Jinja2, pymongo, mongomock (tests), httpx (Google token exchange), itsdangerous (CSRF tokens), pytest. Plain CSS + vanilla JS on the front end. Gemini via existing `agents.py`.

**Spec:** `docs/superpowers/specs/2026-12-05-kaamcrew-accounts-design.md`

## Global Constraints

- Vercel Python functions: no background processes, read-only disk, requests must finish within 10 to 60 s.
- Database: MongoDB Atlas M0 via `MONGODB_URI`, database name `kaamcrew`, driver `pymongo` (sync).
- Auth: Google OAuth 2.0 authorization code flow, scopes `openid email profile`; plus "Try the demo" (no Google). Cookie `kc_session`, `HttpOnly`, `SameSite=Lax`, `Secure` when `BASE_URL` starts with `https`, 30-day expiry.
- Secrets only in Vercel env vars and local `.env`: `MONGODB_URI`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `SESSION_SECRET`, `ADMIN_TOKEN`, `BASE_URL`. Never commit or print them.
- Every shop-scoped document carries `shop_id` (string). No store method may read across shops.
- `customer_agent.py` guard and state logic unchanged except: language string table (spec 8b.7) and empty-areas wording (8b.1). Root `tests/` (55 tests) must keep passing on SQLite.
- `vercel-app/` keeps copies of `agents.py`, `store.py`, `customer_agent.py`, `agent_strings.py`, `prompts/customer_agent.md`, `demo/menu.json`; `scripts/sync_vercel_app.py` re-copies them. Vercel bundles only `vercel-app/`.
- Design tokens: `--ink #132B2D --teal #1C4042 --amber #F0A634 --green #25D366 --bg #EEF3F1 --muted #6b7c7d`, font Plus Jakarta Sans, cards 16 to 20 px radius with `1px solid rgba(19,43,45,.06)` border.
- Languages: `chat.language` in `roman_urdu | english | mixed`; `mixed` uses the Roman Urdu string set.
- Demo shops: slug `amnas-kitchen-<4 lowercase alnum>`, `demo: true`, `expires_at` 24 h, TTL index; demo sessions cannot delete the shop, change the slug or edit the profile.

## Review Focus

1. Two shops with the same customer phone number: each must get its own conversation and customer record (Task 4 test `test_same_phone_two_shops_separate_conversations`).
2. A chef whose Google account changes display name or picture signs in again: the user record updates, the shop link is kept (Task 5 test `test_google_login_updates_profile_keeps_shop`).
3. A shop name that produces an existing slug (`Amna's Kitchen` twice): second shop gets a suffixed slug, never a crash or a shared slug (Task 6 test `test_slug_collision_suffix`).
4. A public-chat visitor sends 21 messages in ten minutes: the 21st is refused with a polite message, and the chef's board is not flooded (Task 13 test `test_public_chat_rate_limit`).
5. A session cookie for a deleted shop or expired session hits `/app`: redirect to `/login`, no 500 (Task 5 test `test_expired_session_redirects`, Task 12 test `test_deleted_shop_session_redirects`).

---

## File structure

```
agent_strings.py                 (new, root) language table used by customer_agent.py
customer_agent.py                (modify) use agent_strings; empty-areas wording
scripts/sync_vercel_app.py       (new) copy root modules into vercel-app/
vercel-app/
  index.py                       (rewrite) app factory, mounts routers, static, templates
  config.py                      (new) env var access, BASE_URL, cookie flags
  mongo_store.py                 (new) MongoStore + ShopStore (shop-bound view)
  auth.py                        (new) sessions, Google OAuth, current_user/current_shop deps, CSRF
  shops.py                       (new) default_rules, slugify, create_shop, demo snapshot, webhook secret
  strings_ui.py                  (new) pretty state / agent labels / action labels for pages
  routes_pages.py                (new) HTML routes: /, /login, /setup/*, /app/*, /settings, /c/{slug}
  routes_api.py                  (new) JSON routes under /api/* (session-bound)
  routes_public.py               (new) /api/public/{slug}/chat, /hook/{slug}/{secret}, /auth/*
  templates/base.html, landing.html, login.html, setup.html, app/orders.html, app/chat.html,
            app/menu.html, app/customers.html, app/activity.html, app/whatsapp.html,
            app/settings.html, public_chat.html, partials/nav.html, partials/topbar.html,
            partials/kpis.html
  static/kc.css, static/app.js, static/chat.js
  demo/snapshot.json             (new) precomputed demo state
  tests/conftest.py, test_mongo_store.py, test_scoping.py, test_auth.py, test_shops.py,
        test_wizard.py, test_public.py, test_hook.py, test_agent_compat.py
  requirements.txt               (modify) add jinja2, pymongo, httpx, itsdangerous, mongomock, python-multipart
scripts/e2e_demo.py              (new) HTTP end-to-end against a running app
```

---

### Task 1: Agent language string table

**Files:**
- Create: `agent_strings.py`
- Modify: `customer_agent.py` (lines 30-31, 189-319, 400-463, 511-556, 588-603)
- Test: `tests/test_strings.py`

**Interfaces:**
- Produces: `agent_strings.S(rules: dict) -> dict[str, str]` returning the string set for `rules.get("chat.language")`; keys listed in step 3. `agent_strings.LANGS = ("roman_urdu", "english", "mixed")`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_strings.py
import customer_agent as agent
from agent_strings import S, LANGS

def test_english_set_has_every_key_roman_urdu_has():
    ru, en = S({"chat.language": "roman_urdu"}), S({"chat.language": "english"})
    assert set(ru) == set(en) and all(en[k] for k in en)

def test_mixed_uses_roman_urdu():
    assert S({"chat.language": "mixed"}) == S({"chat.language": "roman_urdu"})

def test_unknown_language_falls_back_to_roman_urdu():
    assert S({"chat.language": "french"}) == S({"chat.language": "roman_urdu"})

def test_hold_message_english(store, no_llm):
    store.set_rule("chat.language", "english")
    c = store.get_or_create_conversation("0300-1", "Zed")
    store.update_conversation(c["id"], state="awaiting_chef")
    out = agent.handle_inbound(store, "0300-1", "Zed", "hello?")
    assert out["reply"] == "The chef is looking at your order, I will confirm in 2 minutes."

def test_floor_note_english(store, no_llm, frozen_now):
    store.set_rule("chat.language", "english")
    store.set_rule("negotiation.style", "firm")
    out = agent.handle_inbound(store, "0300-2", "Ali", "2 plate biryani 400 mein do")
    assert "cannot go below Rs" in out["reply"]

def test_confirm_message_english(store, no_llm, frozen_now):
    store.set_rule("chat.language", "english")
    c = store.get_or_create_conversation("0300-3", "Sara")
    oid = store.create_order(c["id"], c["customer_id"], [{"item_id": "biryani_chicken", "name": "Chicken Biryani", "qty": 1, "unit_price": 550}], 550)
    msg = agent.chef_decide(store, oid, "confirm", eta_minutes=30)["customer_message"]
    assert msg.startswith("Order confirmed ✅") and "ready in 30 min" in msg

def test_empty_areas_says_pickup_only(store, no_llm, frozen_now):
    store.set_rule("delivery.areas", {})
    out = agent.handle_inbound(store, "0300-4", "Bilal", "1 biryani Clifton deliver kar do 8 baje")
    assert "sirf pickup" in out["reply"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_strings.py -v`
Expected: FAIL with `ModuleNotFoundError: agent_strings`

- [ ] **Step 3: Create `agent_strings.py`**

A dict `STRINGS = {"roman_urdu": {...}, "english": {...}}` with these keys (values for Roman Urdu are the current literals in `customer_agent.py`; English is a plain translation): `hold`, `handoff`, `empty_prompt` ("Ji? Kya order karna chahenge?"), `fallback_prompt` ("Ji, batayein?"), `unavailable` (`{item}`), `floor` (`{item}`, `{floor}`, `{sweet}`), `sweet` (`{addon}`), `full_today` (`{item}`), `capacity` (`{remaining}`, `{item}`), `area_pickup` (`{bad}`, `{areas}`), `area_none` (`{bad}`, `{areas}`), `pickup_only` ("Sirf pickup hai, delivery nahi hoti." / "We only do pickup, no delivery."), `time_too_soon` (`{req}`, `{earliest}`), `earliest` (`{t}`), `ask_chef_offer`, `ask_items`, `ask_delivery`, `ask_time`, `ask_name`, `price_check` (`{q}`, `{item}`), `noted`, `noted_qty` (`{q}`, `{item}`, `{price}`), `thanks` (`{name}`), `great`, `welcome_back` (`{name}`, `{usual}`, `{menu}`), `menu_opener` (`{opener}`, `{menu}`), `default_opener` ("Ji!"), `item_price` (`{item}`, `{price}`, `{prep}`), `item_ingredients` (`{item}`, `{ingredients}`), `confirm` (`{items}`, `{total}`, `{eta}`, `{time}`, `{note}`), `counter` (`{note}`), `counter_default_note`, `reject` (`{note}`). English `confirm` = `"Order confirmed ✅ {items}, total Rs {total}. Ready in {eta} min, with you by {time}. {note}"`; English `hold` = `"The chef is looking at your order, I will confirm in 2 minutes."`; English `floor` = `"{item} cannot go below Rs {floor}{sweet}."`.

`def S(rules: dict) -> dict[str, str]` returns `STRINGS["english"]` when `rules.get("chat.language") == "english"`, else `STRINGS["roman_urdu"]`.

- [ ] **Step 4: Use the table in `customer_agent.py`**

Replace every literal listed in step 3 with `S(rules)[key].format(...)`. `HOLD_MESSAGE`/`HANDOFF_MESSAGE` stay as module constants for the Roman Urdu values (tests import them) but `handle_inbound` uses `S(rules)["hold"]` / `["handoff"]`. In `apply_guards` step 3: when `delivery.mode == "delivery"` and `areas` is empty, append `reasons "area"`, note `pickup_only`, and set `delivery = {"mode": "pickup", "area": None, "address": None, "fee": 0}` when pickup is allowed, else `delivery["mode"] = None`.

- [ ] **Step 5: Run all root tests**

Run: `python -m pytest -q`
Expected: 62 passed (55 + 7 new)

- [ ] **Step 6: Create `scripts/sync_vercel_app.py`**

Copies `agents.py store.py customer_agent.py agent_strings.py prompts/customer_agent.md demo/menu.json` from the repo root into `vercel-app/` (same relative paths). Run it: `python scripts/sync_vercel_app.py` prints the six paths copied.

- [ ] **Step 7: Commit**

```bash
git add agent_strings.py customer_agent.py tests/test_strings.py scripts/sync_vercel_app.py vercel-app/
git commit -m "feat(agent): language string table (roman urdu / english), pickup-only wording for shops without areas"
```

---

### Task 2: MongoStore: menu, rules, shop binding

**Files:**
- Create: `vercel-app/mongo_store.py`, `vercel-app/tests/conftest.py`, `vercel-app/tests/test_mongo_store.py`
- Modify: `vercel-app/requirements.txt`

**Interfaces:**
- Produces: `class MongoStore:` `__init__(self, client: pymongo.MongoClient, db_name: str = "kaamcrew")`; `ensure_indexes(self) -> None`; `for_shop(self, shop_id: str) -> "ShopStore"`; `db` attribute.
- Produces: `class ShopStore:` bound to one `shop_id`; methods in this task: `load_menu(path) -> None`, `upsert_menu_item(item: dict) -> str`, `menu_items(available_only=False) -> list[dict]` (each dict has `id` = item_id, `remaining`), `menu_item(item_id) -> dict | None`, `adjust_sold(item_id, delta) -> None`, `set_available(item_id, available) -> None`, `rule(key, default=None)`, `set_rule(key, value)`, `all_rules() -> dict`, `audit(agent, action, target_type, target_id, reason) -> None`, `audit_rows(limit=50) -> list[dict]`, `reset_sold_if_new_day(today: str) -> None`.
- `all_rules()` returns `shops.rules` only (no Amna fallback); missing keys come from `shops.default_rules()` of Task 6, so in this task `all_rules()` returns the stored dict as-is.

- [ ] **Step 1: Add dependencies**

Append to `vercel-app/requirements.txt`: `pymongo>=4.6,<5`, `jinja2>=3.1,<4`, `httpx>=0.27,<1`, `itsdangerous>=2.1,<3`, `python-multipart>=0.0.9,<1`, `mongomock>=4.1,<5`, `pytest>=8.2,<9`. Run `pip install -r vercel-app/requirements.txt`.

- [ ] **Step 2: Write the conftest and failing tests**

```python
# vercel-app/tests/conftest.py
import sys; from pathlib import Path
APP = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(APP))
import mongomock, pytest
from mongo_store import MongoStore

@pytest.fixture
def mstore():
    s = MongoStore(mongomock.MongoClient(), "kaamcrew_test"); s.ensure_indexes(); return s

@pytest.fixture
def shop(mstore):
    sid = str(mstore.db.shops.insert_one({"name": "Test Kitchen", "slug": "test-kitchen", "rules": {"chat.language": "roman_urdu", "delivery.areas": {"Gulshan": 150}, "negotiation.style": "bundle_first", "negotiation.allow_free_addon_as_sweetener": True, "chat.signature": "- Test"}}).inserted_id)
    st = mstore.for_shop(sid); st.load_menu(APP / "demo" / "menu.json"); return st
```

```python
# vercel-app/tests/test_mongo_store.py
def test_menu_roundtrip(shop):
    b = shop.menu_item("biryani_chicken")
    assert b["id"] == "biryani_chicken" and b["price"] == 550 and b["remaining"] == 20
    shop.adjust_sold("biryani_chicken", 3); assert shop.menu_item("biryani_chicken")["remaining"] == 17
    shop.set_available("biryani_chicken", False)
    assert "biryani_chicken" not in [i["id"] for i in shop.menu_items(available_only=True)]

def test_upsert_keeps_sold_today(shop):
    shop.adjust_sold("biryani_chicken", 2)
    item = shop.menu_item("biryani_chicken"); item["price"] = 600; shop.upsert_menu_item(item)
    b = shop.menu_item("biryani_chicken"); assert b["price"] == 600 and b["sold_today"] == 2

def test_rules(shop):
    assert shop.rule("negotiation.style") == "bundle_first"
    shop.set_rule("negotiation.max_rounds", 2); assert shop.all_rules()["negotiation.max_rounds"] == 2

def test_sold_reset_new_day(shop):
    shop.adjust_sold("biryani_chicken", 5)
    shop.reset_sold_if_new_day("2026-12-06"); assert shop.menu_item("biryani_chicken")["sold_today"] == 0
    shop.adjust_sold("biryani_chicken", 1); shop.reset_sold_if_new_day("2026-12-06")
    assert shop.menu_item("biryani_chicken")["sold_today"] == 1

def test_audit(shop):
    shop.audit("chef", "edit_menu", "menu_item", 0, "x"); assert shop.audit_rows(5)[0]["action"] == "edit_menu"
```

- [ ] **Step 3: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_mongo_store.py -v`
Expected: FAIL `ModuleNotFoundError: mongo_store`

- [ ] **Step 4: Implement `mongo_store.py` (menu, rules, audit, binding)**

`menu_items` documents keyed `(shop_id, item_id)`; `_menu_row` maps `item_id -> id` and adds `remaining = max(0, daily_capacity - sold_today)`. `load_menu` reads the same JSON shape as the SQLite store (`shop`, `rules`, `items`) and stores `rules` with `$set` of each key into `shops.rules`. `reset_sold_if_new_day(today)` compares with `shops.sold_reset_day` and zeroes `sold_today` when different. `audit` inserts `{shop_id, ts, agent, action, target_type, target_id, reason}` and `audit_rows` returns newest first with an integer `id` field (count-based sequence stored in `shops.audit_seq` via `$inc`).

- [ ] **Step 5: Run tests**

Run: `cd vercel-app && python -m pytest tests/test_mongo_store.py -v`
Expected: 5 passed

- [ ] **Step 6: Commit**

```bash
git add vercel-app/mongo_store.py vercel-app/tests vercel-app/requirements.txt
git commit -m "feat(store): MongoStore with shop-bound menu, rules and audit"
```

---

### Task 3: MongoStore: customers, conversations, messages, orders, reports

**Files:**
- Modify: `vercel-app/mongo_store.py`
- Test: `vercel-app/tests/test_mongo_store.py` (append), `vercel-app/tests/test_agent_compat.py`

**Interfaces:**
- Produces on `ShopStore`: `get_or_create_conversation(phone, name=None, channel="sim") -> dict` (keys as SQLite `_conv_row`: `id`, `customer_id`, `phone`, `name`, `state`, `cart`, `delivery`, `requested_time`, `rounds`, `last_offer`, `agent_paused`, `updated_at`, `created_at`), `conversation(id) -> dict | None`, `conversations(state=None) -> list[dict]`, `update_conversation(id, **fields)`, `set_customer_name(customer_id, name)`, `add_message(conversation_id, direction, text, state_after=None, reason="", source="")`, `messages(conversation_id, limit=10) -> list[dict]` (oldest first, each with `ts`), `create_order(conversation_id, customer_id, items, total, floor_total=0) -> str`, `orders(status=None) -> list[dict]` (each with `items`, `phone`, `name`), `order(id)`, `update_order(id, **fields)`, `set_paused(id, paused)`, `mark_delivered(id)`, `add_flag(conversation_id, kind, evidence) -> str`, `flags(status="open")`, `customer_history(phone) -> dict`, `customers() -> list[dict]` (with `orders_count`, `last_order_at`, `total_spent`), `day_report() -> dict`, `today_counts() -> dict`, `clear_chats() -> None` (deletes conversations, messages, orders, flags, audit, customers of this shop).
- All ids are strings (ObjectId hex). `conversations()` without state returns newest `updated_at` first.

- [ ] **Step 1: Write the failing tests**

Append to `test_mongo_store.py`:

```python
def test_conversation_and_messages(shop):
    c = shop.get_or_create_conversation("0300-1112222", "Sana"); assert c["state"] == "new" and c["cart"] == []
    assert shop.get_or_create_conversation("0300-1112222")["id"] == c["id"]
    shop.add_message(c["id"], "in", "salam"); shop.add_message(c["id"], "out", "wa alaikum", state_after="browsing", source="llm")
    m = shop.messages(c["id"]); assert [x["direction"] for x in m] == ["in", "out"] and m[1]["state_after"] == "browsing"
    shop.update_conversation(c["id"], state="negotiating", cart=[{"item_id": "biryani_chicken", "qty": 2}])
    assert shop.conversation(c["id"])["cart"][0]["qty"] == 2 and shop.conversations("negotiating")[0]["id"] == c["id"]

def test_orders_and_reports(shop):
    c = shop.get_or_create_conversation("0300-1", "Ali")
    oid = shop.create_order(c["id"], c["customer_id"], [{"item_id": "biryani_chicken", "name": "Chicken Biryani", "qty": 2, "unit_price": 500}], 1000, 1000)
    o = shop.order(oid); assert o["status"] == "awaiting_chef" and o["name"] == "Ali" and o["items"][0]["qty"] == 2
    shop.update_order(oid, status="confirmed", eta_minutes=40, ready_at="2026-12-05 19:00")
    shop.mark_delivered(oid); assert shop.order(oid)["status"] == "delivered" and shop.conversation(c["id"])["state"] == "closed"
    assert shop.day_report()["revenue"] == 1000 and shop.today_counts()["orders"] == 1
    assert shop.customer_history("0300-1")["orders"] == 1 and shop.customers()[0]["total_spent"] == 1000

def test_pause_and_flags(shop):
    c = shop.get_or_create_conversation("0300-9", None)
    shop.set_paused(c["id"], True); assert shop.conversation(c["id"])["agent_paused"] == 1
    shop.add_flag(c["id"], "scam", {"text": "otp"}); assert shop.flags()[0]["kind"] == "scam"

def test_clear_chats_keeps_menu(shop):
    shop.get_or_create_conversation("0300-9", None); shop.clear_chats()
    assert shop.conversations() == [] and len(shop.menu_items()) > 0
```

```python
# vercel-app/tests/test_agent_compat.py  (re-runs root guard/flow tests on ShopStore)
import sys; from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "tests"))
import pytest, mongomock
from mongo_store import MongoStore
import customer_agent
from conftest import NOW  # root tests/conftest.py

@pytest.fixture
def store(request):
    s = MongoStore(mongomock.MongoClient(), "compat"); s.ensure_indexes()
    sid = str(s.db.shops.insert_one({"name": "T", "slug": "t", "rules": __import__("json").loads((ROOT / "demo" / "menu.json").read_text(encoding="utf-8"))["rules"]}).inserted_id)
    st = s.for_shop(sid); st.load_menu(ROOT / "tests" / "fixtures" / "menu_small.json"); return st

from test_guards import *   # noqa
from test_flow import *     # noqa
```

(`frozen_now` and `no_llm` come from the root conftest via `pytest_plugins = ["conftest"]` at the top of this file.)

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests -v`
Expected: new tests FAIL with `AttributeError` on missing methods.

- [ ] **Step 3: Implement the methods**

`customers` collection upserted by `(shop_id, phone)`; `get_or_create_conversation` finds the newest conversation for the phone whose `state` is in the agent's active set (`new browsing asking building_cart negotiating collecting_details ready_for_chef awaiting_chef`), else inserts a new one with `name = name or phone`. `mark_delivered` also sets the conversation `closed` and audits `delivered`. `day_report` and `today_counts` compute the same keys the SQLite versions return (`revenue, above_floor, lowballs_held, top_items, confirmed, delivered, chats, blocked, rejected, chef_taps, auto_replies, conversations, orders, chef_actions`). `lowballs_held` counts audit rows `agent == "guard"` whose reason contains `floor`.

- [ ] **Step 4: Run all vercel-app tests**

Run: `cd vercel-app && python -m pytest tests -q`
Expected: all pass, including every re-run guard and flow test.

- [ ] **Step 5: Commit**

```bash
git add vercel-app/mongo_store.py vercel-app/tests
git commit -m "feat(store): conversations, orders, reports on MongoStore; agent tests pass on Mongo"
```

---

### Task 4: Shop scoping proof

**Files:**
- Test: `vercel-app/tests/test_scoping.py`

- [ ] **Step 1: Write the tests**

```python
def two_shops(mstore):
    ids = [str(mstore.db.shops.insert_one({"name": n, "slug": n.lower(), "rules": {"delivery.areas": {}, "chat.signature": "- " + n}}).inserted_id) for n in ("A", "B")]
    a, b = (mstore.for_shop(i) for i in ids)
    for s in (a, b): s.load_menu(APP / "demo" / "menu.json")
    return a, b

def test_same_phone_two_shops_separate_conversations(mstore):
    a, b = two_shops(mstore)
    ca = a.get_or_create_conversation("0300-1", "X"); cb = b.get_or_create_conversation("0300-1", "Y")
    assert ca["id"] != cb["id"] and a.conversation(cb["id"]) is None and b.conversations()[0]["name"] == "Y"

def test_menu_rules_orders_isolated(mstore):
    a, b = two_shops(mstore)
    a.set_rule("negotiation.max_rounds", 1); a.set_available("biryani_chicken", False)
    assert b.rule("negotiation.max_rounds") is None and b.menu_item("biryani_chicken")["available_today"]
    c = a.get_or_create_conversation("1", "x"); oid = a.create_order(c["id"], c["customer_id"], [], 0)
    assert b.order(oid) is None and b.orders() == [] and b.audit_rows() == []
```

- [ ] **Step 2: Run**

Run: `cd vercel-app && python -m pytest tests/test_scoping.py -v`
Expected: PASS (if any fails, fix the offending query in `mongo_store.py` to include `shop_id`).

- [ ] **Step 3: Commit**

```bash
git add vercel-app/tests/test_scoping.py
git commit -m "test(store): shops never see each other's data"
```

---

### Task 5: Sessions and Google sign-in

**Files:**
- Create: `vercel-app/config.py`, `vercel-app/auth.py`
- Test: `vercel-app/tests/test_auth.py`

**Interfaces:**
- `config.py`: `env(name: str, default: str | None = None) -> str | None`; `BASE_URL: str` (default `http://localhost:8000`); `COOKIE_SECURE: bool`; `SESSION_DAYS = 30`; `is_demo_mode() -> bool` (true when `GOOGLE_CLIENT_ID` unset, enables only the demo button).
- `auth.py`: `create_session(mstore, user_id: str, now: datetime) -> str` (token, 32 url-safe random bytes); `resolve_session(mstore, token: str | None, now: datetime) -> dict | None` (user doc with `_id` str, or None when missing/expired); `delete_session(mstore, token)`; `upsert_google_user(mstore, info: dict) -> dict` where `info` has `sub, email, name, picture`; `google_auth_url(state: str, nonce: str) -> str`; `exchange_code(code: str) -> dict` (httpx POST to `https://oauth2.googleapis.com/token`, then GET `https://openidconnect.googleapis.com/v1/userinfo`, returns `info`); `csrf_token(session_token) -> str` and `check_csrf(session_token, token) -> bool` via `itsdangerous.URLSafeTimedSerializer(SESSION_SECRET)`; FastAPI deps `current_user(request) -> dict` (raises `HTTPException(303, headers={"Location": "/login"})` when none) and `current_shop(request, user) -> dict` (303 to `/setup` when user has no shop, 303 to `/login` when the shop is gone); `bind(request) -> ShopStore` that also calls `reset_sold_if_new_day` and sets `customer_agent.now_fn` to the shop-local clock (`zoneinfo.ZoneInfo(shop["timezone"])`, naive local datetime).

- [ ] **Step 1: Write the failing tests**

```python
from datetime import datetime, timedelta
import auth

def test_session_roundtrip_and_expiry(mstore):
    uid = str(mstore.db.users.insert_one({"google_sub": "x", "email": "a@b.c"}).inserted_id)
    now = datetime(2026, 12, 5, 12, 0)
    tok = auth.create_session(mstore, uid, now)
    assert auth.resolve_session(mstore, tok, now)["_id"] == uid
    assert auth.resolve_session(mstore, tok, now + timedelta(days=31)) is None
    assert auth.resolve_session(mstore, "nope", now) is None
    auth.delete_session(mstore, tok); assert auth.resolve_session(mstore, tok, now) is None

def test_google_login_updates_profile_keeps_shop(mstore):
    u = auth.upsert_google_user(mstore, {"sub": "g1", "email": "c@d.e", "name": "Old", "picture": "p1"})
    mstore.db.users.update_one({"_id": __import__("bson").ObjectId(u["_id"])}, {"$set": {"shop_id": "shop1"}})
    u2 = auth.upsert_google_user(mstore, {"sub": "g1", "email": "c@d.e", "name": "New", "picture": "p2"})
    assert u2["_id"] == u["_id"] and u2["name"] == "New" and u2["shop_id"] == "shop1"

def test_csrf(monkeypatch):
    monkeypatch.setattr(auth, "SESSION_SECRET", "s")
    t = auth.csrf_token("sess"); assert auth.check_csrf("sess", t) and not auth.check_csrf("other", t)

def test_expired_session_redirects(client_no_shop):  # client fixture from Task 7; mark xfail until then
    r = client_no_shop.get("/app", cookies={"kc_session": "stale"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
```

Mark the last test `@pytest.mark.skip(reason="client fixture arrives in Task 7")` for now; Task 7 removes the skip.

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_auth.py -v`
Expected: FAIL `ModuleNotFoundError: auth`

- [ ] **Step 3: Implement `config.py` and `auth.py`** as specified in Interfaces. `sessions` documents: `{_id: token, user_id, created_at, expires_at}`; `ensure_indexes` (Task 2) adds a TTL index on `expires_at` with `expireAfterSeconds=0` and unique indexes `users.google_sub`, `shops.slug`.

- [ ] **Step 4: Run tests**

Run: `cd vercel-app && python -m pytest tests/test_auth.py -v`
Expected: 3 passed, 1 skipped

- [ ] **Step 5: Commit**

```bash
git add vercel-app/config.py vercel-app/auth.py vercel-app/tests/test_auth.py
git commit -m "feat(auth): server-side sessions, Google OAuth helpers, CSRF"
```

---

### Task 6: Shops: defaults, slug, creation, demo snapshot

**Files:**
- Create: `vercel-app/shops.py`, `vercel-app/demo/snapshot.json`, `scripts/make_demo_snapshot.py`
- Test: `vercel-app/tests/test_shops.py`

**Interfaces:**
- `shops.default_rules(shop_name: str, language: str = "roman_urdu") -> dict`: signature `- {shop_name}`; greeting `Assalam o alaikum! {shop_name} mein khush aamdeed. Aaj kya khana pasand karenge?` (English: `Welcome to {shop_name}! What would you like to order today?`); `delivery.areas = {}`, `delivery.pickup_allowed = True`, `kitchen.hours = "11:00-22:00"`, `kitchen.buffer_minutes = 15`, `kitchen.max_parallel_orders = 4`, `negotiation.style = "bundle_first"`, `negotiation.max_discount_pct = 10`, `negotiation.max_rounds = 3`, `negotiation.allow_free_addon_as_sweetener = True`, `chat.tone = "warm"`, `chat.language = language`, `chat.templates` = three lines using the shop name, `chat.outside_hours_message` per language, `safety.block_patterns` as today.
- `shops.slugify(name: str) -> str` (lowercase, ascii, `-` separated, max 40 chars, at least `shop`).
- `shops.unique_slug(mstore, base: str) -> str` (adds `-2`, `-3`, ... on collision).
- `shops.create_shop(mstore, owner_user_id: str, name: str, city: str = "", whatsapp_number: str = "", timezone: str = "Asia/Karachi", language: str = "roman_urdu") -> dict` (inserts shop with `rules`, `setup_done=False`, `webhook_secret` = 24 url-safe chars, `created_at`; sets `users.shop_id`).
- `shops.regenerate_webhook_secret(mstore, shop_id) -> str`.
- `shops.create_demo_shop(mstore, now: datetime) -> tuple[dict, dict]` returns `(user, shop)`: user `{google_sub: "demo:<slug>", name: "Demo chef", email: ""}`, shop from `demo/snapshot.json` with slug `amnas-kitchen-<4>`, `demo=True`, `expires_at = now + 24h`, plus inserted menu, customers, conversations, messages, orders, audit from the snapshot (all `shop_id` rewritten, conversation and customer ids remapped).
- `snapshot.json` shape: `{"shop": {...rules...}, "menu": [...], "customers": [...], "conversations": [{"key": "c1", ...}], "messages": [{"conv": "c1", ...}], "orders": [{"conv": "c1", ...}], "audit": [...]}`.

- [ ] **Step 1: Write the failing tests**

```python
import shops
from datetime import datetime

def test_default_rules_use_shop_name():
    r = shops.default_rules("Zara Foods")
    assert r["chat.signature"] == "- Zara Foods" and "Zara Foods" in r["chat.greeting"] and r["delivery.areas"] == {}
    assert shops.default_rules("Z", "english")["chat.greeting"].startswith("Welcome to Z")

def test_slugify():
    assert shops.slugify("Amna's Kitchen") == "amnas-kitchen" and shops.slugify("  ") == "shop"

def test_slug_collision_suffix(mstore):
    u = str(mstore.db.users.insert_one({"google_sub": "a"}).inserted_id)
    s1 = shops.create_shop(mstore, u, "Amna's Kitchen"); s2 = shops.create_shop(mstore, u, "Amna's Kitchen")
    assert s1["slug"] == "amnas-kitchen" and s2["slug"] == "amnas-kitchen-2"
    assert len(s1["webhook_secret"]) >= 24 and mstore.db.users.find_one({"google_sub": "a"})["shop_id"] == s2["_id"]

def test_demo_shop_from_snapshot(mstore):
    user, shop = shops.create_demo_shop(mstore, datetime(2026, 12, 5, 12))
    st = mstore.for_shop(shop["_id"])
    assert shop["demo"] and shop["slug"].startswith("amnas-kitchen-") and shop["expires_at"].day == 6
    assert len(st.menu_items()) >= 6 and len(st.orders("awaiting_chef")) == 1 and len(st.orders("confirmed")) == 1
    conv = st.conversations("awaiting_chef")[0]; assert len(st.messages(conv["id"])) >= 4
    _, shop2 = shops.create_demo_shop(mstore, datetime(2026, 12, 5, 12)); assert shop2["slug"] != shop["slug"]
```

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_shops.py -v`
Expected: FAIL `ModuleNotFoundError: shops`

- [ ] **Step 3: Build the snapshot**

`scripts/make_demo_snapshot.py`: creates a temporary SQLite `Store`, `load_menu("demo/menu.json")`, runs the three Sana demo lines plus "haleem hai aaj? 3 portion 1000 mein" for Bilal through `customer_agent.handle_inbound` with `agents.llm_json` monkeypatched to raise (heuristic path, deterministic), confirms Sana's order with eta 40, then writes `vercel-app/demo/snapshot.json` in the shape above (timestamps relative: store `"ts_offset_min"` instead of absolute `ts`; `create_demo_shop` turns offsets into `now - offset`). Run it once and commit the output.

- [ ] **Step 4: Implement `shops.py`**

- [ ] **Step 5: Run tests**

Run: `cd vercel-app && python -m pytest tests -q`
Expected: all pass

- [ ] **Step 6: Commit**

```bash
git add vercel-app/shops.py vercel-app/demo/snapshot.json scripts/make_demo_snapshot.py vercel-app/tests/test_shops.py
git commit -m "feat(shops): neutral defaults, slugs, shop creation, throwaway demo shops from a snapshot"
```

---

### Task 7: App skeleton, design system, login, landing

**Files:**
- Rewrite: `vercel-app/index.py`
- Create: `vercel-app/routes_pages.py`, `vercel-app/routes_public.py` (auth routes only for now), `vercel-app/templates/base.html`, `templates/landing.html` (moved from `landing.html`), `templates/login.html`, `templates/partials/nav.html`, `templates/partials/topbar.html`, `templates/partials/kpis.html`, `static/kc.css`
- Test: `vercel-app/tests/test_pages.py`, un-skip `test_expired_session_redirects`

**Interfaces:**
- `index.py`: `create_app(mstore: MongoStore | None = None) -> FastAPI`; module-level `app = create_app()` (lazy Mongo client from `MONGODB_URI`, cached on `app.state.mstore`). Mounts `/static`. Templates via `Jinja2Templates(directory=HERE/"templates")`; template globals `shop`, `user`, `nav` (active key), `pills`, `kpis`, `csrf`.
- Routes this task: `GET /` landing (buttons: "Sign in with Google" -> `/login`, "Try the demo" -> POST `/auth/demo`), `GET /login`, `GET /auth/google`, `GET /auth/google/callback`, `POST /auth/demo`, `POST /logout`, `GET /app` (placeholder page using base layout with nav; redirects to `/setup` when `setup_done` is false), `GET /health`.
- Test fixture `client(mstore)` in conftest: `TestClient(create_app(mstore))`; helper `login_as(client, mstore, with_shop=True) -> str` that creates a user (and a shop via `shops.create_shop` with `setup_done=True` when `with_shop`) and a session, sets the cookie, returns the token. Fixture `client_no_shop`.
- `kc.css`: the tokens from Global Constraints; classes `.kc-top .kc-pill .kc-kpi .kc-card .kc-btn .kc-btn.primary .kc-btn.danger .kc-chip .kc-nav .kc-input .kc-table .kc-empty .kc-toast`, the chat classes copied from `ui.html` (`.dk-chatwrap .dk-panel .dk-bubble ...`), responsive rule at 900 px collapsing `.kc-nav` to a bottom bar.

- [ ] **Step 1: Write the failing tests**

```python
def test_landing_and_login_render(client):
    assert "Sign in with Google" in client.get("/").text and client.get("/login").status_code == 200

def test_app_requires_session(client):
    r = client.get("/app", follow_redirects=False); assert r.status_code == 303 and r.headers["location"] == "/login"

def test_app_without_shop_goes_to_setup(client, mstore):
    login_as(client, mstore, with_shop=False)
    r = client.get("/app", follow_redirects=False); assert r.headers["location"] == "/setup"

def test_demo_login_creates_throwaway_shop(client, mstore):
    r = client.post("/auth/demo", follow_redirects=False)
    assert r.headers["location"] == "/app" and "kc_session" in r.cookies
    assert mstore.db.shops.count_documents({"demo": True}) == 1
    assert "Amna's Kitchen" in client.get("/app").text

def test_logout_clears_session(client, mstore):
    login_as(client, mstore); client.post("/logout", follow_redirects=False)
    assert client.get("/app", follow_redirects=False).status_code == 303
```

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_pages.py -v`
Expected: FAIL (`create_app` missing)

- [ ] **Step 3: Implement** the skeleton, templates and CSS. The OAuth callback verifies `state` against a short-lived `kc_oauth` cookie, then `upsert_google_user`, `create_session`, redirect `/setup` or `/app`. `/auth/demo` calls `shops.create_demo_shop`, creates a session and redirects to `/app`. Logout requires a CSRF token in the form.

- [ ] **Step 4: Run tests**

Run: `cd vercel-app && python -m pytest tests -q`
Expected: all pass (including the un-skipped expired-session test)

- [ ] **Step 5: Visual check**

Run: `cd vercel-app && uvicorn index:app --port 8000` with a local `.env` holding `MONGODB_URI` (Atlas or local `mongodb://localhost:27017`), open `/`, `/login`, press "Try the demo". Expected: landing in the existing design, login card, then the `/app` placeholder with left nav and top bar in the same style.

- [ ] **Step 6: Commit**

```bash
git add vercel-app
git commit -m "feat(app): FastAPI skeleton with Jinja layout, design system, login, demo sign-in"
```

---

### Task 8: Setup wizard

**Files:**
- Create: `vercel-app/templates/setup.html`, `vercel-app/wizard.py`
- Modify: `vercel-app/routes_pages.py`
- Test: `vercel-app/tests/test_wizard.py`

**Interfaces:**
- `wizard.validate_shop(form: dict) -> list[str]` (name required 2..60 chars; timezone must be a valid IANA name; whatsapp number optional, digits/+/- only).
- `wizard.validate_items(rows: list[dict]) -> list[str]` and `wizard.validate_rules(form: dict) -> list[str]`: same rules as root `ui/menu_editor.py` (`floor <= price`, `price > 0`, `prep > 0`, `capacity >= 0`, duplicate names, hours `HH:MM-HH:MM` with open < close, areas fees `>= 0`).
- Routes: `GET /setup` (redirects to current step from `shops.setup_step`), `GET/POST /setup/{step}` for `shop | menu | delivery | style | done`; each POST validates, saves, advances `setup_step`; `POST /setup/skip/{step}` advances without saving; `POST /setup/sample-menu` loads `demo/menu.json` items; `/setup/done` sets `setup_done=True`, shows public link `BASE_URL/c/{slug}`.
- Step 1 creates the shop via `shops.create_shop` when the user has none.

- [ ] **Step 1: Write the failing tests**

```python
def test_wizard_shop_step_creates_shop(client, mstore):
    login_as(client, mstore, with_shop=False)
    r = client.post("/setup/shop", data={"name": "Zara Foods", "city": "Lahore", "timezone": "Asia/Karachi", "language": "english", "csrf": csrf_for(client)}, follow_redirects=False)
    assert r.headers["location"] == "/setup/menu"
    shop = mstore.db.shops.find_one({"slug": "zara-foods"}); assert shop["rules"]["chat.signature"] == "- Zara Foods" and shop["rules"]["chat.language"] == "english"

def test_wizard_rejects_bad_menu_row(client, mstore):
    login_as(client, mstore)
    r = client.post("/setup/menu", data={"name[]": ["Kheer"], "price[]": ["200"], "floor[]": ["250"], "prep[]": ["20"], "cap[]": ["10"], "csrf": csrf_for(client)})
    assert r.status_code == 200 and "above price" in r.text

def test_wizard_sample_menu_and_skip_to_done(client, mstore):
    login_as(client, mstore)
    client.post("/setup/sample-menu", data={"csrf": csrf_for(client)})
    for s in ("delivery", "style"): client.post(f"/setup/skip/{s}", data={"csrf": csrf_for(client)})
    r = client.post("/setup/done", data={"csrf": csrf_for(client)}, follow_redirects=False)
    shop = mstore.db.shops.find_one({}); assert shop["setup_done"] is True and r.headers["location"] == "/app"
    assert len(mstore.for_shop(str(shop["_id"])).menu_items()) >= 6

def test_wizard_delivery_saves_areas(client, mstore):
    login_as(client, mstore)
    client.post("/setup/delivery", data={"area[]": ["Gulshan", "DHA"], "fee[]": ["150", "250"], "pickup": "on", "hours": "10:00-21:00", "csrf": csrf_for(client)})
    shop = mstore.db.shops.find_one({}); assert shop["rules"]["delivery.areas"] == {"Gulshan": 150, "DHA": 250} and shop["rules"]["kitchen.hours"] == "10:00-21:00"
```

`csrf_for(client)` (conftest helper) returns `auth.csrf_token(client.cookies["kc_session"])`.

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_wizard.py -v`
Expected: FAIL 404s

- [ ] **Step 3: Implement** `wizard.py`, the routes and `setup.html` (progress bar with five dots, one card per step, "Skip" and "Continue" buttons, menu step with an add-row table in JS, live slug preview from the name field).

- [ ] **Step 4: Run tests**

Run: `cd vercel-app && python -m pytest tests -q`
Expected: all pass

- [ ] **Step 5: Commit**

```bash
git add vercel-app
git commit -m "feat(setup): five-step wizard with validation, sample menu and skip"
```

---

### Task 9: Orders board, drawer and live chat pages

**Files:**
- Create: `vercel-app/routes_api.py`, `templates/app/orders.html`, `templates/app/chat.html`, `static/app.js`, `vercel-app/strings_ui.py`
- Modify: `vercel-app/routes_pages.py`
- Test: `vercel-app/tests/test_api.py`

**Interfaces:**
- JSON routes (all session-bound, 303 when no session, JSON 401 for `fetch` requests detected via `Accept: application/json`): `GET /api/state` (same shape as today's `vercel-app/index.py` state plus `shop`, `user`), `GET /api/messages/{conv_id}`, `POST /api/chat {phone,name,text}`, `POST /api/decide {order_id,decision,eta_minutes,note}`, `POST /api/send {conversation_id,text}`, `POST /api/delivered/{order_id}`, `POST /api/pause {conversation_id,paused}`. POST bodies carry `csrf` or header `X-CSRF`.
- `/api/chat` channel is `"sim"`; `/api/decide` maps `ValueError` to 400.
- Pages: `GET /app` (orders), `GET /app/chat`. The markup and JS come from the current `vercel-app/ui.html` split into the two templates and `static/app.js`, restyled with `kc-` classes; nav replaces tabs.

- [ ] **Step 1: Write the failing tests**

```python
def test_state_and_chat_flow(client, mstore, no_llm, frozen_now):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    for line in ["biryani kitne ki hai? 2 plate chahiye, 900 mein do do", "theek hai, Gulshan block 6, 8 baje", "Ahmed"]:
        r = client.post("/api/chat", json={"phone": "0300-1112222", "name": "Sana", "text": line}, headers=h); assert r.status_code == 200
    s = client.get("/api/state").json()
    assert len(s["orders"]) == 1 and s["orders"][0]["status"] == "awaiting_chef" and s["counts"]["conversations"] == 1
    oid = s["orders"][0]["id"]
    r = client.post("/api/decide", json={"order_id": oid, "decision": "confirm", "eta_minutes": 40}, headers=h).json()
    assert r["state"] == "confirmed" and "40" in r["customer_message"]

def test_api_rejects_missing_csrf(client, mstore):
    login_as(client, mstore)
    assert client.post("/api/chat", json={"phone": "1", "text": "hi"}).status_code == 403

def test_other_shop_order_is_404(client, mstore):
    login_as(client, mstore)
    other = shops.create_shop(mstore, str(mstore.db.users.insert_one({"google_sub": "o"}).inserted_id), "Other")
    st = mstore.for_shop(other["_id"]); c = st.get_or_create_conversation("1", "x"); oid = st.create_order(c["id"], c["customer_id"], [], 0)
    assert client.post("/api/decide", json={"order_id": oid, "decision": "confirm"}, headers={"X-CSRF": csrf_for(client)}).status_code in (400, 404)
```

The `login_as` shop for this test uses the `delivery.areas` `{"Gulshan": 150}` rule and the fixture menu (`tests/fixtures/menu_small.json` copied to `vercel-app/tests/fixtures/`).

- [ ] **Step 2: Run to verify failure**

Run: `cd vercel-app && python -m pytest tests/test_api.py -v`
Expected: FAIL 404

- [ ] **Step 3: Implement** `routes_api.py`, the two templates and `app.js` (board, drawer, timeline, quick replies, chef reply, live chat picker, polling every 5 s, toasts). Pretty labels come from `strings_ui.py` (`STATE_LABELS`, `AGENT_LABELS`, `ACTIONS`, `pretty_state`) copied from `ui/styles.py` and `app.py`.

- [ ] **Step 4: Run tests and look**

Run: `cd vercel-app && python -m pytest tests -q` then the local server: `/app` shows the four-column board and drawer; `/app/chat` the simulator; both in the landing style with the left nav.

- [ ] **Step 5: Commit**

```bash
git add vercel-app
git commit -m "feat(app): orders board, drawer and live chat pages on the session-bound API"
```

---

### Task 10: Menu & rules page

**Files:**
- Create: `templates/app/menu.html`
- Modify: `routes_api.py` (add `POST /api/menu/item`, `POST /api/menu/details`, `POST /api/menu/available`, `POST /api/menu/delete`, `POST /api/rules`, `POST /api/profile`), `routes_pages.py` (`GET /app/menu`), `wizard.py` (reuse validators)
- Test: `vercel-app/tests/test_menu_api.py`

**Interfaces:**
- `POST /api/menu/item {item_id?, name, price, floor_price, prep_minutes, daily_capacity, available_today, description}` creates when `item_id` missing (slug from name); `POST /api/menu/details {item_id, ingredients[], allergens[], add_ons[{name,price}], portions[]}`; `POST /api/menu/delete {item_id}`; `POST /api/rules {rules: {...}}` accepting only the keys in spec 8b (`ALLOWED_RULES`) after `wizard.validate_rules`; `POST /api/profile {shop.name, chat.signature, chat.greeting, chat.tone, chat.language, chat.templates[]}` also updates `shops.name`.

- [ ] **Step 1: Write the failing tests**

```python
def test_add_edit_delete_item(client, mstore):
    login_as(client, mstore); h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/menu/item", json={"name": "Kheer", "price": 250, "floor_price": 225, "prep_minutes": 20, "daily_capacity": 10, "available_today": True, "description": ""}, headers=h).status_code == 200
    assert client.post("/api/menu/item", json={"item_id": "kheer", "name": "Kheer", "price": 200, "floor_price": 250, "prep_minutes": 20, "daily_capacity": 10, "available_today": True, "description": ""}, headers=h).status_code == 400
    client.post("/api/menu/details", json={"item_id": "kheer", "ingredients": ["milk", "rice"], "allergens": ["dairy"], "add_ons": [{"name": "Nuts", "price": 30}], "portions": []}, headers=h)
    assert client.get("/api/state").json()["menu"][-1]["add_ons"] == [{"name": "Nuts", "price": 30}]
    client.post("/api/menu/delete", json={"item_id": "kheer"}, headers=h)
    assert all(m["id"] != "kheer" for m in client.get("/api/state").json()["menu"])

def test_rules_and_profile(client, mstore):
    login_as(client, mstore); h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/rules", json={"rules": {"kitchen.hours": "22:00-11:00"}}, headers=h).status_code == 400
    client.post("/api/rules", json={"rules": {"negotiation.max_rounds": 2, "safety.block_patterns": ["x"]}}, headers=h)
    r = client.get("/api/state").json()["rules"]; assert r["negotiation.max_rounds"] == 2 and r["safety.block_patterns"] != ["x"]
    client.post("/api/profile", json={"shop.name": "New Name", "chat.signature": "- N", "chat.greeting": "Hi", "chat.tone": "warm", "chat.language": "english", "chat.templates": ["a"]}, headers=h)
    assert mstore.db.shops.find_one({})["name"] == "New Name"
```

- [ ] **Step 2: Run to verify failure**, **Step 3: Implement** page (editor table with add row and delete, item details panel, Shop profile & greeting, Edit rules form with areas rows, menu cards with sold-out buttons, plain-language summary), **Step 4: Run** `cd vercel-app && python -m pytest tests -q` (all pass), **Step 5: Commit** `feat(app): menu & rules page with full editing`.

---

### Task 11: Customers and Activity pages

**Files:**
- Create: `templates/app/customers.html`, `templates/app/activity.html`
- Modify: `routes_pages.py` (`GET /app/customers`, `GET /app/activity`), `routes_api.py` (`GET /api/customers`)
- Test: `vercel-app/tests/test_pages.py` (append)

- [ ] **Step 1: Write the failing tests**

```python
def test_customers_page_lists_spend(client, mstore):
    login_as(client, mstore); st = current_shop_store(client, mstore)
    c = st.get_or_create_conversation("0300-7", "Hira"); oid = st.create_order(c["id"], c["customer_id"], [], 700); st.update_order(oid, status="confirmed")
    body = client.get("/app/customers").text; assert "Hira" in body and "700" in body
    assert client.get("/api/customers").json()[0]["total_spent"] == 700

def test_activity_page_humanises_log(client, mstore):
    login_as(client, mstore); st = current_shop_store(client, mstore)
    st.audit("customer_agent", "handoff", "order", "1", "total 1150 (floor 1150); hand off to chef")
    body = client.get("/app/activity").text; assert "sent order to you" in body and "hand off to chef" not in body
```

- [ ] **Step 2: Run to verify failure**, **Step 3: Implement** (customers table: name, phone, orders, last order, total spent, "Open chat" link to `/app/chat?phone=`; activity: flow nodes, day report tiles, top items, humanised log via `strings_ui`), **Step 4: Run all tests**, **Step 5: Commit** `feat(app): customers and activity pages`.

---

### Task 12: Settings, danger zone, demo restrictions

**Files:**
- Create: `templates/app/settings.html`
- Modify: `routes_pages.py` (`GET /settings`), `routes_api.py` (`POST /api/settings/shop`, `POST /api/settings/slug`, `POST /api/settings/clear-chats`, `POST /api/settings/delete-shop`), `auth.py` (`require_not_demo(shop)` raising 403)
- Test: `vercel-app/tests/test_settings.py`

**Interfaces:**
- `POST /api/settings/shop {name, city, whatsapp_number, timezone}`; `POST /api/settings/slug {slug}` (validated with `shops.slugify(slug) == slug`, unique); `POST /api/settings/clear-chats` calls `ShopStore.clear_chats()`; `POST /api/settings/delete-shop` deletes the shop and all its documents, unsets `users.shop_id`, redirects to `/setup`.
- Demo shops: the three profile/slug/delete routes return 403; the template hides those controls when `shop.demo`.

- [ ] **Step 1: Write the failing tests**

```python
def test_settings_update_and_slug(client, mstore):
    login_as(client, mstore); h = {"X-CSRF": csrf_for(client)}
    client.post("/api/settings/shop", json={"name": "Hira Foods", "city": "Lahore", "whatsapp_number": "0300-1", "timezone": "Asia/Dubai"}, headers=h)
    assert mstore.db.shops.find_one({})["timezone"] == "Asia/Dubai"
    assert client.post("/api/settings/slug", json={"slug": "Bad Slug"}, headers=h).status_code == 400
    assert client.post("/api/settings/slug", json={"slug": "hira-foods"}, headers=h).status_code == 200

def test_clear_chats_keeps_menu(client, mstore):
    login_as(client, mstore); h = {"X-CSRF": csrf_for(client)}
    client.post("/api/chat", json={"phone": "1", "text": "salam"}, headers=h)
    client.post("/api/settings/clear-chats", json={}, headers=h)
    s = client.get("/api/state").json(); assert s["conversations"] == [] and len(s["menu"]) > 0

def test_demo_cannot_delete_or_rename(client, mstore):
    client.post("/auth/demo"); h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/settings/delete-shop", json={}, headers=h).status_code == 403
    assert client.post("/api/settings/slug", json={"slug": "x"}, headers=h).status_code == 403
    assert "Delete shop" not in client.get("/settings").text

def test_deleted_shop_session_redirects(client, mstore):
    login_as(client, mstore); h = {"X-CSRF": csrf_for(client)}
    client.post("/api/settings/delete-shop", json={}, headers=h)
    r = client.get("/app", follow_redirects=False); assert r.headers["location"] == "/setup"
```

- [ ] **Step 2: Run to verify failure**, **Step 3: Implement**, **Step 4: Run all tests**, **Step 5: Commit** `feat(app): settings page, danger zone, demo restrictions`.

---

### Task 13: Public chat link

**Files:**
- Create: `templates/public_chat.html`, `static/chat.js`
- Modify: `routes_public.py` (`GET /c/{slug}`, `POST /api/public/{slug}/chat`, `GET /api/public/{slug}/messages?phone=`), `mongo_store.py` (`rate_limit_hit(key: str, limit: int, window_s: int, now) -> bool` on `MongoStore`, collection `ratelimits` with TTL)
- Test: `vercel-app/tests/test_public.py`

**Interfaces:**
- `POST /api/public/{slug}/chat {phone, name, text}` -> same shape as `/api/chat`; channel `"web"`; unknown slug 404; when `rate_limit_hit(f"pub:{slug}:{phone}", 20, 600, now)` returns 429 with JSON `{"reply": "Thora rukiye, bohat messages aa gaye. 10 min baad try karein."}` (English shops: `"Please slow down, too many messages. Try again in 10 minutes."`).
- The page stores name and phone in `localStorage`, shows the shop name, greeting from `chat.greeting` as the first bubble, and polls messages every 4 s.

- [ ] **Step 1: Write the failing tests**

```python
def test_public_chat_creates_web_conversation(client, mstore, no_llm):
    login_as(client, mstore); slug = mstore.db.shops.find_one({})["slug"]; client.cookies.clear()
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-5", "name": "Guest", "text": "salam"})
    assert r.status_code == 200 and r.json()["reply"]
    assert mstore.db.conversations.find_one({"phone": "0300-5"})["channel"] == "web"
    assert client.get(f"/c/{slug}").status_code == 200 and client.get("/c/nope").status_code == 404

def test_public_chat_rate_limit(client, mstore, no_llm):
    login_as(client, mstore); slug = mstore.db.shops.find_one({})["slug"]; client.cookies.clear()
    for _ in range(20): assert client.post(f"/api/public/{slug}/chat", json={"phone": "0300-6", "text": "hi"}).status_code == 200
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-6", "text": "hi"}); assert r.status_code == 429 and "10 min" in r.json()["reply"]
```

- [ ] **Step 2: Run to verify failure**, **Step 3: Implement**, **Step 4: Run all tests**, **Step 5: Commit** `feat(public): per-shop web chat link with rate limit`.

---

### Task 14: Connect WhatsApp page and webhook

**Files:**
- Create: `templates/app/whatsapp.html`
- Modify: `routes_pages.py` (`GET /app/whatsapp`), `routes_public.py` (`POST /hook/{slug}/{secret}`), `routes_api.py` (`POST /api/settings/webhook-secret`)
- Test: `vercel-app/tests/test_hook.py`

**Interfaces:**
- `POST /hook/{slug}/{secret}` accepts JSON either `{phone, name?, text}` or `{"query": {"sender": str, "message": str}}` (AutoResponder for WA shape); wrong secret or slug -> 404; returns `{"reply": str, "replies": [{"message": str}]}`; channel `"whatsapp"`; no rate limit beyond `rate_limit_hit(f"hook:{slug}", 120, 60, now)` -> 429.
- Page: status card "Not connected", three route cards (Official Meta coexistence, Phone auto-responder, QR link) with two-line copy and a "Coming soon" badge; the auto-responder card shows the full webhook URL `BASE_URL/hook/{slug}/{secret}`, a copy button and "Regenerate secret".

- [ ] **Step 1: Write the failing tests**

```python
def test_hook_both_shapes_and_secret(client, mstore, no_llm):
    login_as(client, mstore); shop = mstore.db.shops.find_one({}); client.cookies.clear()
    url = f"/hook/{shop['slug']}/{shop['webhook_secret']}"
    r = client.post(url, json={"query": {"sender": "0300-8", "message": "salam"}}); assert r.status_code == 200 and r.json()["replies"][0]["message"]
    assert client.post(url, json={"phone": "0300-8", "text": "menu?"}).status_code == 200
    assert client.post(f"/hook/{shop['slug']}/wrong", json={"phone": "1", "text": "x"}).status_code == 404
    assert mstore.db.conversations.find_one({"phone": "0300-8"})["channel"] == "whatsapp"

def test_regenerate_secret_invalidates_old(client, mstore, no_llm):
    login_as(client, mstore); shop = mstore.db.shops.find_one({}); old = shop["webhook_secret"]
    client.post("/api/settings/webhook-secret", json={}, headers={"X-CSRF": csrf_for(client)})
    assert "Coming soon" in client.get("/app/whatsapp").text
    client.cookies.clear(); assert client.post(f"/hook/{shop['slug']}/{old}", json={"phone": "1", "text": "x"}).status_code == 404
```

- [ ] **Step 2: Run to verify failure**, **Step 3: Implement** (the `_send_whatsapp` call inside the agent stays a no-op because `outbound.py` is absent in `vercel-app`), **Step 4: Run all tests**, **Step 5: Commit** `feat(app): Connect WhatsApp page and per-shop webhook`.

---

### Task 15: Deployment, docs, end-to-end

**Files:**
- Create: `scripts/e2e_demo.py`, `vercel-app/vercel.json`
- Modify: `vercel-app/README.md`, `docs/DEPLOY.md`, `.env.example`, root `README.md`

- [ ] **Step 1: `vercel.json`** in `vercel-app/`: `{"rewrites": [{"source": "/(.*)", "destination": "/index.py"}], "functions": {"index.py": {"maxDuration": 60}}}`.

- [ ] **Step 2: `scripts/e2e_demo.py`**: takes `BASE` (default `http://localhost:8000`); POST `/auth/demo` keeping cookies; GET `/api/state` and assert 1 awaiting order; POST the three Sana lines for a new phone via `/api/chat` with CSRF (fetch a token from `GET /api/csrf`, add that route returning `{"csrf": ...}` in `routes_api.py`); POST `/api/decide` confirm; print `OK` with the order total. Exit code 1 on any failure.

- [ ] **Step 3: Docs**: `docs/DEPLOY.md` gets a section "Production (Vercel + MongoDB Atlas + Google)": create the Atlas M0 cluster and user, allow `0.0.0.0/0` network access, copy the URI; create the Google OAuth client (web application, authorised redirect `BASE_URL/auth/google/callback`); set the eight env vars in Vercel; Root Directory `vercel-app`; redeploy; run `python scripts/e2e_demo.py https://<app>.vercel.app`. `.env.example` lists the eight variables with placeholders. `vercel-app/README.md` describes the folder layout and `scripts/sync_vercel_app.py`.

- [ ] **Step 4: Run everything**

Run: `python -m pytest -q` (root) and `cd vercel-app && python -m pytest -q`; then the local server and `python scripts/e2e_demo.py`.
Expected: all green and `OK`.

- [ ] **Step 5: Commit and push**

```bash
git add vercel-app/vercel.json scripts/e2e_demo.py docs/DEPLOY.md .env.example README.md vercel-app/README.md vercel-app/routes_api.py
git commit -m "chore: production deploy config, docs and end-to-end check"
git pull --rebase --autostash origin main && git push origin HEAD:main
```

---

## Self-review notes

- Spec coverage: data model (T2, T3), store API (T2, T3, T4), auth (T5, T7), wizard (T8), app screens Orders/Live chat (T9), Menu & rules (T10), Customers/Activity (T11), Connect WhatsApp (T14), Settings (T12), public link (T13), legacy landing (T7), design system (T7), seeding/demo (T6, T7), tests (every task), env vars (T15), language (T1), empty areas (T1), timezone (T5 `bind`), demo restrictions (T12), webhook shape (T14), sync script (T1).
- Names used consistently: `MongoStore`, `ShopStore`, `for_shop`, `create_shop`, `create_demo_shop`, `csrf_for`, `login_as`, `current_shop_store` (conftest helper: `mstore.for_shop(user.shop_id)` for the logged-in client; add it in Task 7's conftest).
- Review Focus items 1 to 5 are pinned by tests in Tasks 4, 5, 6, 12, 13.
