"""Per-shop WhatsApp webhook and the Connect WhatsApp page."""
from conftest import csrf_for, login_as


def test_hook_both_shapes_and_secret(client, mstore, no_llm):
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    client.cookies.clear()
    url = f"/hook/{shop['slug']}/{shop['webhook_secret']}"
    r = client.post(url, json={"query": {"sender": "0300-8", "message": "salam"}})
    assert r.status_code == 200 and r.json()["replies"][0]["message"] and r.json()["reply"]
    assert client.post(url, json={"phone": "0300-8", "text": "menu?"}).status_code == 200
    assert client.post(f"/hook/{shop['slug']}/wrong", json={"phone": "1", "text": "x"}).status_code == 404
    assert client.post(f"/hook/nope/{shop['webhook_secret']}", json={"phone": "1", "text": "x"}).status_code == 404
    cust = mstore.db.customers.find_one({"phone": "0300-8"})
    assert mstore.db.conversations.find_one({"customer_id": str(cust["_id"])})["channel"] == "whatsapp"


def test_regenerate_secret_invalidates_old(client, mstore, no_llm):
    login_as(client, mstore)
    shop = mstore.db.shops.find_one({})
    old = shop["webhook_secret"]
    page = client.get("/app/whatsapp")
    assert page.status_code == 200 and "Coming soon" in page.text and old in page.text
    r = client.post("/api/settings/webhook-secret", json={}, headers={"X-CSRF": csrf_for(client)})
    assert r.status_code == 200 and r.json()["secret"] != old
    client.cookies.clear()
    assert client.post(f"/hook/{shop['slug']}/{old}", json={"phone": "1", "text": "x"}).status_code == 404
    assert client.post(f"/hook/{shop['slug']}/{r.json()['secret']}", json={"phone": "1", "text": "x"}).status_code == 200


def test_copy_buttons_do_not_break_on_quotes(client, mstore, no_llm):
    """A link inside onclick="..." must not be emitted as a double-quoted JSON string."""
    login_as(client, mstore)
    for path in ("/app/whatsapp", "/app/settings"):
        html = client.get(path).text
        assert 'writeText("http' not in html, path
        assert 'data-copy="http://localhost:8000/c/' in html, path
