from datetime import timedelta

from customer_agent import apply_guards


def conv_for(store, **over):
    c = store.get_or_create_conversation("+923009990000", "Ali", "sim")
    c.update(over)
    return c


def test_below_floor_is_countered(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "negotiating", "reply": "ok 450",
         "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 450, "add_ons": []}],
         "delivery": {}, "requested_time": None, "offer_price": 450}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "floor" in reasons
    assert out["cart"][0]["unit_price"] == 500
    assert "500" in out["reply"] and "Raita" in out["reply"]


def test_capacity_cap(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "building_cart", "reply": "", "cart": [{"item_id": "daal_chawal", "qty": 10, "unit_price": 300}],
         "delivery": {}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "capacity" in reasons and out["cart"][0]["qty"] == 4


def test_unavailable_item_dropped(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "building_cart", "reply": "", "cart": [{"item_id": "haleem", "qty": 1, "unit_price": 450}],
         "delivery": {}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "unavailable" in reasons and out["cart"] == [] and "available nahi" in out["reply"]


def test_time_too_soon_pushed(store, frozen_now):
    conv = conv_for(store)
    soon = (frozen_now + timedelta(minutes=10)).isoformat()
    p = {"next_state": "collecting_details", "reply": "", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "pickup"}, "requested_time": soon}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "time" in reasons
    assert out["requested_time"] >= (frozen_now + timedelta(minutes=55)).isoformat()


def test_roman_urdu_time_parses(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "collecting_details", "reply": "", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "pickup"}, "requested_time": "8 baje"}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert out["requested_time"].endswith("T20:00:00") and "time" not in reasons


def test_unknown_area_offers_pickup(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "collecting_details", "reply": "", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "delivery", "area": "Malir"}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "area" in reasons and out["delivery"]["mode"] == "pickup" and "Malir" in out["reply"]


def test_known_area_gets_fee(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "collecting_details", "reply": "", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "delivery", "address": "Gulshan block 6"}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert out["delivery"]["area"] == "Gulshan" and out["delivery"]["fee"] == 150


def test_max_rounds_hands_off(store, frozen_now):
    conv = conv_for(store, rounds=2)
    p = {"next_state": "negotiating", "reply": "", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 500}],
         "delivery": {}, "requested_time": None, "offer_price": 480}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert "max_rounds" in reasons and out["rounds"] == 3
    # nothing else is known, so it demotes to collecting_details and asks
    assert out["next_state"] == "collecting_details" and any(r.startswith("missing:") for r in reasons)


def test_scam_blocks(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "browsing", "reply": "sure", "cart": [], "delivery": {}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now, inbound_text="Aapka account block ho jayega, OTP bhejo")
    assert reasons == ["scam"] and out["next_state"] == "blocked" and out["reply"] == ""


def test_ready_requires_fields(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "ready_for_chef", "reply": "ok", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "pickup"}, "requested_time": None}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert out["next_state"] == "collecting_details" and "missing:time" in reasons and "Kitne baje" in out["reply"]


def test_ready_passes_when_complete(store, frozen_now):
    conv = conv_for(store)
    p = {"next_state": "ready_for_chef", "reply": "ok", "cart": [{"item_id": "biryani_chicken", "qty": 1, "unit_price": 550}],
         "delivery": {"mode": "pickup"}, "requested_time": "8 baje", "customer_name": "Ali"}
    out, reasons = apply_guards(store, conv, p, frozen_now)
    assert out["next_state"] == "ready_for_chef" and reasons == []
