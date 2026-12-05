from ui.menu_editor import (rows_from_items, save_item_details, save_items, save_rules, split_list,
                            validate_addons, validate_items, validate_rules)


def test_item_details_roundtrip(store):
    assert validate_addons([{"name": "Raita", "price": 0}, {"name": "", "price": 5}, {"name": "raita", "price": -1}])
    save_item_details(store, "biryani_chicken", split_list("chicken, rice\nsaffron"), ["dairy"],
                      [{"name": "Raita", "price": 0}, {"name": "Kebab", "price": 90}], ["single", "family"])
    b = store.menu_item("biryani_chicken")
    assert b["ingredients"] == ["chicken", "rice", "saffron"] and b["add_ons"][1] == {"name": "Kebab", "price": 90}
    assert b["price"] == 550 and b["portions"] == ["single", "family"]

GOOD = {"name": "Chicken Biryani", "price": 550, "floor_price": 500, "prep_minutes": 40, "daily_capacity": 20,
        "available_today": True, "description": ""}


def test_valid_rows_pass():
    assert validate_items([GOOD]) == []


def test_floor_above_price_rejected():
    assert any("above price" in e for e in validate_items([dict(GOOD, floor_price=600)]))


def test_bad_numbers_rejected():
    errs = validate_items([dict(GOOD, prep_minutes=0, daily_capacity=-1, price="abc")])
    assert len(errs) == 3


def test_missing_name_and_duplicates():
    errs = validate_items([dict(GOOD, name=""), GOOD, dict(GOOD, name="chicken  biryani")])
    assert any("name is required" in e for e in errs) and any("duplicate" in e for e in errs)


def test_rules_validation():
    ok = {"negotiation.style": "firm", "negotiation.max_discount_pct": 5, "negotiation.max_rounds": 2,
          "kitchen.buffer_minutes": 10, "kitchen.max_parallel_orders": 3, "kitchen.hours": "10:00-21:00",
          "delivery.areas": '{"Gulshan": 150}', "chat.signature": "- Test"}
    assert validate_rules(ok) == []
    bad = dict(ok, kitchen_hours="x")
    bad["kitchen.hours"] = "22:00-11:00"
    bad["delivery.areas"] = "not json"
    bad["negotiation.style"] = "rude"
    errs = validate_rules(bad)
    assert len(errs) == 3


def test_save_items_keeps_addons_and_removes_deleted(store):
    items = store.menu_items()
    rows = rows_from_items(items)
    rows = [r for r in rows if r["name"] != "Haleem"]  # delete haleem
    rows[0]["floor_price"] = 520  # biryani floor up
    rows.append(dict(GOOD, name="Kheer", price=250, floor_price=225, prep_minutes=20, daily_capacity=10))
    saved, removed = save_items(store, rows, items)
    assert (saved, removed) == (3, 1)
    b = store.menu_item("biryani_chicken")
    assert b["floor_price"] == 520 and b["add_ons"][0]["name"] == "Raita"
    assert store.menu_item("haleem") is None and store.menu_item("kheer")["price"] == 250


def test_save_rules_roundtrip(store):
    save_rules(store, {"negotiation.style": "flexible", "negotiation.max_discount_pct": "15", "negotiation.max_rounds": 2,
                       "kitchen.buffer_minutes": 20, "kitchen.max_parallel_orders": 2, "kitchen.hours": "12:00-23:00",
                       "delivery.areas": '{"Malir": 300}', "chat.signature": "- X", "delivery.pickup_allowed": False,
                       "negotiation.allow_free_addon_as_sweetener": False})
    assert store.rule("negotiation.max_discount_pct") == 15
    assert store.rule("delivery.areas") == {"Malir": 300}
    assert store.rule("delivery.pickup_allowed") is False
