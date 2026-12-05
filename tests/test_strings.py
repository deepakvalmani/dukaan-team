import customer_agent as agent
from agent_strings import S, LANGS


def test_english_set_has_every_key_roman_urdu_has():
    ru, en = S({"chat.language": "roman_urdu"}), S({"chat.language": "english"})
    assert set(ru) == set(en) and all(en[k] for k in en)
    assert LANGS == ("roman_urdu", "english", "mixed")


def test_mixed_uses_roman_urdu():
    assert S({"chat.language": "mixed"}) == S({"chat.language": "roman_urdu"})


def test_unknown_language_falls_back_to_roman_urdu():
    assert S({"chat.language": "french"}) == S({"chat.language": "roman_urdu"})


def test_hold_message_english(store, no_llm):
    store.set_rule("chat.language", "english")
    c = store.get_or_create_conversation("0300-1", "Zed")
    store.update_conversation(c["id"], state="awaiting_chef")
    out = agent.handle_inbound(store, "0300-1", "Zed", "hello?")
    assert out["reply"] == "The chef is looking at your order, I will confirm in 2 minutes."


def test_floor_note_english(store, no_llm, frozen_now):
    store.set_rule("chat.language", "english")
    store.set_rule("negotiation.style", "firm")
    out = agent.handle_inbound(store, "0300-2", "Ali", "2 plate biryani 400 mein do")
    assert "cannot go below Rs" in out["reply"]


def test_confirm_message_english(store, no_llm, frozen_now):
    store.set_rule("chat.language", "english")
    c = store.get_or_create_conversation("0300-3", "Sara")
    oid = store.create_order(c["id"], c["customer_id"],
                             [{"item_id": "biryani_chicken", "name": "Chicken Biryani", "qty": 1, "unit_price": 550}], 550)
    msg = agent.chef_decide(store, oid, "confirm", eta_minutes=30)["customer_message"]
    assert msg.startswith("Order confirmed ✅") and "ready in 30 min" in msg.lower()


def test_empty_areas_says_pickup_only(store, no_llm, frozen_now):
    store.set_rule("delivery.areas", {})
    out = agent.handle_inbound(store, "0300-4", "Bilal", "1 biryani Clifton deliver kar do 8 baje")
    assert "sirf pickup" in out["reply"].lower()
