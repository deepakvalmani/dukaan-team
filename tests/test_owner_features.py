from customer_agent import chef_decide, chef_send, handle_inbound

PHONE = "+923007770000"


def test_take_over_pauses_agent_and_chef_can_reply(store, frozen_now, no_llm):
    r = handle_inbound(store, PHONE, "Hina", "biryani kitne ki hai?")
    assert r["reply"]
    store.set_paused(r["conversation_id"], True)
    r2 = handle_inbound(store, PHONE, "Hina", "aur kya hai?")
    assert r2["reply"] == "" and r2["source"] == "paused"
    out = chef_send(store, r["conversation_id"], "Hina, main Amna, aaj special nihari bhi hai!")
    assert out["sent"]
    msgs = store.messages(r["conversation_id"], limit=10)
    assert msgs[-1]["source"] == "chef" and msgs[-2]["direction"] == "in"
    store.set_paused(r["conversation_id"], False)
    r3 = handle_inbound(store, PHONE, "Hina", "daal chawal kitne ka?")
    assert r3["reply"] and r3["source"] != "paused"


def test_delivered_and_day_report(store, frozen_now, no_llm):
    for t in ("2 plate biryani chahiye 900 mein", "Gulshan 8 baje", "Ali"):
        r = handle_inbound(store, PHONE, None, t)
    chef_decide(store, r["order_id"], "confirm", eta_minutes=30)
    store.mark_delivered(r["order_id"])
    assert store.order(r["order_id"])["status"] == "delivered"
    assert store.conversation(r["conversation_id"])["state"] == "closed"
    rep = store.day_report()
    assert rep["delivered"] == 1 and rep["confirmed"] == 1
    assert rep["revenue"] == 2 * 500 + 150 and rep["above_floor"] == 0
    assert rep["lowballs_held"] >= 1 and rep["top_items"][0] == ("Chicken Biryani", 2)


def test_greeting_rule_used_on_first_message(store, frozen_now, no_llm):
    store.set_rule("chat.greeting", "Salaam from TestKitchen!")
    r = handle_inbound(store, "+923001230000", None, "hello")
    assert r["reply"].startswith("Salaam from TestKitchen!")
