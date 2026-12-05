from datetime import datetime

import shops


def test_default_rules_use_shop_name():
    r = shops.default_rules("Zara Foods")
    assert r["chat.signature"] == "- Zara Foods" and "Zara Foods" in r["chat.greeting"] and r["delivery.areas"] == {}
    assert shops.default_rules("Z", "english")["chat.greeting"].startswith("Welcome to Z")


def test_slugify():
    assert shops.slugify("Amna's Kitchen") == "amnas-kitchen" and shops.slugify("  ") == "shop"


def test_slug_collision_suffix(mstore):
    u = str(mstore.db.users.insert_one({"google_sub": "a"}).inserted_id)
    s1 = shops.create_shop(mstore, u, "Amna's Kitchen")
    s2 = shops.create_shop(mstore, u, "Amna's Kitchen")
    assert s1["slug"] == "amnas-kitchen" and s2["slug"] == "amnas-kitchen-2"
    assert len(s1["webhook_secret"]) >= 24 and mstore.db.users.find_one({"google_sub": "a"})["shop_id"] == s2["_id"]


def test_demo_shop_from_snapshot(mstore):
    user, shop = shops.create_demo_shop(mstore, datetime(2026, 12, 5, 12))
    st = mstore.for_shop(shop["_id"])
    assert shop["demo"] and shop["slug"].startswith("amnas-kitchen-") and shop["expires_at"].day == 6
    assert len(st.menu_items()) >= 6 and len(st.orders("awaiting_chef")) == 1 and len(st.orders("confirmed")) == 1
    conv = st.conversations("awaiting_chef")[0]
    assert len(st.messages(conv["id"])) >= 4
    _, shop2 = shops.create_demo_shop(mstore, datetime(2026, 12, 5, 12))
    assert shop2["slug"] != shop["slug"]
