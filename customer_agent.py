"""Customer Agent for home chefs (spec v3).

One inbound customer message -> one agent turn. The model proposes (next state,
cart, reply); the code enforces every rule (floor price, capacity, time, areas,
negotiation rounds, scam block, handoff requirements) before anything is saved
or sent. The chef is the only one who confirms an order (chef_decide).
"""
from __future__ import annotations

import json
import math
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

import agents
from agent_strings import S
from store import Store

HERE = Path(__file__).resolve().parent
PROMPT_PATH = HERE / "prompts" / "customer_agent.md"

STATES = ("new", "browsing", "asking", "building_cart", "negotiating", "collecting_details",
          "ready_for_chef", "awaiting_chef", "confirmed", "rejected", "closed", "blocked")
MODEL_STATES = ("browsing", "asking", "building_cart", "negotiating", "collecting_details", "ready_for_chef")

# Overridable clock for tests.
now_fn: Callable[[], datetime] = datetime.now

HOLD_MESSAGE = "Chef order dekh rahi hain, 2 min mein confirm karti hoon."
HANDOFF_MESSAGE = "Perfect! Chef se confirm karwa deti hoon, 2 minute dein."


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def _rules(store: Store) -> dict:
    return store.all_rules()


def _signature(rules: dict) -> str:
    return rules.get("chat.signature") or ""


def _hours(rules: dict) -> tuple[int, int]:
    m = re.match(r"(\d{1,2}):?(\d{2})?\s*-\s*(\d{1,2}):?(\d{2})?", str(rules.get("kitchen.hours", "11:00-22:00")))
    if not m:
        return 11, 22
    return int(m.group(1)), int(m.group(3))


def _effective_floor(item: dict, rules: dict) -> int:
    pct = float(rules.get("negotiation.max_discount_pct", 10) or 0)
    by_pct = math.ceil(item["price"] * (1 - pct / 100.0))
    return max(int(item["floor_price"]), by_pct)


def _parse_time(text: str | None, now: datetime, rules: dict) -> datetime | None:
    """'8 baje', '8:30', '7pm', '20:00', '1 baje', ISO string -> datetime (today or tomorrow)."""
    if not text:
        return None
    t = str(text).strip()
    try:
        return datetime.fromisoformat(t)
    except ValueError:
        pass
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|bje|bajay|o'?clock)?", t, re.I)
    if not m:
        return None
    hour, minute = int(m.group(1)), int(m.group(2) or 0)
    suffix = (m.group(3) or "").lower()
    if hour > 23:
        return None
    open_h, close_h = _hours(rules)
    if suffix == "pm" and hour < 12:
        hour += 12
    elif suffix == "am":
        pass
    elif hour < open_h and hour + 12 <= close_h:
        hour += 12  # "1 baje" means 13:00 for a kitchen that opens at 11
    cand = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if cand < now - timedelta(minutes=5):
        cand += timedelta(days=1)
    return cand


def _fmt_time(dt: datetime | None) -> str:
    if not dt:
        return ""
    h = dt.hour % 12 or 12
    return f"{h}:{dt.minute:02d} {'PM' if dt.hour >= 12 else 'AM'}"


def _match_area(text: str | None, areas: dict) -> str | None:
    if not text:
        return None
    low = str(text).lower()
    for a in areas:
        if a.lower() in low:
            return a
    return None


def _cart_totals(cart: list[dict], delivery: dict, store: Store, rules: dict) -> tuple[int, int]:
    agreed = floor = 0
    for line in cart:
        item = store.menu_item(line["item_id"])
        if not item:
            continue
        qty = int(line.get("qty", 1))
        agreed += qty * int(line.get("unit_price", item["price"]))
        agreed += sum(int(a.get("price", 0)) for a in line.get("add_ons", [])) * qty
        floor += qty * _effective_floor(item, rules)
    fee = int(delivery.get("fee", 0) or 0) if delivery.get("mode") == "delivery" else 0
    return agreed + fee, floor + fee


def _prep_minutes(cart: list[dict], store: Store, rules: dict) -> int:
    par = max(1, int(rules.get("kitchen.max_parallel_orders", 4)))
    best = 0
    for line in cart:
        item = store.menu_item(line["item_id"])
        if item:
            batches = math.ceil(int(line.get("qty", 1)) / par)
            best = max(best, int(item["prep_minutes"]) * batches)
    return best


def _is_scam(text: str, rules: dict) -> str | None:
    low = (text or "").lower()
    for pat in rules.get("safety.block_patterns", []):
        if pat.lower() in low:
            return pat
    if agents.SCAM_RE.search(text or ""):
        return "scam_pattern"
    return None


def _norm_proposal(raw: dict, conv: dict) -> dict:
    """Coerce whatever the model returned into the shape the guards expect."""
    p = {
        "next_state": str(raw.get("next_state") or conv["state"] or "browsing"),
        "reply": str(raw.get("reply") or "").strip(),
        "cart": [],
        "delivery": dict(conv.get("delivery") or {}),
        "requested_time": raw.get("requested_time") or conv.get("requested_time"),
        "offer_price": raw.get("offer_price"),
        "customer_name": (raw.get("customer_name") or "").strip() or None,
        "reason": str(raw.get("reason") or ""),
        "flag": raw.get("flag"),
    }
    cart_in = raw.get("cart")
    if cart_in is None:
        cart_in = conv.get("cart") or []
    for line in cart_in if isinstance(cart_in, list) else []:
        if not isinstance(line, dict) or not line.get("item_id"):
            continue
        try:
            qty = max(1, int(line.get("qty", 1)))
        except (TypeError, ValueError):
            qty = 1
        add_ons = [a for a in (line.get("add_ons") or []) if isinstance(a, dict) and a.get("name")]
        p["cart"].append({"item_id": str(line["item_id"]), "qty": qty,
                          "unit_price": line.get("unit_price"), "add_ons": add_ons})
    d = raw.get("delivery")
    if isinstance(d, dict):
        for k in ("mode", "area", "address"):
            if d.get(k):
                p["delivery"][k] = d[k]
    if p["next_state"] not in MODEL_STATES:
        p["next_state"] = conv["state"] if conv["state"] in MODEL_STATES else "browsing"
    try:
        p["offer_price"] = int(p["offer_price"]) if p["offer_price"] not in (None, "") else None
    except (TypeError, ValueError):
        p["offer_price"] = None
    return p


# ----------------------------------------------------------------------------
# guards (code, not model)
# ----------------------------------------------------------------------------
def apply_guards(store: Store, conv: dict, proposal: dict, now: datetime | None = None,
                 inbound_text: str = "") -> tuple[dict, list[str]]:
    """Enforce the chef's rules on a proposal. Returns (corrected proposal, reasons)."""
    now = now or now_fn()
    rules = _rules(store)
    p = dict(proposal)
    reasons: list[str] = []
    T = S(rules)
    notes: list[str] = []  # fixed lines (per shop language) appended to the reply when a guard changed something

    # 1. scam / harassment -> blocked, no reply
    hit = _is_scam(inbound_text, rules)
    if hit:
        p.update(next_state="blocked", reply="", cart=conv.get("cart") or [], flag={"kind": "scam", "evidence": hit})
        return p, ["scam"]

    # 2. cart lines: known, available, price >= floor, qty <= remaining
    cart: list[dict] = []
    for line in p.get("cart", []):
        item = store.menu_item(line["item_id"])
        if not item:
            reasons.append("unknown_item")
            continue
        if not item["available_today"]:
            reasons.append("unavailable")
            notes.append(T["unavailable"].format(item=item["name"]))
            continue
        floor = _effective_floor(item, rules)
        price = line.get("unit_price")
        try:
            price = int(price) if price not in (None, "") else int(item["price"])
        except (TypeError, ValueError):
            price = int(item["price"])
        if price < floor:
            reasons.append("floor")
            sweet = ""
            if rules.get("negotiation.allow_free_addon_as_sweetener") and item["add_ons"] \
                    and rules.get("negotiation.style") == "bundle_first":
                sweet = T["sweet"].format(addon=item["add_ons"][0]["name"])
            notes.append(T["floor"].format(item=item["name"], floor=floor, sweet=sweet))
            price = floor
        if price > int(item["price"]):
            price = int(item["price"])
        qty = int(line.get("qty", 1))
        remaining = item["remaining"]
        if qty > remaining:
            reasons.append("capacity")
            if remaining <= 0:
                notes.append(T["full_today"].format(item=item["name"]))
                continue
            notes.append(T["capacity"].format(remaining=remaining, item=item["name"]))
            qty = remaining
        add_ons = []
        for a in line.get("add_ons", []):
            match = next((m for m in item["add_ons"] if m["name"].lower() == str(a["name"]).lower()), None)
            if match:
                try:
                    proposed = int(a.get("price", match["price"]))
                except (TypeError, ValueError):
                    proposed = int(match["price"])
                # a free add-on is allowed only as a negotiation sweetener; never above menu price
                if proposed <= 0 and rules.get("negotiation.allow_free_addon_as_sweetener"):
                    ap = 0
                else:
                    ap = int(match["price"])
                add_ons.append({"name": match["name"], "price": ap})
        cart.append({"item_id": item["id"], "name": item["name"], "qty": qty, "unit_price": price, "add_ons": add_ons})
    p["cart"] = cart

    # 3. delivery area
    delivery = dict(p.get("delivery") or {})
    areas = rules.get("delivery.areas", {})
    if delivery.get("mode") == "delivery" and not areas:
        # this shop does not deliver at all
        reasons.append("area")
        notes.append(T["pickup_only"])
        if rules.get("delivery.pickup_allowed", True):
            delivery = {"mode": "pickup", "area": None, "address": None, "fee": 0}
        else:
            delivery["mode"] = None
    elif delivery.get("mode") == "delivery":
        area = _match_area(delivery.get("area") or delivery.get("address") or "", areas)
        if area:
            delivery["area"], delivery["fee"] = area, int(areas[area])
        elif delivery.get("area") or delivery.get("address"):
            reasons.append("area")
            bad = delivery.get("area") or delivery.get("address")
            if rules.get("delivery.pickup_allowed", True):
                notes.append(T["area_pickup"].format(bad=bad, areas=", ".join(areas)))
                delivery = {"mode": "pickup", "area": None, "address": None, "fee": 0}
            else:
                notes.append(T["area_none"].format(bad=bad, areas=", ".join(areas)))
                delivery["mode"] = None
    elif delivery.get("mode") == "pickup":
        delivery["fee"] = 0
    p["delivery"] = delivery

    # 4. time >= now + prep + buffer, inside kitchen hours
    req = _parse_time(p.get("requested_time"), now, rules)
    if req and cart:
        earliest = now + timedelta(minutes=_prep_minutes(cart, store, rules) + int(rules.get("kitchen.buffer_minutes", 15)))
        earliest += timedelta(minutes=(-earliest.minute) % 5)
        if req < earliest:
            reasons.append("time")
            notes.append(T["time_too_soon"].format(req=_fmt_time(req), earliest=_fmt_time(earliest)))
            req = earliest
        open_h, close_h = _hours(rules)
        if not (open_h <= req.hour < close_h):
            reasons.append("hours")
            nxt = req.replace(hour=open_h, minute=0)
            if req.hour >= close_h:
                nxt += timedelta(days=1)
            notes.append((rules.get("chat.outside_hours_message", "") + " " + T["earliest"].format(t=_fmt_time(nxt))).strip())
            req = nxt
    p["requested_time"] = req.isoformat() if req else None

    # 5. negotiation rounds
    rounds = int(conv.get("rounds") or 0)
    if p.get("offer_price") is not None and p["next_state"] in ("negotiating", "building_cart"):
        rounds += 1
        p["last_offer"] = p["offer_price"]
    p["rounds"] = rounds
    if rounds >= int(rules.get("negotiation.max_rounds", 3)) and p["next_state"] == "negotiating":
        reasons.append("max_rounds")
        notes.append(T["ask_chef_offer"])
        p["next_state"] = "ready_for_chef"

    # 6. ready_for_chef requirements
    if p["next_state"] == "ready_for_chef":
        missing = []
        if not cart:
            missing.append("items")
        if not p["delivery"].get("mode") or (p["delivery"]["mode"] == "delivery" and not p["delivery"].get("area")):
            missing.append("delivery")
        if not p["requested_time"]:
            missing.append("time")
        name = p.get("customer_name") or conv.get("name")
        if not name or name == conv.get("phone"):
            missing.append("name")
        if missing:
            p["next_state"] = "collecting_details" if cart else "building_cart"
            reasons.append("missing:" + ",".join(missing))
            asks = {"items": T["ask_items"], "delivery": T["ask_delivery"], "time": T["ask_time"], "name": T["ask_name"]}
            ask_line = " ".join(asks[m] for m in missing)
            if ask_line.split("?")[0].lower() not in p["reply"].lower():
                notes.append(ask_line)

    if notes:
        p["reply"] = (p["reply"] + "\n" + " ".join(notes)).strip() if p["reply"] else " ".join(notes)
    return p, reasons


# ----------------------------------------------------------------------------
# heuristic fallback (no LLM)
# ----------------------------------------------------------------------------
GENERIC_WORDS = {"chicken", "mutton", "beef", "special", "plate", "regular"}


def _find_items(text: str, store: Store) -> list[dict]:
    """Menu items mentioned in text, best match first (distinctive words outweigh 'chicken')."""
    low = text.lower()
    scored = []
    for item in store.menu_items():
        key = item["id"].split("_")[0]
        score = 2.0 if key in low else 0.0
        for w in item["name"].lower().split():
            if len(w) > 3 and w in low and w != key:
                score += 0.5 if w in GENERIC_WORDS else 1.0
        if score > 0:
            scored.append((score, item))
    scored.sort(key=lambda s: -s[0])
    return [i for _, i in scored]


def _context_item(store: Store, conv: dict) -> dict | None:
    """The item most recently talked about (cart first, then recent messages)."""
    if conv.get("cart"):
        return store.menu_item(conv["cart"][-1]["item_id"])
    for m in reversed(store.messages(conv["id"], limit=6)):
        found = _find_items(m["text"] or "", store)
        if found:
            return found[0]
    return None


def heuristic_turn(store: Store, conv: dict, text: str, rules: dict) -> dict:
    """Deterministic turn used when the LLM is unavailable. Keyword based, Roman Urdu aware."""
    low = text.lower()
    state = conv["state"]
    cart = list(conv.get("cart") or [])
    items = _find_items(text, store)
    nums = [int(n) for n in re.findall(r"(?<![\d.])(\d+)(?!\s*%)", text)]
    time_hit = re.search(r"\b(\d{1,2})(:\d{2})?\s*(am|pm|baje|bje|bajay)\b", low)
    time_nums = {int(time_hit.group(1))} if time_hit else set()
    unit_m = re.search(r"(\d{1,2})\s*(plate|plates|plat|pcs|pc|kg|x|portion|portions|dabba|dabbay)\b", low)
    offer = next((n for n in nums if n >= 100), None)
    if unit_m:
        qty = int(unit_m.group(1))
    else:
        qty = next((n for n in nums if 1 <= n <= 50 and n not in time_nums and n != offer), None)
    sig = _signature(rules)
    T = S(rules)
    areas = rules.get("delivery.areas", {})
    area = _match_area(text, areas)
    wants_delivery = any(k in low for k in ("deliver", "delivery", "bhej", "pohncha", "ghar"))
    wants_pickup = "pickup" in low and not re.search(r"pickup\s+(nahi|nhi|mat)", low)
    p: dict[str, Any] = {"next_state": state if state in MODEL_STATES else "browsing", "cart": cart,
                         "delivery": dict(conv.get("delivery") or {}), "requested_time": conv.get("requested_time"),
                         "offer_price": None, "reason": "heuristic"}

    # details present in this message are captured whatever else it says
    d = dict(p["delivery"])
    if area:
        d.update(mode="delivery", area=area, address=text.strip())
    elif wants_delivery and not wants_pickup:
        d.update(mode="delivery", area=d.get("area"), address=d.get("address") or text.strip())
    elif wants_pickup:
        d.update(mode="pickup", area=None, address=None)
    p["delivery"] = d
    if time_hit:
        p["requested_time"] = time_hit.group(0)
    details_given = bool(area or wants_delivery or wants_pickup or time_hit)

    asks_price = any(k in low for k in ("kitne ki", "kitne ka", "price", "rate", "kitna", "cost", "hai aaj", "available"))
    if items and asks_price and not offer and (qty is None or qty == 1):
        it = items[0]
        if not it["available_today"]:
            p["reply"] = f"{T['unavailable'].format(item=it['name'])} {sig}"
        else:
            p["reply"] = f"{T['item_price'].format(item=it['name'], price=it['price'], prep=it['prep_minutes'])} {sig}"
        p["next_state"] = "asking"
        return p
    if items and any(k in low for k in ("ingredient", "kya hai", "kaise", "spicy", "masala", "allerg")) and not qty:
        it = items[0]
        p["reply"] = f"{T['item_ingredients'].format(item=it['name'], ingredients=', '.join(it['ingredients']) or it['description'])} {sig}"
        p["next_state"] = "asking"
        return p

    # an item (named now, or the one we were just talking about) with a quantity or an order verb
    it = items[0] if items else (_context_item(store, conv) if (qty or offer) else None)
    if it and (qty or offer or details_given or any(k in low for k in ("chahiye", "order", "de do", "bhej", "chahiy"))):
        q = qty or next((c["qty"] for c in cart if c["item_id"] == it["id"]), 1)
        unit_offer = None
        if offer:
            unit_offer = offer // q if q > 1 and offer > it["price"] else offer  # "900 mein 2" = 450 each
        unit_price = unit_offer if unit_offer and unit_offer < it["price"] else it["price"]
        line = {"item_id": it["id"], "qty": q, "unit_price": unit_price, "add_ons": []}
        cart = [c for c in cart if c["item_id"] != it["id"]] + [line]
        p["cart"] = cart
        p["offer_price"] = unit_offer if unit_offer and unit_offer < it["price"] else None
        if p["offer_price"]:
            p["next_state"] = "negotiating"
            p["reply"] = f"{T['price_check'].format(q=q, item=it['name'])} {sig}"
        elif details_given:
            p["next_state"] = "ready_for_chef"
            p["reply"] = T["noted"]
        else:
            p["next_state"] = "collecting_details"
            p["reply"] = f"{T['noted_qty'].format(q=q, item=it['name'], price=it['price'])} {sig}"
        return p

    if cart and details_given:
        p["next_state"] = "ready_for_chef"
        p["reply"] = T["noted"]
        return p
    name_m = re.search(r"(?:naam|name)\s+([A-Za-z]+)", text, re.I)
    if cart and name_m:
        p["customer_name"] = name_m.group(1).title()
        p["next_state"] = "ready_for_chef"
        p["reply"] = T["thanks"].format(name=p["customer_name"])
        return p
    if state in ("collecting_details", "negotiating") and cart and not nums and 0 < len(text.split()) <= 3 \
            and not any(k in low for k in ("theek", "ok", "haan", "nahi")):
        p["customer_name"] = text.strip().title()
        p["next_state"] = "ready_for_chef"
        p["reply"] = T["thanks"].format(name=p["customer_name"])
        return p
    if cart and any(k in low for k in ("theek", "ok", "haan", "done", "chalega")):
        p["next_state"] = "ready_for_chef"
        p["reply"] = T["great"]
        return p
    names = ", ".join(f"{i['name']} (Rs {i['price']})" for i in store.menu_items(available_only=True)[:6])
    greet = rules.get("chat.greeting") or T["default_greeting"]
    opener = greet if state == "new" else T["default_opener"]
    hist = store.customer_history(conv.get("phone", "")) if hasattr(store, "customer_history") else {}
    if state == "new" and hist.get("last"):
        usual = ", ".join(f"{l.get('qty', 1)} x {l.get('name') or l.get('item_id')}" for l in hist["last"]["items"])
        cname = conv.get("name") if conv.get("name") != conv.get("phone") else ""
        p["reply"] = f"{T['welcome_back'].format(name=' ' + cname if cname else '', usual=usual, menu=names)} {sig}"
    else:
        p["reply"] = f"{T['menu_opener'].format(opener=opener, menu=names)} {sig}"
    p["next_state"] = "browsing" if not cart else state
    return p


# ----------------------------------------------------------------------------
# main entry points
# ----------------------------------------------------------------------------
def _system_prompt() -> str:
    try:
        return PROMPT_PATH.read_text(encoding="utf-8")
    except OSError:
        return ("You are a home chef's assistant. Return strict JSON with keys next_state, reply, cart, "
                "delivery, requested_time, offer_price, customer_name, reason.")


def _payload(store: Store, conv: dict, text: str, rules: dict, now: datetime) -> dict:
    menu = [{"item_id": i["id"], "name": i["name"], "price": i["price"], "floor_price": _effective_floor(i, rules),
             "prep_minutes": i["prep_minutes"], "remaining_today": i["remaining"], "available_today": i["available_today"],
             "ingredients": i["ingredients"], "allergens": i["allergens"], "add_ons": i["add_ons"],
             "portions": i["portions"], "description": i["description"]} for i in store.menu_items()]
    history = [{"from": "customer" if m["direction"] == "in" else "agent", "text": m["text"]}
               for m in store.messages(conv["id"], limit=10)]
    return {"now": now.isoformat(timespec="minutes"), "state": conv["state"], "rounds": conv.get("rounds", 0),
            "customer_name": None if conv.get("name") == conv.get("phone") else conv.get("name"),
            "cart": conv.get("cart") or [], "delivery": conv.get("delivery") or {},
            "requested_time": conv.get("requested_time"),
            "customer_history": store.customer_history(conv.get("phone", "")) if hasattr(store, "customer_history") else {},
            "rules": {k: v for k, v in rules.items() if not k.startswith("safety.")},
            "menu": menu, "history": history, "customer_message": text}


def handle_inbound(store: Store, phone: str, name: str | None, text: str, channel: str = "sim") -> dict:
    now = now_fn()
    rules = _rules(store)
    text = (text or "").strip()
    conv = store.get_or_create_conversation(phone, name, channel)
    cid = conv["id"]
    store.add_message(cid, "in", text, state_after=conv["state"], source=channel)
    result = {"reply": "", "state": conv["state"], "conversation_id": cid, "reason": "", "order_id": None,
              "guards": [], "source": "rule"}

    if conv.get("agent_paused"):
        # the chef has taken over this chat: store the message, reply nothing, let the chef answer
        store.audit("customer_agent", "paused", "conversation", cid, "chef has taken over; no auto reply")
        result.update(reason="chef has taken over this chat", source="paused")
        return result
    if conv["state"] == "awaiting_chef":
        hold = S(rules)["hold"]
        result.update(reply=hold, reason="order with chef")
        store.add_message(cid, "out", hold, state_after="awaiting_chef", reason="hold", source="rule")
        return result
    if not text:
        reply = f"{S(rules)['empty_prompt']} {_signature(rules)}"
        store.add_message(cid, "out", reply, state_after=conv["state"], reason="empty", source="rule")
        result.update(reply=reply, reason="empty message")
        return result

    # scam check before spending an LLM call
    if _is_scam(text, rules):
        store.update_conversation(cid, state="blocked")
        store.add_flag(cid, "scam", {"text": text[:200]})
        store.audit("guard", "block", "conversation", cid, "scam pattern")
        store.add_message(cid, "out", "", state_after="blocked", reason="scam", source="guard")
        result.update(state="blocked", reason="scam pattern blocked; flagged for chef", guards=["scam"], source="guard")
        return result

    # model proposes
    try:
        raw = agents.llm_json(_system_prompt(), json.dumps(_payload(store, conv, text, rules, now), ensure_ascii=False))
        source = "llm"
    except Exception as exc:  # noqa: BLE001 - fall back, never die
        raw = heuristic_turn(store, conv, text, rules)
        source = f"fallback ({agents._short_err(exc)})"
    proposal = _norm_proposal(raw, conv)

    # code decides
    p, guards = apply_guards(store, conv, proposal, now, inbound_text=text)
    if p.get("customer_name"):
        store.set_customer_name(conv["customer_id"], p["customer_name"])
        conv["name"] = p["customer_name"]
    agreed, floor = _cart_totals(p["cart"], p["delivery"], store, rules)
    new_state = p["next_state"]
    reply = p["reply"] or f"{S(rules)['fallback_prompt']} {_signature(rules)}"
    reason = p.get("reason") or ""
    if guards:
        reason = (reason + " | guards: " + ", ".join(guards)).strip(" |")

    order_id = None
    if new_state == "ready_for_chef":
        order_id = store.create_order(cid, conv["customer_id"], p["cart"], agreed, floor)
        for line in p["cart"]:
            store.adjust_sold(line["item_id"], line["qty"])
        new_state = "awaiting_chef"
        reply = S(rules)["handoff"]
        if guards and "\n" in (p.get("reply") or ""):
            # keep what the guards changed (pickup only, floor, capacity...) in front of the handoff line
            reply = p["reply"].split("\n", 1)[1].strip() + " " + reply
        store.audit("customer_agent", "handoff", "order", order_id, f"total {agreed} (floor {floor}); {reason}")

    store.update_conversation(cid, state=new_state, cart=p["cart"], delivery=p["delivery"],
                              requested_time=p["requested_time"], agreed_total=agreed, floor_total=floor,
                              rounds=p.get("rounds", conv.get("rounds", 0)), last_offer=p.get("last_offer", conv.get("last_offer")))
    store.add_message(cid, "out", reply, state_after=new_state, reason=reason, source=source)
    store.audit("customer_agent", "reply", "conversation", cid, f"{conv['state']} -> {new_state}; {source}; {reason}")
    if guards:
        store.audit("guard", "enforce", "conversation", cid, ", ".join(guards))

    if channel == "whatsapp":
        _send_whatsapp(phone, reply)
    result.update(reply=reply, state=new_state, reason=reason, order_id=order_id, guards=guards, source=source)
    return result


def chef_decide(store: Store, order_id: int, decision: str, eta_minutes: int | None = None, note: str = "") -> dict:
    order = store.order(order_id)
    if not order:
        raise ValueError(f"order {order_id} not found")
    rules = _rules(store)
    sig = _signature(rules)
    T = S(rules)
    conv = store.conversation(order["conversation_id"])
    now = now_fn()
    items = ", ".join(f"{l['qty']} x {l.get('name') or l['item_id']}" for l in order["items"])
    if decision == "confirm":
        eta = int(eta_minutes or 45)
        ready = now + timedelta(minutes=eta)
        store.update_order(order_id, status="confirmed", eta_minutes=eta, ready_at=ready.strftime("%Y-%m-%d %H:%M"),
                           decided_at=now.isoformat(timespec="seconds"), decision_note=note)
        store.update_conversation(conv["id"], state="confirmed", chef_note=note)
        msg = (T["confirm"].format(items=items, total=order["total"], eta=eta, time=_fmt_time(ready), note=note)
               + f" {sig}").replace("  ", " ").strip()
        state = "confirmed"
    elif decision == "counter":
        store.update_order(order_id, status="countered", decided_at=now.isoformat(), decision_note=note)
        store.update_conversation(conv["id"], state="negotiating", rounds=0, chef_note=note)
        for l in order["items"]:
            store.adjust_sold(l["item_id"], -int(l["qty"]))
        msg = f"{T['counter'].format(note=note or T['counter_default_note'])} {sig}"
        state = "negotiating"
    elif decision == "reject":
        store.update_order(order_id, status="rejected", decided_at=now.isoformat(), decision_note=note)
        store.update_conversation(conv["id"], state="rejected", chef_note=note)
        for l in order["items"]:
            store.adjust_sold(l["item_id"], -int(l["qty"]))
        msg = f"{T['reject'].format(note=note)} {sig}".replace("  ", " ")
        state = "rejected"
    else:
        raise ValueError("decision must be confirm, counter or reject")
    store.add_message(conv["id"], "out", msg, state_after=state, reason=f"chef {decision}", source="chef")
    store.audit("chef", decision, "order", order_id, note or f"eta {eta_minutes}")
    if conv.get("channel") == "whatsapp":
        _send_whatsapp(conv["phone"], msg)
    return {"customer_message": msg, "state": state}


def chef_send(store: Store, conversation_id: int, text: str) -> dict:
    """The chef types a message personally (while the agent is paused or any time)."""
    conv = store.conversation(conversation_id)
    if not conv:
        raise ValueError(f"conversation {conversation_id} not found")
    text = (text or "").strip()
    if not text:
        return {"sent": False}
    store.add_message(conversation_id, "out", text, state_after=conv["state"], reason="chef typed", source="chef")
    store.audit("chef", "reply", "conversation", conversation_id, text[:80])
    if conv.get("channel") == "whatsapp":
        _send_whatsapp(conv["phone"], text)
    return {"sent": True, "state": conv["state"]}


def _send_whatsapp(phone: str, text: str) -> None:
    try:
        import outbound  # provided by the Twilio brief; optional
        if text:
            outbound.send(phone, text)
    except Exception:  # noqa: BLE001 - channel errors never break the agent
        pass


def summarize_for_chef(conv: dict) -> str:
    items = ", ".join(f"{l['qty']}x {l.get('name') or l['item_id']}" for l in conv.get("cart") or [])
    d = conv.get("delivery") or {}
    where = d.get("area") or ("pickup" if d.get("mode") == "pickup" else "?")
    return f"{conv.get('name') or conv.get('phone')}: {items or 'no items'} · {where} · {_fmt_time(_parse_time(conv.get('requested_time'), now_fn(), {}))}"
