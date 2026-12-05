from conftest import APP


def two_shops(mstore):
    ids = [str(mstore.db.shops.insert_one({"name": n, "slug": n.lower(),
                                           "rules": {"delivery.areas": {}, "chat.signature": "- " + n}}).inserted_id)
           for n in ("A", "B")]
    a, b = (mstore.for_shop(i) for i in ids)
    for s in (a, b):
        s.load_menu(APP / "demo" / "menu.json")
    return a, b


def test_same_phone_two_shops_separate_conversations(mstore):
    a, b = two_shops(mstore)
    ca = a.get_or_create_conversation("0300-1", "X")
    cb = b.get_or_create_conversation("0300-1", "Y")
    assert ca["id"] != cb["id"] and a.conversation(cb["id"]) is None and b.conversations()[0]["name"] == "Y"
    assert a.conversations()[0]["name"] == "X"  # B's name did not overwrite A's customer
    assert mstore.db.customers.count_documents({"phone": "0300-1"}) == 2


def test_menu_rules_orders_isolated(mstore):
    a, b = two_shops(mstore)
    a.set_rule("negotiation.max_rounds", 1)
    a.set_available("biryani_chicken", False)
    assert b.rule("negotiation.max_rounds") == 3  # B keeps the demo value, A's 1 did not leak
    assert b.menu_item("biryani_chicken")["available_today"]
    c = a.get_or_create_conversation("1", "x")
    oid = a.create_order(c["id"], c["customer_id"], [], 0)
    assert b.order(oid) is None and b.orders() == [] and b.audit_rows() == []
