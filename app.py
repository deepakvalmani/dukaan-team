"""KaamCrew for Home Chefs - chef dashboard (Streamlit)."""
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

st.set_page_config(page_title="Amna's Kitchen · KaamCrew", page_icon="🍛", layout="wide",
                   initial_sidebar_state="collapsed")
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
    if out.get("source") == "paused":
        st.toast("You have taken over this chat: the agent stayed quiet. Reply from the Orders drawer.")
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
twilio_on = bool(os.environ.get("TWILIO_ACCOUNT_SID") and os.environ.get("TWILIO_AUTH_TOKEN"))
counts = store.today_counts()
awaiting_n = len(store.orders("awaiting_chef"))

with st.sidebar:
    st.markdown(f"### {shop_name}")
    st.caption(f"Store: {STORE_KIND} · Agent: {agent.__name__}")
    if st.button("Reset demo", use_container_width=True):
        with st.spinner("resetting and reseeding…"):
            store.reset_demo()
        for k in ("selected", "last_result", "chat_conv"):
            st.session_state.pop(k, None)
        st.rerun()
    if st.button("Seed demo conversations", use_container_width=True):
        with st.spinner("seeding…"):
            seed_demo()
        st.rerun()
    st.caption("Tip: judges drive the Live chat tab; you confirm from Orders.")

# ---- top bar + KPIs ----------------------------------------------------------------
pills = (styles.pill(llm_available(), "Gemini live" if llm_available() else "Gemini off")
         + styles.pill(twilio_on, "WhatsApp sandbox" if twilio_on else "WhatsApp: simulator", warn=not twilio_on)
         + styles.pill(awaiting_n > 0, f"{awaiting_n} awaiting you", warn=True))
st.markdown(styles.topbar(shop_name or "Amna's Kitchen", pills), unsafe_allow_html=True)
auto = counts.get("auto_replies", 0)
st.markdown(styles.kpis([
    ("Chats today", counts.get("conversations", 0), "handled by the agent", "#1f4f8a"),
    ("Orders", counts.get("orders", 0), f"{awaiting_n} waiting for you", "#F0A634"),
    ("Chef taps", counts.get("chef_actions", 0), "that is all you did", "#2b8a3e"),
    ("Replies sent", auto, f"≈ {auto * 2} min of typing saved", "#5b3fa0"),
]), unsafe_allow_html=True)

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
    from ui.menu_editor import render_editor
    render_editor(store)
    items = store.menu_items()
    st.markdown('<div class="dk-h">Today\'s menu</div>', unsafe_allow_html=True)
    if items:
        cards = []
        for i in items:
            cap = int(i.get("daily_capacity") or 0)
            sold = int(i.get("sold_today") or 0)
            pct = min(100, int(sold * 100 / cap)) if cap else 0
            adds = " ".join(styles.chip(f"+{a.get('name')} {a.get('price', 0)}", "grey") for a in (i.get("add_ons") or []))
            allerg = " ".join(styles.chip(a, "red") for a in (i.get("allergens") or []))
            off = "" if i.get("available_today", True) else " off"
            floor_chip = styles.chip(f"floor {i.get('floor_price')}", "amber")
            prep_chip = styles.chip(f"{i.get('prep_minutes')} min", "blue")
            off_chip = styles.chip("not today", "red") if off else ""
            cards.append(
                f'<div class="dk-item{off}"><div class="n"><span>{styles.esc(i.get("name"))}</span><span class="p">Rs {i.get("price")}</span></div>'
                f'<div class="d">{styles.esc(i.get("description") or "")}</div>'
                f'<div class="row">{floor_chip}{prep_chip}{off_chip}</div>'
                f'<div class="row" style="margin-top:6px">{adds}{allerg}</div>'
                f'<div class="dk-bar"><i style="width:{pct}%"></i></div>'
                f'<div class="cap"><span>sold {sold} / {cap}</span><span>{max(0, cap - sold)} left</span></div></div>')
        st.markdown(f'<div class="dk-menu">{"".join(cards)}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="dk-empty">Menu is empty. Load demo/menu.json via Reset demo.</div>',
                    unsafe_allow_html=True)
    st.markdown('<div class="dk-h">Rules the agent must obey</div>', unsafe_allow_html=True)
    rules = store.all_rules()
    if rules:
        st.markdown('<div class="dk-rules">' + "".join(
            f'<div class="dk-rule"><b>{styles.esc(k)}</b> · {styles.esc(v if not isinstance(v, dict) else ", ".join(f"{a} {f}" for a, f in v.items()))}</div>'
            for k, v in sorted(rules.items()) if not k.startswith("safety.")) + "</div>", unsafe_allow_html=True)
    else:
        st.markdown('<div class="dk-empty">No rules set yet.</div>', unsafe_allow_html=True)

with tab_activity:
    acted = st.session_state.get("last_turn", set())
    nodes = [("Customer", "WhatsApp / simulator", "writes in Roman Urdu", "Customer" in acted),
             ("Customer Agent", "Gemini proposes", "menu, cart, negotiation, details", "Customer Agent" in acted),
             ("Guard", "code enforces", "floor · capacity · time · area · rounds · scam", "Guard" in acted),
             ("Chef", "you decide", "confirm · counter · reject", "Chef" in acted)]
    flow = '<div class="dk-flow">'
    for idx, (k, t, s, on) in enumerate(nodes):
        if idx:
            flow += '<div class="dk-arrow">›</div>'
        flow += f'<div class="dk-node {"active" if on else ""}"><div class="k">{k}</div><div class="t">{t}</div><div class="s">{s}</div></div>'
    flow += "</div>"
    st.markdown(flow, unsafe_allow_html=True)
    if hasattr(store, "day_report"):
        rep = store.day_report()
        st.markdown('<div class="dk-h">Day report</div>', unsafe_allow_html=True)
        st.markdown(styles.kpis([
            ("Revenue (confirmed)", f"Rs {rep['revenue']:,}", f"{rep['confirmed']} orders · {rep['delivered']} delivered", "#2b8a3e"),
            ("Margin protected", f"Rs {rep['above_floor']:,}", f"{rep['lowballs_held']} lowball offers held at floor", "#F0A634"),
            ("Chats handled", rep["chats"], f"{rep['blocked']} blocked · {rep['rejected']} rejected", "#1f4f8a"),
            ("Your effort", f"{rep['chef_taps']} taps", f"vs {rep['auto_replies']} replies the agent wrote", "#5b3fa0"),
        ]), unsafe_allow_html=True)
        if rep["top_items"]:
            st.markdown('<div class="dk-rules">' + "".join(
                f'<div class="dk-rule"><b>{styles.esc(n)}</b> · {q} sold</div>' for n, q in rep["top_items"]) + "</div>",
                unsafe_allow_html=True)
    st.markdown('<div class="dk-h">Audit log · every decision with its reason</div>', unsafe_allow_html=True)
    rows = store.audit_rows(80)
    if rows:
        log = "".join(
            f'<div class="dk-logrow"><span class="t">#{r.get("id", "")}</span>'
            f'<span class="a {styles.esc(r.get("agent"))}">{styles.esc(r.get("agent"))}</span>'
            f'<span>{styles.esc(r.get("action"))} · {styles.esc(r.get("entity"))} #{r.get("entity_id", "")}</span>'
            f'<span class="r" title="{styles.esc(r.get("reason"))}">{styles.esc(r.get("reason"))}</span></div>' for r in rows)
        st.markdown(f'<div class="dk-log">{log}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="dk-empty">Nothing happened yet. Start a chat.</div>', unsafe_allow_html=True)
