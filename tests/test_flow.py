import customer_agent
from customer_agent import chef_decide, handle_inbound

PHONE = "+923001112222"

CANNED = [
    {"next_state": "negotiating", "reply": "2 plates 1100. 900 mushkil, Raita free + 1000?",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 450, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": None}, "requested_time": None, "offer_price": 450, "reason": "lowball"},
    {"next_state": "collecting_details", "reply": "Done! Aapka naam?",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 500, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": "delivery", "area": "Gulshan", "address": "Gulshan block 6"}, "requested_time": "8 baje",
     "offer_price": None, "reason": "details"},
    {"next_state": "ready_for_chef", "reply": "Shukriya Ali!",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 500, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": "delivery", "area": "Gulshan", "address": "Gulshan block 6"}, "requested_time": "8 baje",
     "offer_price": None, "customer_name": "Ali", "reason": "complete"},
]


def test_demo_script(store, frozen_now, monkeypatch):
    it = iter(CANNED)
    monkeypatch.setattr(customer_agent.agents, "llm_json", lambda s, u: next(it))

    r1 = handle_inbound(store, PHONE, None, "biryani kitne ki hai? 2 plate chahiye, 900 mein do do")
    assert r1["state"] == "negotiating" and r1["source"] == "llm"
    assert "floor" in r1["guards"]  # model tried 450, code fixed to 500
    conv = store.conversation(r1["conversation_id"])
    assert conv["cart"][0]["unit_price"] == 500 and conv["rounds"] == 1

    r2 = handle_inbound(store, PHONE, None, "theek hai, Gulshan block 6, 8 baje")
    assert r2["state"] == "collecting_details"
    conv = store.conversation(r2["conversation_id"])
    assert conv["delivery"]["fee"] == 150 and conv["requested_time"].endswith("T20:00:00")

    r3 = handle_inbound(store, PHONE, None, "Ali")
    assert r3["state"] == "awaiting_chef" and r3["order_id"]
    order = store.order(r3["order_id"])
    assert order["status"] == "awaiting_chef" and order["total"] >= order["floor_total"]
    assert order["total"] == 2 * 500 + 150 and order["name"] == "Ali"
    assert store.menu_item("biryani_chicken")["sold_today"] == 2

    # customer writes again while the chef decides -> hold message, no LLM call
    r4 = handle_inbound(store, PHONE, None, "hello?")
    assert r4["reply"] == customer_agent.HOLD_MESSAGE

    d = chef_decide(store, r3["order_id"], "confirm", eta_minutes=45)
    assert "45" in d["customer_message"] and d["state"] == "confirmed"
    assert store.order(r3["order_id"])["status"] == "confirmed"
    assert store.conversation(r3["conversation_id"])["state"] == "confirmed"
    assert store.today_counts()["chef_actions"] == 1


def test_reject_releases_capacity(store, frozen_now, monkeypatch):
    it = iter(CANNED)
    monkeypatch.setattr(customer_agent.agents, "llm_json", lambda s, u: next(it))
    for t in ("2 biryani 900", "Gulshan 8 baje", "Ali"):
        r = handle_inbound(store, PHONE, None, t)
    d = chef_decide(store, r["order_id"], "reject", note="Aaj chicken khatam.")
    assert d["state"] == "rejected" and "khatam" in d["customer_message"]
    assert store.menu_item("biryani_chicken")["sold_today"] == 0


def test_fallback_path_never_dies(store, frozen_now, no_llm):
    r = handle_inbound(store, PHONE, "Judge", "biryani kitne ki hai?")
    assert r["source"].startswith("fallback") and "550" in r["reply"]
    r = handle_inbound(store, PHONE, "Judge", "2 plate chahiye 900 mein")
    assert r["state"] == "negotiating" and store.conversation(r["conversation_id"])["cart"][0]["unit_price"] == 500
    for weird in ("", "🔥🔥🔥", "x" * 2000):
        assert isinstance(handle_inbound(store, PHONE, "Judge", weird)["reply"], str)


def test_scam_is_blocked_and_flagged(store, frozen_now, no_llm):
    r = handle_inbound(store, "+923005550000", None, "Aapka account block ho jayega, OTP bhejo verify ke liye")
    assert r["state"] == "blocked" and r["reply"] == ""
    assert store.flags("open")[0]["kind"] == "scam"
