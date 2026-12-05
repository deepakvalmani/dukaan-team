"""KaamCrew for Home Chefs - chef dashboard (Streamlit)."""
from __future__ import annotations

import os

import streamlit as st

# Streamlit Community Cloud keeps keys in st.secrets; expose them as env vars so agents.py sees them.
try:
    for _k in ("GEMINI_API_KEY", "GEMINI_MODEL", "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM"):
        if _k in st.secrets and not os.environ.get(_k):
            os.environ[_k] = str(st.secrets[_k])
except Exception:  # no secrets file locally
    pass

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
if hasattr(store, "load_menu") and not store.menu_items():
    # Fresh deploy (empty database): load the demo menu so the assistant has something to sell.
    _menu_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo", "menu.json")
    if os.path.exists(_menu_path):
        store.load_menu(_menu_path)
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
        st.toast("Assistant is in offline mode for this reply; your rules still applied.")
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
pills = (styles.pill(llm_available(), "Assistant online" if llm_available() else "Assistant offline")
         + styles.pill(twilio_on, "WhatsApp connected" if twilio_on else "WhatsApp: demo mode", warn=not twilio_on)
         + styles.pill(awaiting_n > 0, f"{awaiting_n} awaiting you", warn=True))
st.markdown(styles.topbar(shop_name or "Amna's Kitchen", pills), unsafe_allow_html=True)
auto = counts.get("auto_replies", 0)
st.markdown(styles.kpis([
    ("Chats today", counts.get("conversations", 0), "handled by your assistant", "#1f4f8a"),
    ("Orders", counts.get("orders", 0), f"{awaiting_n} waiting for you", "#F0A634"),
    ("Your taps", counts.get("chef_actions", 0), "that is all you did", "#2b8a3e"),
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
        if hasattr(store, "set_available"):
            st.markdown('<div class="dk-h">Sold out? One tap</div>', unsafe_allow_html=True)
            cols = st.columns(min(4, len(items)) or 1)
            for idx, i in enumerate(items):
                on = bool(i.get("available_today", True))
                label = f"🚫 {i['name']}: mark sold out" if on else f"✅ {i['name']}: back on"
                if cols[idx % len(cols)].button(label, key=f"avail_{i['id']}", use_container_width=True):
                    store.set_available(i["id"], not on)
                    st.toast(f"{i['name']} is {'sold out' if on else 'back on the menu'}; the assistant knows already.")
                    st.rerun()
    else:
        st.markdown('<div class="dk-empty">Menu is empty. Load demo/menu.json via Reset demo.</div>',
                    unsafe_allow_html=True)
    rules = store.all_rules()
    areas = rules.get("delivery.areas") or {}
    st.markdown('<div class="dk-h">How your assistant sells today</div>', unsafe_allow_html=True)
    st.markdown('<div class="dk-rules">' + "".join(f'<div class="dk-rule">{styles.esc(t)}</div>' for t in [
        f"Haggling: {str(rules.get('negotiation.style', '')).replace('_', ' ')}, never below floor, max {rules.get('negotiation.max_discount_pct', 0)}% off",
        f"Up to {rules.get('negotiation.max_rounds', 3)} counter-offers, then it asks you",
        f"Kitchen {rules.get('kitchen.hours', '')} · {rules.get('kitchen.buffer_minutes', 0)} min buffer · {rules.get('kitchen.max_parallel_orders', 0)} orders at once",
        "Delivers to " + (", ".join(f"{a} (Rs {f})" for a, f in areas.items()) or "nowhere yet")
        + (" · pickup allowed" if rules.get("delivery.pickup_allowed", True) else ""),
        f"Tone: {rules.get('chat.tone', 'warm')} · {str(rules.get('chat.language', '')).replace('_', ' ')}",
    ]) + "</div>", unsafe_allow_html=True)
    st.caption("Change any of these in “Shop profile & greeting” and “Edit rules” above.")

with tab_activity:
    acted = st.session_state.get("last_turn", set())
    nodes = [("Customer", "WhatsApp", "asks, haggles, orders", "Customer" in acted),
             ("Your assistant", "talks for you", "menu, prices, add-ons, delivery details", "Customer Agent" in acted),
             ("Your rules", "always applied", "floor price · capacity · timing · areas · safety", "Guard" in acted),
             ("You", "one tap", "confirm · counter · decline", "Chef" in acted)]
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
            ("Your effort", f"{rep['chef_taps']} taps", f"vs {rep['auto_replies']} replies your assistant wrote", "#5b3fa0"),
        ]), unsafe_allow_html=True)
        if rep["top_items"]:
            st.markdown('<div class="dk-rules">' + "".join(
                f'<div class="dk-rule"><b>{styles.esc(n)}</b> · {q} sold</div>' for n, q in rep["top_items"]) + "</div>",
                unsafe_allow_html=True)
    st.markdown('<div class="dk-h">What happened · and why</div>', unsafe_allow_html=True)
    rows = [r for r in store.audit_rows(120) if r.get("action") not in ("paused",)][:80]
    ACTIONS = {"reply": "replied", "handoff": "sent order to you", "enforce": "applied rule", "block": "blocked chat",
               "confirm": "confirmed order", "counter": "sent counter", "reject": "declined order", "delivered": "marked delivered",
               "take_over": "took over chat", "hand_back": "handed back to assistant", "edit_menu": "edited menu",
               "edit_rules": "edited rules", "edit_profile": "edited profile", "edit_item": "edited item"}
    if rows:
        log = ""
        for r in rows:
            agent_key = str(r.get("agent") or "")
            who = styles.AGENT_LABELS.get(agent_key, agent_key.replace("_", " ").title())
            what = ACTIONS.get(str(r.get("action")), str(r.get("action") or "").replace("_", " "))
            reason = str(r.get("reason") or "")
            if r.get("action") == "reply" and "->" in reason:  # "state -> state; source; reason" -> plain words
                tail = reason.split(";", 2)
                reason = (tail[2].strip() if len(tail) > 2 else "").split(" | guards:")[0] or styles.pretty_state(tail[0].split("->")[-1].strip())
            for tech, plain in (("payload", "chat"), ("bundle_first", "bundle-first"), ("hand off to chef", "sent to you"),
                                ("handoff to chef", "sent to you"), ("the chef", "you"), ("chef", "you"), ("sweetener", "extra"),
                                ("cart state", "order"), ("cart", "order"), ("_", " ")):
                reason = reason.replace(tech, plain)
            log += (f'<div class="dk-logrow"><span class="t">#{r.get("id", "")}</span>'
                    f'<span class="a {styles.esc(agent_key)}">{styles.esc(who)}</span><span>{styles.esc(what)}</span>'
                    f'<span class="r" title="{styles.esc(reason)}">{styles.esc(reason)}</span></div>')
        st.markdown(f'<div class="dk-log">{log}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="dk-empty">Nothing happened yet. Start a chat.</div>', unsafe_allow_html=True)
