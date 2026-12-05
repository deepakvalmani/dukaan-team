"""Dukaan Team for Home Chefs - chef dashboard (Streamlit)."""
from __future__ import annotations

import os

import streamlit as st

# ---- agent: real one when merged, stub until then ----------------------------
# Set DUKAAN_AGENT=stub to force the canned agent (useful for UI checks without the LLM).
try:
    if os.environ.get("DUKAAN_AGENT", "").lower() == "stub":
        raise ImportError("stub forced by DUKAAN_AGENT")
    import customer_agent as agent  # type: ignore
except ImportError:
    from ui import stub_agent as agent  # type: ignore

# ---- store: real Store once it has the home-chef helpers, else the fake -------
try:
    import store as _store_mod
    if not hasattr(_store_mod.Store, "menu_items"):
        raise ImportError("store.Store has no home-chef helpers yet")
    Store = _store_mod.Store
    STORE_KIND = "sqlite"
except ImportError:
    from ui.fake_store import FakeStore as Store
    STORE_KIND = "fake"

try:
    from agents import llm_available
except Exception:  # pragma: no cover
    def llm_available() -> bool:
        return bool(os.environ.get("GEMINI_API_KEY"))

from ui import styles
from ui.board import render_board, render_drawer
from ui.chat import render_chat

st.set_page_config(page_title="Amna's Kitchen · Dukaan Team", page_icon="🍛", layout="wide")
styles.inject()


@st.cache_resource
def get_store():
    return Store()


store = get_store()
st.session_state.setdefault("last_turn", set())

DEMO_LINES = [
    "biryani kitne ki hai? 2 plate chahiye, 900 mein do do",
    "theek hai, Gulshan block 6, 8 baje",
    "Ahmed",
]


def run_agent(phone: str, name: str | None, text: str) -> dict:
    """Single place that calls the agent, so one click never calls it twice."""
    out = agent.handle_inbound(store, phone, name, text, channel="sim")
    acted = {"Customer Agent"}
    if out.get("guards"):
        acted.add("Guard")
    st.session_state.last_turn = acted
    if str(out.get("source", "")).startswith("fallback"):
        st.toast(f"LLM fallback: {out.get('reason', '')}")
    return out


def seed_demo() -> None:
    """Spec §9 step 1: one confirmed order cooking, one negotiating."""
    for line in DEMO_LINES:
        out = run_agent("0300-1112222", "Sana", line)
    if out.get("order_id"):
        agent.chef_decide(store, out["order_id"], "confirm", eta_minutes=40)
    run_agent("0321-5556666", "Bilal", "haleem hai aaj? 3 portion 1000 mein")
    st.session_state.last_turn = set()


# ---- sidebar -------------------------------------------------------------------
shop_name = store.rule("shop.name", "Amna's Kitchen") if hasattr(store, "rule") else "Amna's Kitchen"
with st.sidebar:
    st.title(shop_name or "Amna's Kitchen")
    counts = store.today_counts()
    a, b = st.columns(2)
    a.metric("Chats", counts.get("conversations", 0))
    b.metric("Orders", counts.get("orders", 0))
    a.metric("Chef taps", counts.get("chef_actions", 0))
    b.metric("Auto replies", counts.get("auto_replies", 0))
    twilio_on = bool(os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN"))
    st.markdown(styles.dot(llm_available(), "Gemini LLM") + "<br>" + styles.dot(twilio_on, "Twilio WhatsApp")
                + "<br>" + styles.dot(True, f"Store: {STORE_KIND} · Agent: {agent.__name__}"),
                unsafe_allow_html=True)
    st.divider()
    if st.button("Reset demo", use_container_width=True):
        store.reset_demo()
        for k in ("selected", "last_result", "chat_conv"):
            st.session_state.pop(k, None)
        st.rerun()
    if st.button("Seed demo conversations", use_container_width=True):
        with st.spinner("seeding…"):
            seed_demo()
        st.rerun()

# ---- tabs ----------------------------------------------------------------------
tab_orders, tab_chat, tab_menu, tab_activity = st.tabs(["Orders", "Live chat", "Menu & rules", "Activity"])

with tab_orders:
    if st.session_state.get("selected"):
        left, right = st.columns([2.4, 1.2])
        with left:
            render_board(store)
        with right:
            render_drawer(store, agent)
    else:
        render_board(store)

with tab_chat:
    render_chat(store, run_agent, DEMO_LINES)

with tab_menu:
    st.caption("Menu (read-only at T0)")
    items = store.menu_items()
    if items:
        st.dataframe(
            [{"Item": i.get("name"), "Price Rs": i.get("price"), "Floor Rs": i.get("floor_price"),
              "Prep min": i.get("prep_minutes"), "Capacity": i.get("daily_capacity"),
              "Sold today": i.get("sold_today", 0), "Available": bool(i.get("available_today")),
              "Add-ons": ", ".join(f"{a.get('name')} +{a.get('price', 0)}" for a in (i.get("add_ons") or []))}
             for i in items],
            use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="dk-empty">Menu is empty. Load demo/menu.json via Reset demo.</div>',
                    unsafe_allow_html=True)
    st.caption("Rules")
    rules = store.all_rules()
    if rules:
        st.dataframe([{"Rule": k, "Value": str(v)} for k, v in sorted(rules.items())],
                     use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="dk-empty">No rules set yet.</div>', unsafe_allow_html=True)

with tab_activity:
    counts = store.today_counts()
    st.markdown(f'<div class="dk-topline">Today: <b>{counts.get("conversations", 0)}</b> chats · '
                f'<b>{counts.get("orders", 0)}</b> orders · chef touched <b>{counts.get("chef_actions", 0)}</b> '
                f'buttons · auto replies <b>{counts.get("auto_replies", 0)}</b></div>', unsafe_allow_html=True)
    acted = st.session_state.get("last_turn", set())
    cards = [("Customer Agent", "talks, prices, hands off"), ("Guard", "floor price · capacity · hours"),
             ("Chef", "confirm · counter · reject")]
    for col, (title, sub) in zip(st.columns(3), cards):
        col.markdown(f'<div class="dk-agent-card {"active" if title in acted else ""}">'
                     f'<div class="t">{title}</div><div class="s">{sub}</div></div>', unsafe_allow_html=True)
    st.write("")
    rows = store.audit_rows(100)
    if rows:
        st.dataframe(
            [{"Time": str(r.get("ts") or r.get("created_at") or f"#{r.get('id', '')}")[-8:], "Agent": r.get("agent"),
              "Action": r.get("action"), "Entity": f"{r.get('entity', '')} #{r.get('entity_id', '')}",
              "Reason": r.get("reason")} for r in rows],
            use_container_width=True, hide_index=True, height=360)
    else:
        st.markdown('<div class="dk-empty">Nothing happened yet. Start a chat.</div>', unsafe_allow_html=True)
