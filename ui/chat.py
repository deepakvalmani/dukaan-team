"""Live chat simulator: WhatsApp-style panel driving agent.handle_inbound."""
from __future__ import annotations

import streamlit as st

from ui.styles import bubbles_html


def _customer_options(store) -> list[tuple[str, str, str | None]]:
    """(label, phone, name) for existing conversations, newest first."""
    seen: set[str] = set()
    out = []
    for c in store.conversations():
        phone = c.get("phone") or ""
        if not phone or phone in seen:
            continue
        seen.add(phone)
        out.append((f"{c.get('name') or 'Customer'} · {phone} · {c.get('state', '')}", phone, c.get("name")))
    return out


def render_chat(store, run_agent, demo_lines: list[str]) -> None:
    left, centre = st.columns([1, 2.6])

    with left:
        st.caption("Customer")
        opts = _customer_options(store)
        labels = ["New customer"] + [o[0] for o in opts]
        pick = st.selectbox("Who is typing?", labels, key="chat_pick", label_visibility="collapsed")
        if pick == "New customer":
            phone = st.text_input("Phone", value="0300-1234567", key="chat_phone")
            name = st.text_input("Name (optional)", value="", key="chat_name") or None
        else:
            _, phone, name = opts[labels.index(pick) - 1]
            st.markdown(f"**{name or 'Customer'}**  \n`{phone}`")
        st.caption("Quick replies (demo script)")
        for i, line in enumerate(demo_lines):
            if st.button(line, key=f"quick_{i}", use_container_width=True):
                _send(store, run_agent, phone, name, line)

    with centre:
        conv_id = _conv_id_for(store, phone)
        msgs = store.messages(conv_id, limit=50) if conv_id is not None else []
        st.markdown(bubbles_html(msgs), unsafe_allow_html=True)
        with st.form("chat_form", clear_on_submit=True, border=False):
            c1, c2 = st.columns([5, 1])
            text = c1.text_input("Message", key="chat_text", placeholder="Type as the customer…",
                                 label_visibility="collapsed")
            sent = c2.form_submit_button("Send", type="primary", use_container_width=True)
        if sent and text.strip():
            _send(store, run_agent, phone, name, text.strip())


def _conv_id_for(store, phone: str) -> int | None:
    for c in store.conversations():
        if c.get("phone") == phone:
            return c["id"]
    return None


def _send(store, run_agent, phone: str, name: str | None, text: str) -> None:
    if not phone:
        st.warning("Enter a phone number first.")
        return
    with st.spinner("agent is typing…"):
        out = run_agent(phone, name, text)
    st.session_state.chat_last = out
    st.rerun()
