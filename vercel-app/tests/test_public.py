"""Public chat link: a customer talks to a shop's assistant without signing in."""
from conftest import login_as


def test_public_chat_creates_web_conversation(client, mstore, no_llm):
    login_as(client, mstore)
    slug = mstore.db.shops.find_one({})["slug"]
    client.cookies.clear()
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-5", "name": "Guest", "text": "salam", "token": "t" * 24})
    assert r.status_code == 200 and r.json()["reply"]
    cust = mstore.db.customers.find_one({"phone": "0300-5"})
    assert cust["name"] == "Guest"
    assert mstore.db.conversations.find_one({"customer_id": str(cust["_id"])})["channel"] == "web"
    assert client.get(f"/c/{slug}").status_code == 200
    assert client.get("/c/nope").status_code == 404
    assert client.post("/api/public/nope/chat", json={"phone": "0300-5", "text": "hi", "token": "t" * 24}).status_code == 404


def test_public_chat_rate_limit(client, mstore, no_llm):
    login_as(client, mstore)
    slug = mstore.db.shops.find_one({})["slug"]
    client.cookies.clear()
    for _ in range(20):
        assert client.post(f"/api/public/{slug}/chat", json={"phone": "0300-6", "text": "hi", "token": "t" * 24}).status_code == 200
    r = client.post(f"/api/public/{slug}/chat", json={"phone": "0300-6", "text": "hi", "token": "t" * 24})
    assert r.status_code == 429 and "10 min" in r.json()["reply"]
    cust = mstore.db.customers.find_one({"phone": "0300-6"})
    conv = mstore.db.conversations.find_one({"customer_id": str(cust["_id"])})
    assert mstore.db.messages.count_documents({"conversation_id": str(conv["_id"]), "direction": "in"}) == 20  # 21st not stored


def test_public_messages_polls_by_phone(client, mstore, no_llm):
    login_as(client, mstore)
    slug = mstore.db.shops.find_one({})["slug"]
    client.cookies.clear()
    client.post(f"/api/public/{slug}/chat", json={"phone": "0300-7", "text": "salam", "token": "t" * 24})
    r = client.get(f"/api/public/{slug}/messages", params={"phone": "0300-7", "token": "t" * 24})
    assert r.status_code == 200
    msgs = r.json()["messages"]
    assert [m["direction"] for m in msgs] == ["in", "out"]
    assert client.get(f"/api/public/{slug}/messages", params={"phone": "unknown", "token": "t" * 24}).json()["messages"] == []
