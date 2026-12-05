from conftest import csrf_for, login_as


def test_wizard_shop_step_creates_shop(client, mstore):
    login_as(client, mstore, with_shop=False)
    r = client.post("/setup/shop", data={"name": "Zara Foods", "city": "Lahore", "timezone": "Asia/Karachi",
                                         "language": "english", "csrf": csrf_for(client)}, follow_redirects=False)
    assert r.headers["location"] == "/setup/menu"
    shop = mstore.db.shops.find_one({"slug": "zara-foods"})
    assert shop["rules"]["chat.signature"] == "- Zara Foods" and shop["rules"]["chat.language"] == "english"


def test_wizard_rejects_bad_menu_row(client, mstore):
    login_as(client, mstore)
    r = client.post("/setup/menu", data={"name[]": ["Kheer"], "price[]": ["200"], "floor[]": ["250"], "prep[]": ["20"],
                                         "cap[]": ["10"], "csrf": csrf_for(client)})
    assert r.status_code == 200 and "above price" in r.text


def test_wizard_sample_menu_and_skip_to_done(client, mstore):
    login_as(client, mstore)
    client.post("/setup/sample-menu", data={"csrf": csrf_for(client)})
    for s in ("delivery", "style"):
        client.post(f"/setup/skip/{s}", data={"csrf": csrf_for(client)})
    r = client.post("/setup/done", data={"csrf": csrf_for(client)}, follow_redirects=False)
    shop = mstore.db.shops.find_one({})
    assert shop["setup_done"] is True and r.headers["location"] == "/app"
    assert len(mstore.for_shop(str(shop["_id"])).menu_items()) >= 6


def test_wizard_delivery_saves_areas(client, mstore):
    login_as(client, mstore)
    client.post("/setup/delivery", data={"area[]": ["Gulshan", "DHA"], "fee[]": ["150", "250"], "pickup": "on",
                                         "hours": "10:00-21:00", "csrf": csrf_for(client)})
    shop = mstore.db.shops.find_one({})
    assert shop["rules"]["delivery.areas"] == {"Gulshan": 150, "DHA": 250} and shop["rules"]["kitchen.hours"] == "10:00-21:00"


def test_wizard_requires_csrf(client, mstore):
    login_as(client, mstore)
    r = client.post("/setup/delivery", data={"area[]": ["X"], "fee[]": ["1"], "hours": "10:00-21:00"})
    assert r.status_code == 403
