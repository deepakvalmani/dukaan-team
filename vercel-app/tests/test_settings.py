from conftest import csrf_for, login_as


def test_settings_update_and_slug(client, mstore):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    client.post("/api/settings/shop", json={"name": "Hira Foods", "city": "Lahore", "whatsapp_number": "0300-1",
                                            "timezone": "Asia/Dubai"}, headers=h)
    assert mstore.db.shops.find_one({})["timezone"] == "Asia/Dubai"
    assert client.post("/api/settings/slug", json={"slug": "Bad Slug"}, headers=h).status_code == 400
    assert client.post("/api/settings/slug", json={"slug": "hira-foods"}, headers=h).status_code == 200
    assert mstore.db.shops.find_one({})["slug"] == "hira-foods"


def test_clear_chats_keeps_menu(client, mstore):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    client.post("/api/chat", json={"phone": "1", "text": "salam"}, headers=h)
    client.post("/api/settings/clear-chats", json={}, headers=h)
    s = client.get("/api/state").json()
    assert s["conversations"] == [] and len(s["menu"]) > 0


def test_demo_cannot_delete_or_rename(client, mstore):
    client.post("/auth/demo")
    h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/settings/delete-shop", json={}, headers=h).status_code == 403
    assert client.post("/api/settings/slug", json={"slug": "x"}, headers=h).status_code == 403
    assert "Delete shop" not in client.get("/settings").text


def test_deleted_shop_session_redirects(client, mstore):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    client.post("/api/settings/delete-shop", json={}, headers=h)
    r = client.get("/app", follow_redirects=False)
    assert r.headers["location"] == "/setup"
    assert mstore.db.shops.count_documents({}) == 0 and mstore.db.menu_items.count_documents({}) == 0


def test_settings_page_renders(client, mstore):
    login_as(client, mstore)
    body = client.get("/app/settings").text
    assert "Danger zone" in body and "Delete shop" in body
