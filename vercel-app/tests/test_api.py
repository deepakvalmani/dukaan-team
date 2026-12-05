import shops
from conftest import csrf_for, login_as


def test_state_and_chat_flow(client, mstore, no_llm, frozen_now):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    for line in ["biryani kitne ki hai? 2 plate chahiye, 900 mein do do", "theek hai, Gulshan block 6, 8 baje", "Ahmed"]:
        r = client.post("/api/chat", json={"phone": "0300-1112222", "name": "Sana", "text": line}, headers=h)
        assert r.status_code == 200
    s = client.get("/api/state").json()
    assert len(s["orders"]) == 1 and s["orders"][0]["status"] == "awaiting_chef" and s["counts"]["conversations"] == 1
    oid = s["orders"][0]["id"]
    r = client.post("/api/decide", json={"order_id": oid, "decision": "confirm", "eta_minutes": 40}, headers=h).json()
    assert r["state"] == "confirmed" and "40" in r["customer_message"]
    msgs = client.get(f"/api/messages/{s['conversations'][0]['id']}").json()
    assert msgs[0]["direction"] == "in" and len(msgs) >= 6


def test_api_rejects_missing_csrf(client, mstore):
    login_as(client, mstore)
    assert client.post("/api/chat", json={"phone": "1", "text": "hi"}).status_code == 403


def test_api_without_session_is_401_for_fetch(client):
    assert client.get("/api/state", headers={"Accept": "application/json"}).status_code == 401


def test_other_shop_order_is_404(client, mstore):
    login_as(client, mstore)
    other = shops.create_shop(mstore, str(mstore.db.users.insert_one({"google_sub": "o"}).inserted_id), "Other")
    st = mstore.for_shop(other["_id"])
    c = st.get_or_create_conversation("1", "x")
    oid = st.create_order(c["id"], c["customer_id"], [], 0)
    h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/decide", json={"order_id": oid, "decision": "confirm"}, headers=h).status_code in (400, 404)
    assert client.get(f"/api/messages/{c['id']}").status_code == 404


def test_pages_render(client, mstore):
    login_as(client, mstore)
    assert 'id="board"' in client.get("/app").text and 'id="chatbox"' in client.get("/app/chat").text
