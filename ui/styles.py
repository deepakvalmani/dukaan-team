"""CSS and small HTML helpers for the chef dashboard."""
from __future__ import annotations

import html

import streamlit as st

CSS = """
<style>
.dk-card {background:#fff;border-radius:12px;padding:12px 14px;margin-bottom:10px;
  box-shadow:0 1px 4px rgba(19,43,45,.08);border:1px solid rgba(19,43,45,.06);}
.dk-card.await {border:2px solid #F7D9A3;box-shadow:0 2px 8px rgba(240,166,52,.18);}
.dk-card .name {font-weight:600;font-size:15px;color:#132B2D;}
.dk-card .phone {color:#6b7c7d;font-size:12px;margin-left:6px;}
.dk-card .items {font-size:13px;color:#2b3f41;margin:6px 0 4px;}
.dk-card .meta {font-size:12px;color:#6b7c7d;margin-top:4px;}
.dk-card .last {font-size:12px;color:#3f5254;font-style:italic;margin-top:6px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.dk-chip {display:inline-block;border-radius:999px;padding:1px 9px;font-size:11px;
  font-weight:600;margin-right:4px;line-height:18px;}
.dk-chip.green {background:#DFF5E3;color:#1b6b34;}
.dk-chip.amber {background:#FDEBC8;color:#8a5a00;}
.dk-chip.red {background:#FBE0DD;color:#9b2a1f;}
.dk-chip.grey {background:#E8EDEC;color:#4b5c5e;}
.dk-chip.blue {background:#DDEBFA;color:#1f4f8a;}
.dk-colhead {display:flex;align-items:center;gap:8px;font-weight:700;font-size:14px;
  color:#132B2D;padding:6px 2px 8px;border-bottom:2px solid rgba(19,43,45,.08);margin-bottom:10px;}
.dk-colhead.await {border-bottom-color:#F0A634;}
.dk-badge {background:#132B2D;color:#fff;border-radius:999px;padding:0 8px;font-size:11px;}
.dk-colhead.await .dk-badge {background:#F0A634;color:#132B2D;}
.dk-empty {color:#8a9a9b;font-size:13px;padding:10px 4px;}
.dk-panel {background:#ECE5DD;border-radius:12px;padding:12px;min-height:380px;}
.dk-bubble {max-width:78%;padding:8px 12px;border-radius:12px;font-size:14px;margin:4px 0;
  box-shadow:0 1px 1px rgba(0,0,0,.08);word-wrap:break-word;white-space:pre-wrap;}
.dk-row {display:flex;flex-direction:column;}
.dk-row.cust {align-items:flex-end;}
.dk-row.agent {align-items:flex-start;}
.dk-bubble.cust {background:#DCF8C6;border-bottom-right-radius:3px;}
.dk-bubble.agent {background:#fff;border-bottom-left-radius:3px;}
.dk-sub {font-size:11px;color:#6b7c7d;margin:0 4px 6px;}
.dk-agent-card {background:#fff;border-radius:12px;padding:14px;text-align:center;
  border:2px solid transparent;box-shadow:0 1px 4px rgba(19,43,45,.08);}
.dk-agent-card.active {border-color:#F0A634;background:#FFF7E8;}
.dk-agent-card .t {font-weight:700;font-size:15px;color:#132B2D;}
.dk-agent-card .s {font-size:12px;color:#6b7c7d;margin-top:4px;}
.dk-dot {display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;}
.dk-dot.on {background:#2fb344;} .dk-dot.off {background:#b9c4c4;}
.dk-topline {font-size:14px;color:#2b3f41;margin-bottom:10px;}
</style>
"""


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(s: object) -> str:
    return html.escape("" if s is None else str(s))


def chip(text: str, tone: str = "grey") -> str:
    return f'<span class="dk-chip {tone}">{esc(text)}</span>'


def dot(on: bool, label: str) -> str:
    return f'<span class="dk-dot {"on" if on else "off"}"></span>{esc(label)}'


def bubbles_html(messages: list[dict], show_sub: bool = True) -> str:
    """WhatsApp-style transcript: customer right (green), agent left (white)."""
    parts = ['<div class="dk-panel">']
    if not messages:
        parts.append('<div class="dk-empty">No messages yet. Say salaam to start.</div>')
    for m in messages:
        side = "cust" if m.get("direction") == "in" else "agent"
        parts.append(f'<div class="dk-row {side}"><div class="dk-bubble {side}">{esc(m.get("text"))}</div>')
        if side == "agent" and show_sub:
            bits = []
            if m.get("state_after"):
                bits.append(chip(m["state_after"], "blue"))
            if m.get("reason"):
                bits.append(esc(m["reason"]))
            if m.get("source"):
                bits.append(f"· {esc(m['source'])}")
            if bits:
                parts.append(f'<div class="dk-sub">{" ".join(bits)}</div>')
        parts.append("</div>")
    parts.append("</div>")
    return "".join(parts)
