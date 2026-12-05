"""Orders board: four columns of cards plus the drawer with Confirm / Counter / Reject."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import streamlit as st

from ui.styles import avatar, bubbles_html, chip, esc, state_chip
from ui.styles import pretty_state as styles_pretty

NEGOTIATING_STATES = ("browsing", "asking", "building_cart", "negotiating", "collecting_details")
LOST_STATES = ("rejected", "blocked")


# ---- tolerant row access -------------------------------------------------
def _json(v: Any, default: Any) -> Any:
    if v is None or v == "":
        return default
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return default
    return v


def _get(row: dict, *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in row and row[k] is not None:
            return row[k]
    return default


def cart_of(row: dict) -> list[dict]:
    return _json(_get(row, "items", "cart_json", "items_json", "cart"), []) or []


def delivery_of(row: dict) -> dict:
    return _json(_get(row, "delivery_json", "delivery"), {}) or {}


def elapsed_min(row: dict) -> int:
    ts = _get(row, "updated_at", "created_at")
    if not ts:
        return 0
    try:
        dt = datetime.fromisoformat(str(ts).replace(" ", "T").split("+")[0])
    except Exception:
        return 0
    return max(0, int((datetime.now() - dt).total_seconds() // 60))


def fmt_time(value: Any) -> str:
    """ISO '2026-12-05T20:00:00' -> '8:00 PM'; 'HH:MM' -> '8:00 PM'; else as-is."""
    if not value:
        return ""
    raw = str(value).strip()
    for parse in (lambda v: datetime.fromisoformat(v.replace(" ", "T").split("+")[0]),
                  lambda v: datetime.strptime(v, "%H:%M")):
        try:
            dt = parse(raw)
            return f"{dt.hour % 12 or 12}:{dt.minute:02d} {'PM' if dt.hour >= 12 else 'AM'}"
        except Exception:
            continue
    return raw


def hhmm(value: Any) -> str:
    """'YYYY-MM-DD HH:MM[:SS]' or ISO -> 'HH:MM'; else as-is."""
    if not value:
        return "?"
    raw = str(value).strip().replace("T", " ")
    if len(raw) >= 16 and raw[4] == "-" and raw[10] == " ":
        return raw[11:16]
    return raw


def cart_totals(store, cart: list[dict], fee: int = 0) -> tuple[int, int]:
    total = fee
    floor = fee
    for c in cart:
        qty = int(c.get("qty", 1) or 1)
        unit = int(c.get("unit_price", 0) or 0)
        addons = sum(int(a.get("price", 0) or 0) for a in (c.get("add_ons") or []))
        total += qty * unit + addons
        item = store.menu_item(c.get("item_id")) if c.get("item_id") else None
        floor += qty * int((item or {}).get("floor_price", unit) or unit) + addons
    return total, floor


def items_line(cart: list[dict]) -> str:
    if not cart:
        return "no items yet"
    bits = []
    for c in cart:
        s = f"{c.get('name', c.get('item_id', '?'))} × {c.get('qty', 1)}"
        adds = [a.get("name") for a in (c.get("add_ons") or []) if a.get("name")]
        if adds:
            s += f" (+{', '.join(adds)})"
        bits.append(s)
    return " · ".join(bits)


def margin_chip(total: int, floor: int) -> str:
    if total > floor:
        return chip(f"+Rs {total - floor} over floor", "green")
    if total == floor:
        return chip("at floor", "amber")
    return chip(f"Rs {floor - total} under floor", "red")


def customer_of(store, row: dict) -> tuple[str, str]:
    name = _get(row, "customer_name", "name")
    phone = _get(row, "phone")
    if (not name or not phone) and row.get("conversation_id") is not None:
        try:
            conv = store.conversation(row["conversation_id"])
            name = name or conv.get("name")
            phone = phone or conv.get("phone")
        except Exception:
            pass
    if name and phone and str(name) == str(phone):
        name = None
    return name or "Customer", phone or ""


def last_message(store, conv_id: int | None, row: dict) -> str:
    if row.get("last_text"):
        return str(row["last_text"])
    if conv_id is None:
        return ""
    try:
        msgs = store.messages(conv_id, limit=1)
        return msgs[-1]["text"] if msgs else ""
    except Exception:
        return ""


# ---- card ------------------------------------------------------------------
def render_card(store, kind: str, row: dict, key: str, await_: bool = False) -> None:
    """kind: 'order' or 'conv'. Renders the HTML card and an Open button."""
    name, phone = customer_of(store, row)
    cart = cart_of(row)
    delivery = delivery_of(row)
    conv_id = row.get("conversation_id") if kind == "order" else row.get("id")
    requested_time = row.get("requested_time")
    if kind == "order" and conv_id is not None and (not delivery or not requested_time):
        try:
            conv = store.conversation(conv_id) or {}
            delivery = delivery or delivery_of(conv)
            requested_time = requested_time or conv.get("requested_time")
        except Exception:
            pass
    fee = int(delivery.get("fee", 0) or 0)
    if kind == "order":
        total = int(_get(row, "total", default=0) or 0)
        floor = int(_get(row, "floor_total", default=total) or total)
    else:
        total, floor = cart_totals(store, cart, fee)
    where = (delivery.get("mode") or "—").title()
    if delivery.get("area"):
        where += f" · {delivery['area']}"
    shown_time = fmt_time(requested_time or delivery.get("time"))
    if shown_time:
        where += f" · {shown_time}"
    status_bits = ""
    if kind == "order":
        status = row.get("status", "")
        status_bits = state_chip(status)
        if status == "confirmed":
            status_bits += chip(f"ETA {row.get('eta_minutes', '?')} min · ready {hhmm(row.get('ready_at'))}", "green")
    else:
        status_bits = state_chip(row.get("state", ""))
    tail = last_message(store, conv_id, row)
    if kind == "conv" and row.get("agent_paused"):
        status_bits += chip("you are replying", "amber")
    pulse = '<span class="dk-pulse"></span>' if await_ else ""
    html = (
        f'<div class="dk-card {"await" if await_ else ""}">'
        f'<div class="head">{avatar(name)}<div><div class="name">{pulse}{esc(name)}</div><div class="phone">{esc(phone)}</div></div>'
        f'<div class="price"><div class="v">Rs {total}</div><div class="f">floor Rs {floor}</div></div></div>'
        f'<div class="items">{esc(items_line(cart))}</div>'
        f'<div class="chips">{margin_chip(total, floor) if cart else ""}{status_bits}</div>'
        f'<div class="meta"><span>{esc(where)}</span><span>{elapsed_min(row)} min ago</span></div>'
        f'<div class="last">{esc(tail[:90])}</div></div>'
    )
    st.markdown(html, unsafe_allow_html=True)
    if st.button("Open", key=f"open_{key}", use_container_width=True):
        st.session_state.selected = {"kind": kind, "id": row["id"]}
        st.session_state.pop("last_result", None)
        st.rerun()


COL_COLORS = {"Negotiating": "#1f4f8a", "Awaiting you": "#F0A634", "Confirmed": "#2b8a3e", "Rejected / Lost": "#9b2a1f"}


def _colhead(title: str, n: int, await_: bool = False) -> None:
    st.markdown(f'<div class="dk-colhead {"await" if await_ else ""}" style="--c:{COL_COLORS.get(title, "#9fb3b4")}">'
                f'<span>{esc(title)}</span><span class="dk-badge">{n}</span></div>', unsafe_allow_html=True)


def _empty(text: str) -> None:
    st.markdown(f'<div class="dk-empty">{esc(text)}</div>', unsafe_allow_html=True)


def collect_columns(store) -> dict[str, list[tuple[str, dict]]]:
    convs = store.conversations()
    orders = store.orders()
    neg = [("conv", c) for c in convs if c.get("state") in NEGOTIATING_STATES]
    neg += [("order", o) for o in orders if o.get("status") == "countered"]
    awaiting = [("order", o) for o in orders if o.get("status") == "awaiting_chef"]
    confirmed = [("order", o) for o in orders if o.get("status") in ("confirmed", "delivered")]
    lost = [("order", o) for o in orders if o.get("status") == "rejected"]
    lost += [("conv", c) for c in convs if c.get("state") == "blocked"]
    return {"neg": neg, "await": awaiting, "confirmed": confirmed, "lost": lost}


def render_board(store) -> None:
    cols = collect_columns(store)
    c1, c2, c3, c4 = st.columns(4)
    spec = [
        (c1, "Negotiating", cols["neg"], False, "No live chats. Try the Live chat tab."),
        (c2, "Awaiting you", cols["await"], True, "Nothing waiting. Enjoy the chai."),
        (c3, "Confirmed", cols["confirmed"], False, "No confirmed orders yet."),
        (c4, "Rejected / Lost", cols["lost"], False, "Nothing lost today."),
    ]
    for col, title, rows, await_, empty in spec:
        with col:
            _colhead(title, len(rows), await_)
            if not rows:
                _empty(empty)
            for kind, row in rows:
                render_card(store, kind, row, key=f"{title[:3]}_{kind}_{row['id']}", await_=await_)


# ---- drawer ----------------------------------------------------------------
def render_drawer(store, agent) -> None:
    sel = st.session_state.get("selected")
    if not sel:
        return
    try:
        row = store.order(sel["id"]) if sel["kind"] == "order" else store.conversation(sel["id"])
    except Exception:
        st.session_state.pop("selected", None)
        return
    name, phone = customer_of(store, row)
    conv_id = row.get("conversation_id") if sel["kind"] == "order" else row.get("id")
    head, close = st.columns([6, 1])
    status = row.get("status") if sel["kind"] == "order" else row.get("state")
    head.markdown(f'<div class="dk-drawer"><div class="hd">{avatar(name, 44)}<div><div class="n">{esc(name)}</div>'
                  f'<div class="p">{esc(phone)} · {state_chip(status)}</div></div></div></div>',
                  unsafe_allow_html=True)
    if close.button("✕", key="drawer_close"):
        st.session_state.pop("selected", None)
        st.session_state.pop("last_result", None)
        st.rerun()

    res = st.session_state.get("last_result")
    if res and res.get("key") == f"{sel['kind']}:{sel['id']}":
        st.markdown(f'<div class="dk-msgbox">📲 Customer gets: “{esc(res["msg"])}”</div>', unsafe_allow_html=True)

    cart = cart_of(row)
    if cart:
        delivery = delivery_of(row)
        if not delivery and conv_id is not None:
            delivery = delivery_of(store.conversation(conv_id) or {})
        fee = int(delivery.get("fee", 0) or 0)
        if sel["kind"] == "order":
            total, floor = int(row.get("total", 0) or 0), int(row.get("floor_total", 0) or 0)
        else:
            total, floor = cart_totals(store, cart, fee)
        rows_html = "".join(
            f'<tr><td>{esc(c.get("name", c.get("item_id")))}'
            + (f'<div style="font-size:11px;color:#8a9a9b">+ {esc(", ".join(a.get("name", "") for a in c.get("add_ons") or []))}</div>'
               if c.get("add_ons") else "")
            + f'</td><td class="r">{c.get("qty", 1)}</td><td class="r">{c.get("unit_price", 0)}</td>'
            f'<td class="r">{int(c.get("qty", 1) or 1) * int(c.get("unit_price", 0) or 0)}</td></tr>' for c in cart)
        if fee:
            rows_html += f'<tr><td>Delivery · {esc(delivery.get("area") or "")}</td><td></td><td></td><td class="r">{fee}</td></tr>'
        req = fmt_time(row.get("requested_time") or (store.conversation(conv_id) or {}).get("requested_time") if conv_id else "")
        st.markdown(
            f'<table class="dk-cart"><tr><th>Item</th><th class="r">Qty</th><th class="r">Unit</th><th class="r">Rs</th></tr>{rows_html}</table>'
            f'<div class="dk-total"><div>{margin_chip(total, floor)} '
            f'<span style="font-size:12px;color:#6b7c7d">{esc((delivery.get("mode") or "").title())}'
            f'{" · " + esc(req) if req else ""}</span></div><div class="v">Rs {total}</div></div>',
            unsafe_allow_html=True)

    if sel["kind"] == "order":
        st.markdown(timeline_html(row), unsafe_allow_html=True)
    if sel["kind"] == "order" and row.get("status") == "awaiting_chef":
        st.markdown('<div class="dk-h">Your call</div>', unsafe_allow_html=True)
        t_confirm, t_counter, t_reject = st.tabs(["Confirm", "Counter", "Reject"])
        with t_confirm:
            eta = st.number_input("ETA minutes", min_value=5, max_value=240, value=45, step=5, key="eta_in")
            if st.button("Confirm order", type="primary", key="btn_confirm", use_container_width=True):
                _decide(store, agent, sel, "confirm", eta_minutes=int(eta))
        with t_counter:
            note = st.text_input("New price or time", key="counter_note",
                                 placeholder="e.g. Rs 1200 total, or 9 baje")
            if st.button("Send counter", key="btn_counter", use_container_width=True):
                _decide(store, agent, sel, "counter", note=note)
        with t_reject:
            note = st.text_input("Reason (relayed politely)", key="reject_note", placeholder="e.g. chicken khatam")
            if st.button("Reject", key="btn_reject", use_container_width=True):
                _decide(store, agent, sel, "reject", note=note)
    elif sel["kind"] == "order" and row.get("status") == "confirmed":
        st.info(f"Confirmed · ETA {row.get('eta_minutes')} min, ready at {hhmm(row.get('ready_at'))}")
        if hasattr(store, "mark_delivered") and st.button("✅ Mark delivered", key="btn_delivered", use_container_width=True):
            store.mark_delivered(sel["id"])
            st.session_state.last_turn = {"Chef"}
            st.rerun()
    elif sel["kind"] == "order":
        st.info(f"Status: {styles_pretty(row.get('status'))}")

    # ---- take over / chef reply --------------------------------------------------
    conv = store.conversation(conv_id) if conv_id is not None else None
    if conv is not None and hasattr(store, "set_paused") and conv.get("state") not in ("closed", "blocked"):
        paused = bool(conv.get("agent_paused"))
        st.markdown('<div class="dk-h">Chat control</div>', unsafe_allow_html=True)
        c1, c2 = st.columns([1, 1])
        if paused:
            st.markdown(chip("agent paused · you are replying", "amber"), unsafe_allow_html=True)
            if c1.button("🤖 Hand back to agent", key="btn_handback", use_container_width=True):
                store.set_paused(conv_id, False)
                st.rerun()
        else:
            if c1.button("✋ Take over this chat", key="btn_takeover", use_container_width=True,
                         help="The agent stops replying here until you hand back"):
                store.set_paused(conv_id, True)
                st.rerun()
        templates = store.rule("chat.templates", []) if hasattr(store, "rule") else []
        if templates and hasattr(agent, "chef_send"):
            st.markdown('<div class="dk-tpl">Quick replies · one tap sends</div>', unsafe_allow_html=True)
            for i, tpl in enumerate(templates):
                if st.button(tpl, key=f"tpl_{i}", use_container_width=True):
                    agent.chef_send(store, conv_id, tpl)
                    st.session_state.last_turn = {"Chef"}
                    st.rerun()
        with st.form("chef_reply_form", clear_on_submit=True, border=False):
            r1, r2 = st.columns([4, 1])
            text = r1.text_input("Reply as chef", key="chef_reply_text", placeholder="Type to the customer yourself…",
                                 label_visibility="collapsed")
            go = r2.form_submit_button("Send", use_container_width=True)
        if go and text.strip():
            agent.chef_send(store, conv_id, text.strip()) if hasattr(agent, "chef_send") else None
            st.session_state.last_turn = {"Chef"}
            st.rerun()

    st.markdown('<div class="dk-h">Transcript</div>', unsafe_allow_html=True)
    msgs = store.messages(conv_id, limit=50) if conv_id is not None else []
    st.markdown(bubbles_html(msgs, header=(name, phone)), unsafe_allow_html=True)


def timeline_html(order: dict) -> str:
    """Received -> confirmed -> cooking -> delivered, with times."""
    status = order.get("status")
    steps = [("Received", order.get("created_at"), True),
             ("Confirmed", order.get("decided_at"), status in ("confirmed", "delivered")),
             ("Cooking", order.get("ready_at"), status in ("confirmed", "delivered")),
             ("Delivered", order.get("decided_at") if status == "delivered" else None, status == "delivered")]
    if status in ("rejected", "countered"):
        steps[1] = (styles_pretty(status).title(), order.get("decided_at"), True)
    out = '<div class="dk-timeline">'
    for label, ts, done in steps:
        out += f'<div class="dk-step{" done" if done else ""}">{esc(label)}<span class="t">{esc(hhmm(ts)) if done and ts else "&nbsp;"}</span></div>'
    return out + "</div>"


def _decide(store, agent, sel: dict, decision: str, eta_minutes: int | None = None, note: str = "") -> None:
    with st.spinner("relaying to customer…"):
        out = agent.chef_decide(store, sel["id"], decision, eta_minutes=eta_minutes, note=note or "")
    st.session_state.last_result = {"key": f"{sel['kind']}:{sel['id']}", "msg": out.get("customer_message", "")}
    st.session_state.last_turn = {"Chef", "Customer Agent"}
    st.rerun()
