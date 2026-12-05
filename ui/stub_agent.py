"""Canned Customer Agent with the frozen handle_inbound / chef_decide signatures.

Advances new -> negotiating -> collecting_details -> awaiting_chef on the 3rd
customer message and creates an order at the hand-off. Used until
customer_agent.py lands on main.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

NEGOTIATING_STATES = {"browsing", "asking", "building_cart", "negotiating", "collecting_details"}


def _item(store, item_id: str = "biryani_chicken") -> dict:
    it = store.menu_item(item_id)
    if it is None:
        items = store.menu_items(available_only=True)
        it = items[0] if items else {"id": item_id, "name": "Chicken Biryani", "price": 550, "floor_price": 500,
                                     "prep_minutes": 40, "add_ons": [{"name": "Raita", "price": 50}]}
    return it


def _qty(text: str) -> int:
    m = re.search(r"(\d+)\s*(plate|plates|portion|pcs|x)", text.lower())
    return int(m.group(1)) if m else 2


def _area(store, text: str) -> tuple[str | None, int]:
    areas = store.rule("delivery.areas", {}) or {}
    low = text.lower()
    for a, fee in areas.items():
        if a.lower() in low:
            return a, int(fee)
    return None, 0


def _time(text: str) -> str:
    m = re.search(r"(\d{1,2})\s*(baje|pm|am|:00)", text.lower())
    if m:
        return f"{int(m.group(1)):d}:00"
    return "8:00"


def handle_inbound(store, phone: str, name: str | None, text: str, channel: str = "sim") -> dict:
    conv = store.get_or_create_conversation(phone, name, channel)
    cid = conv["id"]
    state = conv.get("state", "new")
    store.add_message(cid, "in", text)
    guards: list[str] = []
    order_id = None
    sig = store.rule("shop.signature", "- Amna's Kitchen")

    if state in ("awaiting_chef", "ready_for_chef"):
        reply = "Chef abhi dekh rahi hain, bas 2 minute. Confirm hote hi batati hoon."
        new_state, reason = state, "order already with chef"
    elif state == "confirmed":
        reply = "Aapka order confirmed hai, time pe pohanch jayega. Shukriya!"
        new_state, reason = state, "order already confirmed"
    elif state in ("rejected", "closed", "blocked"):
        reply = "Aaj ke liye hum ye order nahi le pa rahe, kal zaroor try karein."
        new_state, reason = state, "conversation closed"
    elif state in ("new", "browsing", "asking", "building_cart"):
        it = _item(store)
        qty = _qty(text)
        price, floor = int(it["price"]), int(it["floor_price"])
        addon = (it.get("add_ons") or [{"name": "Raita"}])[0]["name"]
        cart = [{"item_id": it["id"], "name": it["name"], "qty": qty, "unit_price": floor,
                 "add_ons": [{"name": addon, "price": 0}]}]
        store.update_conversation(cid, cart=cart, rounds=1)
        guards.append("floor_price")
        reply = (f"{it['name']} Rs {price} per plate hai. {qty} plate ke liye Rs {price*qty} banta hai; "
                 f"Rs {floor*qty} mein de sakti hoon aur {addon} free. Taiyar hone mein "
                 f"{it.get('prep_minutes', 40)} minute lagte hain. Chalega?")
        new_state, reason = "negotiating", f"countered at floor Rs {floor}/plate with free {addon}"
    elif state == "negotiating":
        area, fee = _area(store, text)
        mode = "delivery" if area else ("pickup" if "pickup" in text.lower() else "delivery")
        t = _time(text)
        delivery = {"mode": mode, "area": area, "address": text.strip(), "fee": fee, "time": t}
        store.update_conversation(cid, delivery=delivery, rounds=2)
        guards.extend(["capacity", "kitchen_hours"])
        where = f"{area} delivery (Rs {fee})" if area else "pickup"
        reply = f"Theek hai, {where}, {t} baje. Kitchen mein slot hai. Order kis naam se likhun?"
        new_state, reason = "collecting_details", "capacity and hours ok; collecting name"
    else:  # collecting_details -> hand off
        known = conv.get("name")
        if known == conv.get("phone") or known == phone:
            known = None  # the sqlite store defaults a missing name to the phone
        cust_name = name or known or text.strip().split()[0].title()
        if hasattr(store, "set_customer_name") and conv.get("customer_id") is not None:
            store.set_customer_name(conv["customer_id"], cust_name)
        else:
            store.update_conversation(cid, name=cust_name)
        cart = conv.get("cart") or conv.get("cart_json") or []
        if isinstance(cart, str):
            import json
            cart = json.loads(cart or "[]")
        if not cart:
            it = _item(store)
            cart = [{"item_id": it["id"], "name": it["name"], "qty": 2, "unit_price": int(it["floor_price"]),
                     "add_ons": []}]
        delivery = conv.get("delivery") or conv.get("delivery_json") or {}
        if isinstance(delivery, str):
            import json
            delivery = json.loads(delivery or "{}")
        fee = int(delivery.get("fee", 0) or 0)
        total = sum(int(c["unit_price"]) * int(c["qty"]) for c in cart) + fee
        floor_total = 0
        for c in cart:
            it = store.menu_item(c["item_id"]) or {"floor_price": c["unit_price"]}
            floor_total += int(it["floor_price"]) * int(c["qty"])
        floor_total += fee
        order_id = store.create_order(cid, conv.get("customer_id", cid), cart, total, floor_total)
        store.audit("customer_agent", "handoff", "order", order_id, f"complete order Rs {total}, floor Rs {floor_total}")
        reply = f"Shukriya {cust_name}! Order note kar liya, Rs {total}. Chef se confirm karwa deti hoon. {sig}"
        new_state, reason = "awaiting_chef", "complete order handed to chef"

    store.add_message(cid, "out", reply, state_after=new_state, reason=reason, source="stub")
    store.update_conversation(cid, state=new_state)
    store.audit("customer_agent", "reply", "conversation", cid, reason)
    if guards:
        store.audit("guard", "checked", "conversation", cid, ", ".join(guards))
    return {"reply": reply, "state": new_state, "conversation_id": cid, "reason": reason,
            "order_id": order_id, "guards": guards, "source": "stub"}


def chef_decide(store, order_id: int, decision: str, eta_minutes: int | None = None, note: str = "") -> dict:
    o = store.order(order_id)
    cid = o["conversation_id"]
    sig = store.rule("shop.signature", "- Amna's Kitchen")
    if decision == "confirm":
        eta = int(eta_minutes or 45)
        ready_at = (datetime.now() + timedelta(minutes=eta)).strftime("%H:%M")
        store.update_order(order_id, status="confirmed", eta_minutes=eta, ready_at=ready_at, decision_note=note or "")
        msg = f"Confirmed! Order {ready_at} pe pohanch jayega. {sig}"
        state = "confirmed"
    elif decision == "counter":
        store.update_order(order_id, status="countered", decision_note=note or "")
        msg = f"Chef ne kaha: {note or 'thora adjust karna parega'}. Chalega?"
        state = "negotiating"
    else:
        store.update_order(order_id, status="rejected", decision_note=note or "")
        msg = f"Maazrat, aaj ye order nahi le pa rahe{': ' + note if note else ''}. Kal zaroor try karein. {sig}"
        state = "rejected"
    store.add_message(cid, "out", msg, state_after=state, reason=f"chef {decision}", source="chef")
    store.update_conversation(cid, state=state)
    reason = f"eta {eta_minutes or 45} min" if decision == "confirm" else (note or decision)
    store.audit("chef", decision, "order", order_id, reason)
    return {"customer_message": msg, "state": state}
