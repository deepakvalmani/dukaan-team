def test_load_menu_and_rules(store):
    items = store.menu_items()
    assert {i["id"] for i in items} == {"biryani_chicken", "daal_chawal", "haleem"}
    b = store.menu_item("biryani_chicken")
    assert b["price"] == 550 and b["floor_price"] == 500 and b["remaining"] == 20
    assert b["add_ons"][0]["name"] == "Raita"
    assert store.rule("delivery.areas")["Gulshan"] == 150
    assert store.rule("negotiation.max_rounds") == 3
    assert store.rule("chat.signature") == "- Amna's Kitchen"
    assert len(store.menu_items(available_only=True)) == 2


def test_conversation_roundtrip(store):
    conv = store.get_or_create_conversation("+923001112222", "Ali", "sim")
    assert conv["state"] == "new" and conv["phone"] == "+923001112222"
    store.update_conversation(conv["id"], state="negotiating", cart=[{"item_id": "biryani_chicken", "qty": 2}])
    again = store.get_or_create_conversation("+923001112222", None, "sim")
    assert again["id"] == conv["id"] and again["cart"][0]["qty"] == 2
    store.add_message(conv["id"], "in", "hi")
    store.add_message(conv["id"], "out", "salam", state_after="browsing", reason="greet", source="llm")
    msgs = store.messages(conv["id"])
    assert [m["direction"] for m in msgs] == ["in", "out"]


def test_orders_and_counts(store):
    conv = store.get_or_create_conversation("+923001112223", "Sara", "sim")
    oid = store.create_order(conv["id"], conv["customer_id"], [{"item_id": "daal_chawal", "qty": 3}], 900, 810)
    assert store.order(oid)["status"] == "awaiting_chef"
    store.update_order(oid, status="confirmed", eta_minutes=40)
    assert store.orders("confirmed")[0]["id"] == oid
    store.audit("chef", "confirm", "order", oid, "eta 40")
    assert store.today_counts()["chef_actions"] == 1
    assert store.audit_rows(5)[0]["agent"] == "chef"
