from conftest import csrf_for, login_as


def test_add_edit_delete_item(client, mstore):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    body = {"name": "Kheer", "price": 250, "floor_price": 225, "prep_minutes": 20, "daily_capacity": 10,
            "available_today": True, "description": ""}
    assert client.post("/api/menu/item", json=body, headers=h).status_code == 200
    bad = {**body, "item_id": "kheer", "price": 200, "floor_price": 250}
    assert client.post("/api/menu/item", json=bad, headers=h).status_code == 400
    client.post("/api/menu/details", json={"item_id": "kheer", "ingredients": ["milk", "rice"], "allergens": ["dairy"],
                                           "add_ons": [{"name": "Nuts", "price": 30}], "portions": []}, headers=h)
    menu = client.get("/api/state").json()["menu"]
    kheer = next(m for m in menu if m["id"] == "kheer")
    assert kheer["add_ons"] == [{"name": "Nuts", "price": 30}] and kheer["ingredients"] == ["milk", "rice"]
    client.post("/api/menu/delete", json={"item_id": "kheer"}, headers=h)
    assert all(m["id"] != "kheer" for m in client.get("/api/state").json()["menu"])


def test_rules_and_profile(client, mstore):
    login_as(client, mstore)
    h = {"X-CSRF": csrf_for(client)}
    assert client.post("/api/rules", json={"rules": {"kitchen.hours": "22:00-11:00"}}, headers=h).status_code == 400
    client.post("/api/rules", json={"rules": {"negotiation.max_rounds": 2, "safety.block_patterns": ["x"]}}, headers=h)
    r = client.get("/api/state").json()["rules"]
    assert r["negotiation.max_rounds"] == 2 and r["safety.block_patterns"] != ["x"]
    client.post("/api/profile", json={"shop.name": "New Name", "chat.signature": "- N", "chat.greeting": "Hi",
                                      "chat.tone": "warm", "chat.language": "english", "chat.templates": ["a"]}, headers=h)
    assert mstore.db.shops.find_one({})["name"] == "New Name"
    assert client.get("/api/state").json()["rules"]["chat.language"] == "english"


def test_menu_page_renders(client, mstore):
    login_as(client, mstore)
    assert 'id="menucards"' in client.get("/app/menu").text
