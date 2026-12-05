"""Menu & rules editor (T1). Validation is pure so it can be unit-tested without Streamlit."""
from __future__ import annotations

import json
import re
from typing import Any

ITEM_COLS = ["name", "price", "floor_price", "prep_minutes", "daily_capacity", "available_today", "description"]
STYLES = ["bundle_first", "flexible", "firm"]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_") or "item"


def _int(v: Any) -> int | None:
    try:
        if v is None or v == "":
            return None
        return int(float(v))
    except (TypeError, ValueError):
        return None


def validate_items(rows: list[dict]) -> list[str]:
    """Return human-readable problems; empty list means save is allowed."""
    errs: list[str] = []
    seen: set[str] = set()
    for i, r in enumerate(rows, start=1):
        name = str(r.get("name") or "").strip()
        label = name or f"row {i}"
        if not name:
            errs.append(f"row {i}: name is required")
        key = slug(name)
        if name and key in seen:
            errs.append(f"{label}: duplicate item")
        seen.add(key)
        price, floor = _int(r.get("price")), _int(r.get("floor_price"))
        prep, cap = _int(r.get("prep_minutes")), _int(r.get("daily_capacity"))
        if price is None or price <= 0:
            errs.append(f"{label}: price must be a positive number")
        if floor is None or floor <= 0:
            errs.append(f"{label}: floor price must be a positive number")
        elif price is not None and floor > price:
            errs.append(f"{label}: floor Rs {floor} is above price Rs {price}")
        if prep is None or prep <= 0:
            errs.append(f"{label}: prep minutes must be above 0")
        if cap is None or cap < 0:
            errs.append(f"{label}: daily capacity cannot be negative")
    return errs


def validate_rules(r: dict) -> list[str]:
    errs: list[str] = []
    if r.get("negotiation.style") not in STYLES:
        errs.append("negotiation style must be bundle_first, flexible or firm")
    pct = _int(r.get("negotiation.max_discount_pct"))
    if pct is None or not 0 <= pct <= 50:
        errs.append("max discount must be between 0 and 50 percent")
    rounds = _int(r.get("negotiation.max_rounds"))
    if rounds is None or not 1 <= rounds <= 10:
        errs.append("max rounds must be between 1 and 10")
    buf = _int(r.get("kitchen.buffer_minutes"))
    if buf is None or not 0 <= buf <= 180:
        errs.append("buffer minutes must be between 0 and 180")
    par = _int(r.get("kitchen.max_parallel_orders"))
    if par is None or par < 1:
        errs.append("max parallel orders must be at least 1")
    hours = str(r.get("kitchen.hours") or "")
    m = re.fullmatch(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})", hours.strip())
    if not m or not (0 <= int(m.group(1)) < 24 and 0 <= int(m.group(3)) <= 24) or int(m.group(1)) >= int(m.group(3)):
        errs.append("kitchen hours must look like 11:00-22:00 with opening before closing")
    areas = r.get("delivery.areas")
    if isinstance(areas, str):
        try:
            areas = json.loads(areas)
        except json.JSONDecodeError:
            areas = None
    if not isinstance(areas, dict) or not areas or any(_int(v) is None or _int(v) < 0 for v in areas.values()):
        errs.append('delivery areas must be JSON like {"Gulshan": 150, "DHA": 250} with non-negative fees')
    if not str(r.get("chat.signature") or "").strip():
        errs.append("signature cannot be empty")
    return errs


def validate_addons(rows: list[dict]) -> list[str]:
    errs = []
    seen = set()
    for r in rows:
        name = str(r.get("name") or "").strip()
        if not name:
            errs.append("add-on name is required")
            continue
        if name.lower() in seen:
            errs.append(f"duplicate add-on {name}")
        seen.add(name.lower())
        p = _int(r.get("price"))
        if p is None or p < 0:
            errs.append(f"{name}: price must be 0 or more")
    return errs


def split_list(text: str) -> list[str]:
    return [t.strip() for t in re.split(r"[,\n،]", text or "") if t.strip()]


def save_item_details(store, item_id: str, ingredients: list[str], allergens: list[str],
                      add_ons: list[dict], portions: list[str]) -> None:
    item = store.menu_item(item_id)
    if not item:
        raise ValueError(f"unknown item {item_id}")
    item.update(ingredients=ingredients, allergens=allergens,
                add_ons=[{"name": str(a["name"]).strip(), "price": int(a["price"])} for a in add_ons], portions=portions)
    store.upsert_menu_item(item)
    store.audit("chef", "edit_item", "menu_item", 0, f"{item_id}: {len(add_ons)} add-ons, {len(ingredients)} ingredients")


def parse_areas(v: Any) -> dict:
    if isinstance(v, dict):
        return {str(k): int(x) for k, x in v.items()}
    return {str(k): int(x) for k, x in json.loads(v).items()}


def rows_from_items(items: list[dict]) -> list[dict]:
    return [{"name": i["name"], "price": int(i["price"]), "floor_price": int(i["floor_price"]),
             "prep_minutes": int(i["prep_minutes"]), "daily_capacity": int(i["daily_capacity"]),
             "available_today": bool(i.get("available_today", True)), "description": i.get("description") or ""}
            for i in items]


def save_items(store, rows: list[dict], existing: list[dict]) -> tuple[int, int]:
    """Upsert edited rows, keeping ingredients/add-ons/portions of existing items. Returns (saved, removed)."""
    by_id = {i["id"]: i for i in existing}
    keep: set[str] = set()
    for r in rows:
        iid = slug(r["name"])
        for old_id, old in by_id.items():  # an existing item renamed keeps its id
            if slug(old["name"]) == iid:
                iid = old_id
                break
        old = by_id.get(iid, {})
        store.upsert_menu_item({
            "id": iid, "name": str(r["name"]).strip(), "description": r.get("description") or "",
            "price": int(r["price"]), "floor_price": int(r["floor_price"]), "prep_minutes": int(r["prep_minutes"]),
            "daily_capacity": int(r["daily_capacity"]), "available_today": bool(r.get("available_today", True)),
            "ingredients": old.get("ingredients", []), "allergens": old.get("allergens", []),
            "add_ons": old.get("add_ons", []), "portions": old.get("portions", []),
            "sold_today": old.get("sold_today", 0)})
        keep.add(iid)
    removed = 0
    for iid in by_id:
        if iid not in keep:
            store.x("DELETE FROM menu_items WHERE id=?", (iid,))
            removed += 1
    store.audit("chef", "edit_menu", "menu", 0, f"{len(keep)} items saved, {removed} removed")
    return len(keep), removed


def save_rules(store, r: dict) -> None:
    r = dict(r)
    r["delivery.areas"] = parse_areas(r["delivery.areas"])
    for k in ("negotiation.max_discount_pct", "negotiation.max_rounds", "kitchen.buffer_minutes", "kitchen.max_parallel_orders"):
        r[k] = int(r[k])
    for k, v in r.items():
        store.set_rule(k, v)
    store.audit("chef", "edit_rules", "rules", 0, ", ".join(f"{k}={v}" for k, v in r.items() if k != "delivery.areas"))


# ---- Streamlit UI -------------------------------------------------------------------
def render_editor(store) -> None:
    import streamlit as st

    with st.expander("✏️ Edit menu (prices, floors, prep, capacity)", expanded=False):
        items = store.menu_items()
        edited = st.data_editor(
            rows_from_items(items), num_rows="dynamic", use_container_width=True, hide_index=True, key="menu_editor",
            column_config={
                "name": st.column_config.TextColumn("Item", required=True),
                "price": st.column_config.NumberColumn("Price Rs", min_value=0, step=10),
                "floor_price": st.column_config.NumberColumn("Floor Rs", min_value=0, step=10,
                                                             help="The agent never agrees below this"),
                "prep_minutes": st.column_config.NumberColumn("Prep min", min_value=1, step=5),
                "daily_capacity": st.column_config.NumberColumn("Capacity", min_value=0, step=1),
                "available_today": st.column_config.CheckboxColumn("Today?"),
                "description": st.column_config.TextColumn("Description"),
            })
        rows = [dict(r) for r in edited] if isinstance(edited, list) else edited.to_dict("records")
        errs = validate_items(rows)
        if errs:
            for e in errs:
                st.error(e)
        c1, c2 = st.columns([1, 3])
        if c1.button("Save menu", type="primary", disabled=bool(errs), key="save_menu"):
            saved, removed = save_items(store, rows, items)
            st.toast(f"Menu saved: {saved} items" + (f", {removed} removed" if removed else ""))
            st.rerun()
        c2.caption("Add a row for a new item. Ingredients and add-ons of existing items are kept.")

    with st.expander("🧂 Item details (add-ons, ingredients, allergens, portions)", expanded=False):
        items = store.menu_items()
        if items:
            names = {i["name"]: i["id"] for i in items}
            pick = st.selectbox("Item", list(names), key="detail_pick")
            item = store.menu_item(names[pick])
            a, b = st.columns(2)
            ingredients = a.text_area("Ingredients (comma separated)", ", ".join(item.get("ingredients") or []),
                                      key=f"ing_{item['id']}", height=70)
            allergens = b.text_area("Allergens (comma separated)", ", ".join(item.get("allergens") or []),
                                    key=f"all_{item['id']}", height=70)
            portions = st.text_input("Portions (comma separated)", ", ".join(item.get("portions") or []),
                                     key=f"por_{item['id']}")
            st.caption("Add-ons the agent may offer (price 0 = free; the agent can give the first one as a sweetener)")
            addon_rows = st.data_editor(
                [{"name": x.get("name", ""), "price": int(x.get("price", 0) or 0)} for x in (item.get("add_ons") or [])]
                or [{"name": "", "price": 0}],
                num_rows="dynamic", hide_index=True, use_container_width=True, key=f"addons_{item['id']}",
                column_config={"name": st.column_config.TextColumn("Add-on", required=True),
                               "price": st.column_config.NumberColumn("Price Rs", min_value=0, step=10)})
            addons = [dict(r) for r in addon_rows] if isinstance(addon_rows, list) else addon_rows.to_dict("records")
            addons = [r for r in addons if str(r.get("name") or "").strip()]
            errs = validate_addons(addons)
            for e in errs:
                st.error(e)
            if st.button("Save item details", type="primary", disabled=bool(errs), key="save_details"):
                save_item_details(store, item["id"], split_list(ingredients), split_list(allergens), addons, split_list(portions))
                st.toast(f"{item['name']} updated")
                st.rerun()

    with st.expander("🏠 Shop profile & greeting", expanded=False):
        cur = store.all_rules()
        with st.form("profile_form", border=False):
            a, b = st.columns(2)
            shop = a.text_input("Shop name", str(cur.get("shop.name", "")))
            sig = b.text_input("Signature (end of every message)", str(cur.get("chat.signature", "")))
            greeting = st.text_area("Greeting for a new customer", str(cur.get("chat.greeting", "")), height=70)
            c, d = st.columns(2)
            tone = c.selectbox("Tone", ["warm", "professional", "playful"],
                               index=["warm", "professional", "playful"].index(cur.get("chat.tone", "warm"))
                               if cur.get("chat.tone") in ("warm", "professional", "playful") else 0)
            lang = d.selectbox("Language", ["roman_urdu", "english", "mixed"],
                               index=["roman_urdu", "english", "mixed"].index(cur.get("chat.language", "roman_urdu"))
                               if cur.get("chat.language") in ("roman_urdu", "english", "mixed") else 0)
            outside = st.text_input("Message outside kitchen hours", str(cur.get("chat.outside_hours_message", "")))
            tpls = st.text_area("Quick replies (one per line, sent with one tap from an order)",
                                "\n".join(cur.get("chat.templates") or []), height=90)
            ok = st.form_submit_button("Save profile", type="primary")
        if ok:
            if not shop.strip() or not sig.strip() or not greeting.strip():
                st.error("Shop name, signature and greeting cannot be empty")
            else:
                for k, v in {"shop.name": shop.strip(), "chat.signature": sig.strip(), "chat.greeting": greeting.strip(),
                             "chat.tone": tone, "chat.language": lang, "chat.outside_hours_message": outside.strip(),
                             "chat.templates": [t.strip() for t in tpls.splitlines() if t.strip()]}.items():
                    store.set_rule(k, v)
                store.audit("chef", "edit_profile", "rules", 0, f"shop={shop.strip()} tone={tone} lang={lang}")
                st.toast("Profile saved")
                st.rerun()

    with st.expander("⚙️ Edit rules (negotiation, delivery, hours)", expanded=False):
        cur = store.all_rules()
        with st.form("rules_form", border=False):
            a, b, c = st.columns(3)
            style = a.selectbox("Negotiation style", STYLES, index=STYLES.index(cur.get("negotiation.style", "bundle_first"))
                                if cur.get("negotiation.style") in STYLES else 0,
                                help="bundle_first: offer a free add-on before dropping price")
            pct = b.number_input("Max discount %", 0, 50, int(cur.get("negotiation.max_discount_pct", 10)))
            rounds = c.number_input("Max negotiation rounds", 1, 10, int(cur.get("negotiation.max_rounds", 3)))
            sweet = a.checkbox("Free add-on allowed as sweetener", bool(cur.get("negotiation.allow_free_addon_as_sweetener", True)))
            hours = b.text_input("Kitchen hours", str(cur.get("kitchen.hours", "11:00-22:00")))
            buf = c.number_input("Buffer minutes", 0, 180, int(cur.get("kitchen.buffer_minutes", 15)))
            par = a.number_input("Max parallel orders", 1, 50, int(cur.get("kitchen.max_parallel_orders", 4)))
            pickup = b.checkbox("Pickup allowed", bool(cur.get("delivery.pickup_allowed", True)))
            sig = str(cur.get("chat.signature", "")) or "-"
            areas = st.text_area("Delivery areas and fees (JSON)", json.dumps(cur.get("delivery.areas", {}), ensure_ascii=False),
                                 height=70)
            submitted = st.form_submit_button("Save rules", type="primary")
        if submitted:
            new = {"negotiation.style": style, "negotiation.max_discount_pct": pct, "negotiation.max_rounds": rounds,
                   "negotiation.allow_free_addon_as_sweetener": sweet, "kitchen.hours": hours.strip(),
                   "kitchen.buffer_minutes": buf, "kitchen.max_parallel_orders": par, "delivery.pickup_allowed": pickup,
                   "chat.signature": sig, "delivery.areas": areas}
            errs = validate_rules(new)
            if errs:
                for e in errs:
                    st.error(e)
            else:
                save_rules(store, new)
                st.toast("Rules saved. The agent uses them on the next message.")
                st.rerun()
