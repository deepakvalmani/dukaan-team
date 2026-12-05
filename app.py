"""Dukaan Team - Streamlit UI (hackathon MVP).

AI agents read a small seller's WhatsApp-style chats (Roman Urdu + English)
and run the back office. This file is the whole UI; it talks to `store.py`
and (lazily) to `agents.py`.
"""
from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from store import DEFAULT_SETTINGS, Store

st.set_page_config(page_title="Dukaan Team", layout="wide", page_icon="🛍️")

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "dukaan.sqlite"
DEMO_DIR = ROOT / "demo"


def _st_minor() -> int:
    try:
        return int(st.__version__.split(".")[1])
    except Exception:  # noqa: BLE001
        return 0


# Streamlit >= 1.46 uses width="stretch"; older releases use use_container_width=True.
FULL = {"width": "stretch"} if _st_minor() >= 46 else {"use_container_width": True}

CLASS_EMOJI = {
    "order": "✅",
    "price": "ℹ️",
    "stock": "ℹ️",
    "delivery_time": "ℹ️",
    "payment": "💸",
    "complaint": "⚠️",
    "bargain": "🤝",
    "scam": "🚨",
    "harassment": "🚨",
    "question": "❓",
    "chit_chat": "💬",
}
CLASS_COLOR = {
    "order": "green",
    "price": "blue",
    "stock": "blue",
    "delivery_time": "blue",
    "payment": "violet",
    "complaint": "orange",
    "bargain": "orange",
    "scam": "red",
    "harassment": "red",
    "question": "gray",
    "chit_chat": "gray",
}
AGENT_EMOJI = {
    "analyzer": "🔍",
    "chat_analyzer": "🔍",
    "customer": "💬",
    "customer_agent": "💬",
    "inventory": "📦",
    "finance": "💰",
    "books": "💰",
    "brief": "📝",
    "daily_brief": "📝",
    "leads": "🧲",
    "owner": "👤",
    "system": "⚙️",
}
LOCKED_MODES = {"customer.mode.scam", "customer.mode.harassment"}


# --------------------------------------------------------------------------
# Store / agents plumbing
# --------------------------------------------------------------------------
@st.cache_resource
def get_store() -> Store:
    store = Store(DB_PATH)
    cat = DEMO_DIR / "catalogue.json"
    if cat.exists():
        try:
            store.seed_products(json.loads(cat.read_text(encoding="utf-8")))
        except Exception as exc:  # noqa: BLE001
            st.warning(f"Could not seed catalogue: {exc}")
    return store


def agents_module():
    """Import agents lazily so the UI still loads if the module is missing."""
    try:
        import agents  # type: ignore

        return agents
    except Exception as exc:  # noqa: BLE001
        st.warning(f"agents.py not available yet ({exc.__class__.__name__}: {exc}). "
                   "Inbox and settings still work; agent buttons are disabled.")
        return None


def llm_status_label() -> str:
    try:
        import agents  # type: ignore

        return "LLM: Gemini live" if agents.llm_available() else "LLM: fallback mode"
    except Exception:  # noqa: BLE001
        return "LLM: fallback mode"


def books_summary(store: Store) -> dict:
    b = store.get_setting("books.summary", {})
    return b if isinstance(b, dict) else {}


def money(n) -> str:
    try:
        return f"Rs {int(n):,}"
    except (TypeError, ValueError):
        return "Rs 0"


# --------------------------------------------------------------------------
# Sidebar actions
# --------------------------------------------------------------------------
def load_today(store: Store, day: int) -> int | None:
    path = DEMO_DIR / f"day_{day}.json"
    if not path.exists():
        st.toast(f"No demo file for day {day} (demo/day_{day}.json)", icon="📭")
        return None
    events = json.loads(path.read_text(encoding="utf-8"))
    n = store.add_events(day, events)
    st.toast(f"Loaded {n} new message(s) for day {day}", icon="📥")
    return n


def run_agents(store: Store, day: int) -> dict | None:
    mod = agents_module()
    if mod is None:
        return None
    with st.spinner("Agents reading the inbox... (agents kaam kar rahe hain)"):
        try:
            res = mod.run_event_tick(store, day) or {}
        except Exception as exc:  # noqa: BLE001
            st.error(f"run_event_tick failed: {exc}")
            return None
    st.toast(
        f"Processed {res.get('processed', 0)} · orders {res.get('orders', 0)} · "
        f"pending {res.get('pending', 0)} · flags {res.get('flags', 0)} · "
        f"auto-sent {res.get('auto_sent', 0)} · drafts {res.get('drafts', 0)}",
        icon="🤖",
    )
    return res


def end_of_day(store: Store, day: int) -> dict | None:
    mod = agents_module()
    if mod is None:
        return None
    with st.spinner("Closing the books and writing the brief..."):
        try:
            res = mod.run_day_tick(store, day) or {}
        except Exception as exc:  # noqa: BLE001
            st.error(f"run_day_tick failed: {exc}")
            return None
    st.toast(f"Books closed and brief written for day {day}", icon="🌙")
    return res


def reset_demo():
    get_store.clear()
    try:
        import gc

        gc.collect()
        if DB_PATH.exists():
            DB_PATH.unlink()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Could not delete database: {exc}")
    for k in list(st.session_state.keys()):
        del st.session_state[k]
    st.session_state.day = 1


def render_sidebar(store: Store):
    day = st.session_state.day
    with st.sidebar:
        st.title(f"🛍️ {store.get_setting('shop.name', 'Dukaan')}")
        st.caption("Dukaan Team · AI back office")
        st.markdown(
            f"<div style='font-size:64px;font-weight:800;line-height:1;color:#F0A634'>Day {day}</div>",
            unsafe_allow_html=True,
        )
        st.caption(f"Din {day}")
        st.caption(llm_status_label())
        st.divider()

        if st.button("📥 Load today's messages", **FULL, type="primary"):
            load_today(store, day)
            st.rerun()
        if st.button("🤖 Run agents on inbox", **FULL):
            run_agents(store, day)
            st.rerun()
        if st.button("🌙 End of day (Books + Brief)", **FULL):
            end_of_day(store, day)
            st.rerun()
        if st.button("▶ Next day", **FULL):
            st.session_state.day = day + 1
            st.rerun()
        if st.button("⚡ Fast-forward: do all for today", **FULL):
            load_today(store, day)
            run_agents(store, day)
            end_of_day(store, day)
            st.rerun()
        st.divider()
        if st.button("Reset demo", **FULL):
            reset_demo()
            st.rerun()


# --------------------------------------------------------------------------
# Shared widgets
# --------------------------------------------------------------------------
def chip(classification: str | None, confidence) -> None:
    c = classification or "unclassified"
    emoji = CLASS_EMOJI.get(c, "•")
    color = CLASS_COLOR.get(c, "gray")
    conf = f"{float(confidence):.2f}" if confidence is not None else "–"
    if hasattr(st, "badge"):
        st.badge(f"{emoji} {c} · {conf}", color=color)
    else:
        st.markdown(f":{color}[**{emoji} {c}**] · `{conf}`")


def why_expander(store: Store, event_id: int) -> None:
    rows = store.q("SELECT * FROM audit WHERE entity='event' AND entity_id=? ORDER BY id", (event_id,))
    with st.expander("Why? · Kyun?"):
        if not rows:
            st.caption("No agent notes for this message yet.")
        for r in rows:
            st.caption(f"{AGENT_EMOJI.get(r['agent'], '•')} **{r['agent']}** {r['action']}: {r['reason']}")


def draft_controls(store: Store, ev: dict, day: int, key_prefix: str) -> None:
    eid = ev["id"]
    st.markdown("> " + (ev.get("reply_text") or "").replace("\n", "\n> "))
    status = ev.get("reply_status")
    if status == "sent":
        st.caption("✅ Auto-sent" if ev.get("reply_mode") == "auto" else "✅ Sent")
        return
    if status == "dismissed":
        st.caption("Dismissed")
        return
    if status != "pending":
        return
    edit_key = f"{key_prefix}_edit_{eid}"
    c1, c2, c3 = st.columns(3)
    if c1.button("Send", key=f"{key_prefix}_send_{eid}", type="primary", **FULL):
        store.set_reply_status(eid, "sent", ev.get("reply_text"), day)
        st.rerun()
    if c2.button("Edit", key=f"{key_prefix}_editbtn_{eid}", **FULL):
        st.session_state[edit_key] = not st.session_state.get(edit_key, False)
    if c3.button("Dismiss", key=f"{key_prefix}_dismiss_{eid}", **FULL):
        store.set_reply_status(eid, "dismissed", None, day)
        st.rerun()
    if st.session_state.get(edit_key):
        text = st.text_area("Edit reply", value=ev.get("reply_text") or "", key=f"{key_prefix}_ta_{eid}")
        if st.button("Save & send", key=f"{key_prefix}_savesend_{eid}", type="primary"):
            if (text or "").strip() != (ev.get("reply_text") or "").strip():
                store.add_correction(day, "event", eid, "reply_text", ev.get("reply_text"), text)
            store.set_reply_status(eid, "sent", text, day)
            st.session_state[edit_key] = False
            st.rerun()


def event_card(store: Store, ev: dict, day: int, key_prefix: str = "inbox") -> None:
    with st.container(border=True):
        head, right = st.columns([3, 2])
        sender = ev.get("sender_name") or ev.get("sender_phone") or "Unknown"
        head.markdown(f"**{sender}** · {ev.get('sender_phone') or ''}")
        head.caption(f"🕒 {ev.get('ts') or ''}")
        with right:
            if ev.get("processed"):
                chip(ev.get("classification"), ev.get("confidence"))
            else:
                st.caption("⏳ not processed yet")
        st.write(ev.get("text") or "")
        if ev.get("reply_text"):
            draft_controls(store, ev, day, key_prefix)
        why_expander(store, ev["id"])


# --------------------------------------------------------------------------
# Tabs
# --------------------------------------------------------------------------
def tab_inbox(store: Store, day: int) -> None:
    events = store.events(day)
    if not events:
        st.info("Koi message nahi abhi. Load today's messages. (No messages yet.)")
        return
    st.caption(f"{len(events)} message(s) today · aaj ke paighaam")
    for ev in events:
        event_card(store, ev, day, "inbox")


def tab_needs_you(store: Store, day: int) -> None:
    pending_orders = store.orders("pending_confirm")
    drafts = [e for e in store.events(day) if e.get("reply_status") == "pending"]
    open_flags = store.flags("open")

    if not pending_orders and not drafts and not open_flags:
        st.success("Sab theek hai. Nothing needs you right now. 🎉")
        return

    # (a) pending orders
    st.subheader(f"Orders to confirm · {len(pending_orders)}")
    st.caption("Confirm karne wale orders")
    if not pending_orders:
        st.caption("No pending orders.")
    products = {p["id"]: p for p in store.products()}
    for o in pending_orders:
        oid = o["id"]
        with st.container(border=True):
            cust = store.one("SELECT * FROM customers WHERE id=?", (o.get("customer_id"),)) or {}
            st.markdown(f"**Order #{oid}** · {cust.get('name') or cust.get('phone') or 'customer'} · "
                        f"{o.get('payment_method') or '—'} · confidence `{(o.get('confidence') or 0):.2f}`")
            new_items = []
            total = 0
            for i, it in enumerate(o.get("items") or []):
                pid = it.get("product_id")
                prod = products.get(pid, {})
                name = it.get("name") or prod.get("name") or "item"
                variant = it.get("variant") or prod.get("variant") or ""
                price = int(it.get("price") or prod.get("price") or 0)
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.markdown(f"{name} {variant}".strip())
                c1.caption(f"{money(price)} each · stock {prod.get('stock', '?')}")
                qty = c2.number_input("Qty", min_value=0, max_value=99, value=int(it.get("qty") or 1),
                                      key=f"order_{oid}_qty_{i}", label_visibility="collapsed")
                line = int(qty) * price
                c3.markdown(f"**{money(line)}**")
                total += line
                new_items.append({**it, "qty": int(qty), "price": price})
            fee = int(store.get_setting("shop.delivery_fee", 0) or 0)
            st.caption(f"Items {money(total)} · delivery fee {money(fee)}")
            grand = total + fee
            st.markdown(f"### Total {money(grand)}")
            if o.get("total") not in (None, grand):
                st.caption(f"Agent said {money(o.get('total'))}")
            b1, b2 = st.columns(2)
            if b1.button("Confirm", key=f"order_confirm_{oid}", type="primary", **FULL):
                for old, new in zip(o.get("items") or [], new_items):
                    if int(old.get("qty") or 0) != int(new["qty"]):
                        store.add_correction(day, "order", oid, f"qty:{new.get('name') or new.get('product_id')}",
                                             old.get("qty"), new["qty"])
                if o.get("total") != grand:
                    store.add_correction(day, "order", oid, "total", o.get("total"), grand)
                store.update_order(oid, day, "owner", "owner confirmed order",
                                   status="confirmed", items=new_items, total=grand)
                st.rerun()
            if b2.button("Cancel", key=f"order_cancel_{oid}", **FULL):
                store.update_order(oid, day, "owner", "owner cancelled order", status="cancelled")
                st.rerun()

    st.divider()
    # (b) drafts
    st.subheader(f"Drafts awaiting send · {len(drafts)}")
    st.caption("Jawab jo aap ki manzoori chahte hain")
    if not drafts:
        st.caption("No drafts waiting.")
    for ev in drafts:
        event_card(store, ev, day, "needs")

    st.divider()
    # (c) flags
    st.subheader(f"Flags · {len(open_flags)}")
    st.caption("Mashkook messages aur shikayatein")
    if not open_flags:
        st.caption("No open flags.")
    for f in open_flags:
        fid = f["id"]
        sev = (f.get("severity") or "").lower()
        icon = "🚨" if sev in ("high", "critical") else "⚠️"
        with st.container(border=True):
            st.markdown(f"{icon} **{f.get('kind') or 'flag'}** · severity {f.get('severity') or '—'} · day {f.get('day')}")
            ev = store.one("SELECT * FROM events WHERE id=?", (f.get("event_id"),))
            if ev:
                st.caption(f"{ev.get('sender_name') or ev.get('sender_phone')} · {ev.get('ts')}")
                st.write(ev.get("text"))
            evidence = f.get("evidence") or {}
            if evidence:
                if isinstance(evidence, dict):
                    for k, v in evidence.items():
                        st.caption(f"**{k}**: {v}")
                else:
                    st.caption(str(evidence))
            b1, b2 = st.columns(2)
            if b1.button("Handled", key=f"flag_handled_{fid}", type="primary", **FULL):
                store.set_flag_status(fid, "handled", day)
                st.rerun()
            if b2.button("Not a problem", key=f"flag_dismiss_{fid}", **FULL):
                store.set_flag_status(fid, "dismissed", day)
                st.rerun()


def tab_stock_money(store: Store, day: int) -> None:
    books = books_summary(store)

    st.subheader("Stock · Maal")
    products = store.products()
    warnings = books.get("warnings") or []
    if warnings:
        for w in warnings:
            st.error(
                f"📦 **{w.get('name', '?')} {w.get('variant', '')}** · stock {w.get('stock', '?')} · "
                f"~{w.get('days_to_stockout', '?')} day(s) left · suggested order **{w.get('suggested_qty', '?')}**"
            )
    if products:
        rows = [{
            "Product": p["name"], "Variant": p["variant"], "Stock": p["stock"],
            "Reorder point": p["reorder_point"], "Price": p["price"], "Cost": p["cost"],
            "Low?": "⚠️" if (p["stock"] or 0) <= (p["reorder_point"] or 0) else "",
        } for p in products]
        st.dataframe(rows, **FULL, hide_index=True)
    else:
        st.info("Koi product nahi. Reset demo to seed the catalogue.")

    st.divider()
    st.subheader("Money · Paisa")
    if not books:
        st.info("Books not closed yet. Run 'End of day' to see revenue, profit and COD.")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Revenue today", money(books.get("revenue_today", 0)))
    m2.metric("Revenue week", money(books.get("revenue_week", 0)))
    m3.metric("Profit week", money(books.get("profit_week", 0)),
              delta=f"today {money(books.get('profit_today', 0))}")
    m4.metric("COD pending", money(books.get("cod_pending", 0)))
    if books.get("cod_alert"):
        m4.markdown(":red[⚠️ COD pending is above your alert limit · zyada COD baqi hai]")

    margins = books.get("margins") or []
    if margins:
        st.markdown("**Margins · Munafa %**")
        st.dataframe(
            [{"Product": m.get("name"), "Variant": m.get("variant"), "Margin %": m.get("margin_pct")} for m in margins],
            **FULL, hide_index=True,
        )
    for a in books.get("margin_alerts") or []:
        if isinstance(a, dict):
            st.warning(f"💸 {a.get('name', '')} {a.get('variant', '')}: margin {a.get('margin_pct', '?')}% · "
                       f"{a.get('note', 'below alert threshold')}")
        else:
            st.warning(f"💸 {a}")


def tab_brief(store: Store, day: int) -> None:
    b = store.brief(day)
    st.subheader(f"Daily brief · Day {day}")
    st.caption("Aaj ka khulasa")
    if not b:
        st.info("Brief abhi nahi bana. Run 'End of day' to write today's brief.")
    else:
        with st.container(border=True):
            st.markdown(f"<div style='font-size:1.15rem;line-height:1.6'>{b.get('text') or ''}</div>",
                        unsafe_allow_html=True)
        sections = b.get("sections") or {}
        scalars = {k: v for k, v in sections.items()
                   if isinstance(v, (int, float, str)) and not isinstance(v, bool) and len(str(v)) < 40}
        if scalars:
            cols = st.columns(min(4, len(scalars)))
            for i, (k, v) in enumerate(scalars.items()):
                cols[i % len(cols)].metric(k.replace("_", " ").title(), v)
        others = {k: v for k, v in sections.items() if k not in scalars}
        for k, v in others.items():
            with st.expander(k.replace("_", " ").title()):
                st.write(v)

    prev = store.q("SELECT * FROM briefs WHERE day<? ORDER BY day DESC", (day,))
    if prev:
        st.markdown("**Previous days · Pichle din**")
        for p in prev:
            with st.expander(f"Day {p['day']}"):
                st.markdown(p.get("text") or "")


def tab_settings(store: Store, day: int) -> None:
    st.subheader("Reply mode per message type")
    st.caption("Har qisam ke message ka jawab: auto = agent bhejta hai, draft = aap approve karte hain, off = koi jawab nahi")
    options = ["auto", "draft", "off"]
    mode_keys = [k for k in DEFAULT_SETTINGS if k.startswith("customer.mode.")]
    for key in mode_keys:
        mtype = key.split(".", 2)[2]
        current = store.get_setting(key, "draft")
        c1, c2 = st.columns([1, 3])
        c1.markdown(f"**{CLASS_EMOJI.get(mtype, '•')} {mtype}**")
        if key in LOCKED_MODES:
            c2.radio(key, options, index=2, horizontal=True, disabled=True,
                     key=f"mode_{mtype}", label_visibility="collapsed")
            c2.caption("always off · hamesha band")
            continue
        idx = options.index(current) if current in options else 1
        choice = c2.radio(key, options, index=idx, horizontal=True, key=f"mode_{mtype}",
                          label_visibility="collapsed")
        if choice != current:
            store.set_setting(key, choice, day, "settings screen")
            st.toast(f"{mtype}: {choice}", icon="⚙️")
            st.rerun()

    st.divider()
    st.subheader("Thresholds · Hadood")
    c1, c2, c3 = st.columns(3)
    cur = float(store.get_setting("analyzer.order_confidence_threshold", 0.85))
    v = c1.number_input("Order confidence threshold", min_value=0.0, max_value=1.0, step=0.05, value=cur,
                        help="Orders below this confidence wait for your confirmation.")
    if abs(v - cur) > 1e-9:
        store.set_setting("analyzer.order_confidence_threshold", round(v, 2), day, "settings screen")
        st.rerun()
    cur = int(store.get_setting("finance.cod_pending_alert", 15000))
    v = c2.number_input("COD pending alert (Rs)", min_value=0, step=1000, value=cur)
    if int(v) != cur:
        store.set_setting("finance.cod_pending_alert", int(v), day, "settings screen")
        st.rerun()
    cur = int(store.get_setting("inventory.stockout_warning_days", 3))
    v = c3.number_input("Stock-out warning (days)", min_value=1, max_value=60, step=1, value=cur)
    if int(v) != cur:
        store.set_setting("inventory.stockout_warning_days", int(v), day, "settings screen")
        st.rerun()

    cur_sig = str(store.get_setting("customer.signature", ""))
    sig = st.text_input("Reply signature · Dastakhat", value=cur_sig)
    if sig != cur_sig:
        store.set_setting("customer.signature", sig, day, "settings screen")
        st.rerun()

    st.divider()
    if st.button("Reset to defaults", **FULL):
        for key in DEFAULT_SETTINGS:
            if key.startswith(("customer.", "analyzer.", "finance.", "inventory.")):
                store.set_setting(key, DEFAULT_SETTINGS[key], day, "reset to defaults")
        st.toast("Settings reset", icon="♻️")
        st.rerun()


def tab_customers(store: Store) -> None:
    rows = store.customers()
    st.subheader("Customers · Grahak")
    if not rows:
        st.info("Koi customer nahi abhi. Agents messages parh kar customers banayenge.")
        return
    st.dataframe(
        [{"Name": r.get("name"), "Phone": r.get("phone"), "Orders": r.get("orders_count"),
          "First seen (day)": r.get("first_seen_day"), "Last seen (day)": r.get("last_seen_day"),
          "Notes": r.get("notes")} for r in rows],
        **FULL, hide_index=True,
    )


# --------------------------------------------------------------------------
# Right rail: agent activity
# --------------------------------------------------------------------------
def render_activity(store: Store, day: int) -> None:
    total, needed = store.handled_vs_needed(day)
    st.markdown(f"### Messages today **{total}** · You touched **{needed}**")
    st.caption("Aaj ke messages · Aap ne kitne dekhe")
    st.markdown("#### Agent activity")
    st.caption("Agents kya kar rahe hain")
    rows = store.audit_rows(day)
    if not rows:
        st.caption("Abhi kuch nahi hua. Run agents to see activity.")
        return
    box = st.container(height=640, border=True)
    with box:
        for r in rows:
            agent = r.get("agent") or "?"
            emoji = AGENT_EMOJI.get(agent, "•")
            st.caption(f"{emoji} **[{agent}]** {r.get('action')}: {r.get('reason') or ''}")


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> None:
    if "day" not in st.session_state:
        st.session_state.day = 1
    store = get_store()
    render_sidebar(store)
    day = st.session_state.day

    left, right = st.columns([3, 1.1], gap="large")
    with left:
        pending_n = len(store.orders("pending_confirm")) + len(store.flags("open")) + \
            sum(1 for e in store.events(day) if e.get("reply_status") == "pending")
        tabs = st.tabs([
            "📨 Inbox",
            f"🙋 Needs you ({pending_n})",
            "📦 Stock & Money",
            "📝 Brief",
            "⚙️ Settings",
            "👥 Customers",
        ])
        with tabs[0]:
            tab_inbox(store, day)
        with tabs[1]:
            st.caption("Needs you · Aap ki zaroorat")
            tab_needs_you(store, day)
        with tabs[2]:
            tab_stock_money(store, day)
        with tabs[3]:
            tab_brief(store, day)
        with tabs[4]:
            tab_settings(store, day)
        with tabs[5]:
            tab_customers(store)
    with right:
        render_activity(store, day)


main()
