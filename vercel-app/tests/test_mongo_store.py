def test_menu_roundtrip(shop):
    b = shop.menu_item("biryani_chicken")
    assert b["id"] == "biryani_chicken" and b["price"] == 550 and b["remaining"] == 20
    shop.adjust_sold("biryani_chicken", 3)
    assert shop.menu_item("biryani_chicken")["remaining"] == 17
    shop.set_available("biryani_chicken", False)
    assert "biryani_chicken" not in [i["id"] for i in shop.menu_items(available_only=True)]


def test_upsert_keeps_sold_today(shop):
    shop.adjust_sold("biryani_chicken", 2)
    item = shop.menu_item("biryani_chicken")
    item["price"] = 600
    shop.upsert_menu_item(item)
    b = shop.menu_item("biryani_chicken")
    assert b["price"] == 600 and b["sold_today"] == 2


def test_rules(shop):
    assert shop.rule("negotiation.style") == "bundle_first"
    shop.set_rule("negotiation.max_rounds", 2)
    assert shop.all_rules()["negotiation.max_rounds"] == 2


def test_sold_reset_new_day(shop):
    shop.adjust_sold("biryani_chicken", 5)
    shop.reset_sold_if_new_day("2026-12-06")
    assert shop.menu_item("biryani_chicken")["sold_today"] == 0
    shop.adjust_sold("biryani_chicken", 1)
    shop.reset_sold_if_new_day("2026-12-06")
    assert shop.menu_item("biryani_chicken")["sold_today"] == 1


def test_audit(shop):
    shop.audit("chef", "edit_menu", "menu_item", 0, "x")
    assert shop.audit_rows(5)[0]["action"] == "edit_menu"
