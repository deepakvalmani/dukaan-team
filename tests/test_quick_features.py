import customer_agent as agent


def test_sold_out_toggle_hides_item(store):
    store.set_available("biryani_chicken", False)
    assert "biryani_chicken" not in [i["id"] for i in store.menu_items(available_only=True)]
    store.set_available("biryani_chicken", True)
    assert store.menu_item("biryani_chicken")["available_today"] is True


def test_customer_history_and_welcome_back(store, no_llm):
    assert store.customer_history("0300-9998888") == {"orders": 0, "last": None}
    conv = store.get_or_create_conversation("0300-9998888", "Zara")
    oid = store.create_order(conv["id"], conv["customer_id"], [{"item_id": "biryani_chicken", "name": "Chicken Biryani", "qty": 2, "unit_price": 550}], 1100)
    agent.chef_decide(store, oid, "confirm", eta_minutes=30)
    h = store.customer_history("0300-9998888")
    assert h["orders"] == 1 and h["last"]["total"] == 1100
    store.update_conversation(conv["id"], state="new")
    out = agent.handle_inbound(store, "0300-9998888", "Zara", "salam")
    assert "Welcome back" in out["reply"] and "Chicken Biryani" in out["reply"]


def test_templates_rule_default(store):
    assert len(store.rule("chat.templates")) >= 1
