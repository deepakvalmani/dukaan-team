"""Dukaan Team for Home Chefs - chef dashboard (Streamlit)."""
from __future__ import annotations

import os

import streamlit as st

# ---- agent: real one when merged, stub until then ----------------------------
try:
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
    st.caption("Menu & rules land in a later commit.")

with tab_activity:
    st.caption("Activity lands in a later commit.")
