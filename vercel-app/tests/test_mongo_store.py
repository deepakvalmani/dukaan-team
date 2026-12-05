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


def test_conversation_and_messages(shop):
    c = shop.get_or_create_conversation("0300-1112222", "Sana")
    assert c["state"] == "new" and c["cart"] == []
    assert shop.get_or_create_conversation("0300-1112222")["id"] == c["id"]
    shop.add_message(c["id"], "in", "salam")
    shop.add_message(c["id"], "out", "wa alaikum", state_after="browsing", source="llm")
    m = shop.messages(c["id"])
    assert [x["direction"] for x in m] == ["in", "out"] and m[1]["state_after"] == "browsing"
    shop.update_conversation(c["id"], state="negotiating", cart=[{"item_id": "biryani_chicken", "qty": 2}])
    assert shop.conversation(c["id"])["cart"][0]["qty"] == 2
    assert shop.conversations("negotiating")[0]["id"] == c["id"]


def test_orders_and_reports(shop):
    c = shop.get_or_create_conversation("0300-1", "Ali")
    oid = shop.create_order(c["id"], c["customer_id"],
                            [{"item_id": "biryani_chicken", "name": "Chicken Biryani", "qty": 2, "unit_price": 500}],
                            1000, 1000)
    o = shop.order(oid)
    assert o["status"] == "awaiting_chef" and o["name"] == "Ali" and o["items"][0]["qty"] == 2
    shop.update_order(oid, status="confirmed", eta_minutes=40, ready_at="2026-12-05 19:00")
    shop.mark_delivered(oid)
    assert shop.order(oid)["status"] == "delivered" and shop.conversation(c["id"])["state"] == "closed"
    assert shop.day_report()["revenue"] == 1000 and shop.today_counts()["orders"] == 1
    assert shop.customer_history("0300-1")["orders"] == 1 and shop.customers()[0]["total_spent"] == 1000


def test_pause_and_flags(shop):
    c = shop.get_or_create_conversation("0300-9", None)
    shop.set_paused(c["id"], True)
    assert shop.conversation(c["id"])["agent_paused"] == 1
    shop.add_flag(c["id"], "scam", {"text": "otp"})
    assert shop.flags()[0]["kind"] == "scam"


def test_clear_chats_keeps_menu(shop):
    shop.get_or_create_conversation("0300-9", None)
    shop.clear_chats()
    assert shop.conversations() == [] and len(shop.menu_items()) > 0
