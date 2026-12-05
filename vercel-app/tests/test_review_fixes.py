"""Fixes from the whole-branch review: visitor identity on the public chat, per-request agent clock,
abuse limits, honest /health, shop-local timestamps, today-only report, Urdu menu ids, CSRF lifetime."""
import contextvars
import time
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import itsdangerous.timed

import auth
import customer_agent
import shops
import wizard
from conftest import NOW, login_as


def _slug(mstore):
    return mstore.db.shops.find_one({})["slug"]


def _fake_request(mstore):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(mstore=mstore)), state=SimpleNamespace())


# ---------- 1. public chat: phone + visitor token ----------
def test_public_chat_needs_token_and_second_visitor_cannot_read(client, mstore, no_llm):
    login_as(client, mstore)
    slug = _slug(mstore)
    client.cookies.clear()
    t1, t2 = "a" * 24, "b" * 24
    assert client.post(f"/api/public/{slug}/chat", json={"phone": "0300-11", "text": "salam"}).status_code == 400
    assert client.post(f"/api/public/{slug}/chat", json={"phone": "0300-11", "text": "salam", "token": t1}).status_code == 200
    # another browser with the same phone but a different token: refused, sees nothing
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-11", "text": "hi", "token": t2})
    assert r.status_code == 403
    assert client.get(f"/api/public/{slug}/messages", params={"phone": "0300-11", "token": t2}).json()["messages"] == []
    assert client.get(f"/api/public/{slug}/messages", params={"phone": "0300-11"}).status_code == 400
    mine = client.get(f"/api/public/{slug}/messages", params={"phone": "0300-11", "token": t1}).json()["messages"]
    assert [m["direction"] for m in mine] == ["in", "out"]
    assert mstore.db.customers.count_documents({"phone": "0300-11"}) == 1


def test_public_chat_cannot_claim_whatsapp_customer(client, mstore, no_llm):
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    client.cookies.clear()
    hook = f"/hook/{shop['slug']}/{shop['webhook_secret']}"
    assert client.post(hook, json={"phone": "0300-12", "text": "2 biryani, Gulshan block 6 house 12"}).status_code == 200
    r = client.post(f"/api/public/{shop['slug']}/chat", json={"phone": "0300-12", "text": "hi", "token": "c" * 24})
    assert r.status_code == 403
    msgs = client.get(f"/api/public/{shop['slug']}/messages", params={"phone": "0300-12", "token": "c" * 24}).json()["messages"]
    assert msgs == []
    assert mstore.db.conversations.count_documents({}) == 1  # nothing new was opened


# ---------- 2. agent clock per request, not a process global ----------
def test_agent_clock_is_per_request_context(mstore):
    auth.FROZEN_NOW = None
    try:
        uid = str(mstore.db.users.insert_one({"name": "x"}).inserted_id)
        a = shops.create_shop(mstore, uid, "A", timezone="Asia/Karachi")
        uid2 = str(mstore.db.users.insert_one({"name": "y"}).inserted_id)
        b = shops.create_shop(mstore, uid2, "B", timezone="Pacific/Kiritimati")  # UTC+14, 9 h ahead of Karachi
        ctx_a, ctx_b = contextvars.copy_context(), contextvars.copy_context()
        ctx_a.run(auth.bind, _fake_request(mstore), a)
        ctx_b.run(auth.bind, _fake_request(mstore), b)
        got_a = ctx_a.run(customer_agent.now_fn)
        got_b = ctx_b.run(customer_agent.now_fn)
        exp_a = datetime.now(ZoneInfo("Asia/Karachi")).replace(tzinfo=None)
        exp_b = datetime.now(ZoneInfo("Pacific/Kiritimati")).replace(tzinfo=None)
        assert abs((got_a - exp_a).total_seconds()) < 5
        assert abs((got_b - exp_b).total_seconds()) < 5
    finally:
        auth.FROZEN_NOW = None


# ---------- 3. abuse limits ----------
def test_public_chat_per_ip_limit(client, mstore, no_llm):
    login_as(client, mstore)
    slug = _slug(mstore)
    client.cookies.clear()
    for i in range(60):
        r = client.post(f"/api/public/{slug}/chat", json={"phone": f"0300-9{i:04d}", "text": "hi", "token": "d" * 24})
        assert r.status_code == 200, i
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-99999", "text": "hi", "token": "d" * 24})
    assert r.status_code == 429


def test_demo_login_per_ip_limit(client):
    for _ in range(5):
        assert client.post("/auth/demo", follow_redirects=False).status_code == 303
    r = client.post("/auth/demo", follow_redirects=False)
    assert r.status_code == 303 and "/login?error=" in r.headers["location"]


# ---------- 4. honest /health ----------
def test_health_reports_memory_db_and_session_secret(client, monkeypatch):
    monkeypatch.delenv("SESSION_SECRET", raising=False)
    j = client.get("/health").json()
    assert j["db"] == "memory" and j["session_secret"] is False


# ---------- 5. timestamps in the shop's local time ----------
def test_timestamps_follow_shop_clock(client, mstore, frozen_now, no_llm):
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    shop["_id"] = str(shop["_id"])
    st = auth.bind(_fake_request(mstore), shop)
    conv = st.get_or_create_conversation("0300-13", "T")
    st.add_message(conv["id"], "in", "hi")
    assert st.messages(conv["id"])[0]["ts"].startswith(NOW.strftime("%Y-%m-%dT%H:%M"))
    st.audit("chef", "x", "y", 1, "z")
    assert st.audit_rows(1)[0]["ts"].startswith(NOW.strftime("%Y-%m-%dT%H:%M"))


# ---------- 6. "today" means the shop's local day ----------
def test_day_report_counts_only_today(client, mstore, frozen_now, no_llm):
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    shop["_id"] = str(shop["_id"])
    st = auth.bind(_fake_request(mstore), shop)
    conv = st.get_or_create_conversation("0300-14", "T")
    st.create_order(conv["id"], conv["customer_id"], [{"item_id": "x", "name": "x", "qty": 1, "price": 100}], 100)
    yesterday = (NOW - timedelta(days=1)).isoformat()
    mstore.db.chef_orders.insert_one({"shop_id": st.shop_id, "seq": 99, "conversation_id": conv["id"],
                                      "customer_id": conv["customer_id"], "items": [], "total": 999, "floor_total": 0,
                                      "status": "confirmed", "created_at": yesterday, "decided_at": yesterday})
    mstore.db.conversations.update_one({"_id": {"$exists": True}}, {"$set": {}})
    rep = st.day_report()
    assert rep["revenue"] == 0 and rep["orders"] == 1
    assert st.today_counts()["orders"] == 1


# ---------- 7. Urdu menu names still get ids ----------
def test_urdu_menu_names_get_distinct_ids(client, mstore):
    assert wizard.slug("بریانی") and wizard.slug("بریانی") != wizard.slug("قورمہ")
    assert wizard.slug("Chicken Biryani") == "chicken_biryani"
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    st = mstore.for_shop(str(shop["_id"]))
    iid = st.upsert_menu_item({"name": "بریانی", "price": 500})
    assert iid and st.menu_item(iid)["name"] == "بریانی"


# ---------- 8. CSRF tokens live as long as the session ----------
def test_csrf_token_survives_a_long_day(monkeypatch):
    tok = auth.csrf_token("session-abc")
    real = time.time()
    monkeypatch.setattr(itsdangerous.timed.time, "time", lambda: real + 20 * 3600)
    assert auth.check_csrf("session-abc", tok)
