"""CSS and HTML helpers for the chef dashboard (design pass v2)."""
from __future__ import annotations

import html
from datetime import datetime

import streamlit as st

INK = "#132B2D"
ACCENT = "#F0A634"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, select {
  font-family: 'Plus Jakarta Sans', -apple-system, 'Segoe UI', sans-serif !important; }
.stApp { background: #EEF3F1; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stToolbar"], .stDeployButton, #MainMenu, footer { display: none !important; }
.block-container { padding-top: 0.6rem !important; padding-bottom: 2rem; max-width: 1400px; }
[data-testid="stSidebar"] { background: #132B2D; }
[data-testid="stSidebar"] * { color: #E7EFEE !important; }
[data-testid="stSidebar"] .stButton > button { background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.18); }
[data-testid="stSidebar"] .stButton > button:hover { background: rgba(240,166,52,.25); border-color: #F0A634; }

/* ---- top bar ---- */
.dk-top { display:flex; align-items:center; justify-content:space-between; gap:16px;
  background: linear-gradient(120deg, #132B2D 0%, #1C4042 60%, #235052 100%);
  color:#fff; border-radius:18px; padding:16px 22px; margin-bottom:14px;
  box-shadow: 0 10px 30px rgba(19,43,45,.18); }
.dk-brand { display:flex; align-items:center; gap:14px; }
.dk-logo { width:46px; height:46px; border-radius:14px; background:#F0A634; color:#132B2D;
  display:flex; align-items:center; justify-content:center; font-weight:800; font-size:22px;
  box-shadow: inset 0 -3px 0 rgba(0,0,0,.15); }
.dk-brand .t { font-size:20px; font-weight:800; letter-spacing:-.2px; line-height:1.1; }
.dk-brand .s { font-size:12px; opacity:.75; margin-top:2px; }
.dk-pills { display:flex; gap:8px; flex-wrap:wrap; justify-content:flex-end; }
.dk-pill { display:inline-flex; align-items:center; gap:7px; font-size:12px; font-weight:600;
  padding:6px 11px; border-radius:999px; background:rgba(255,255,255,.10); border:1px solid rgba(255,255,255,.14); }
.dk-pill .d { width:8px; height:8px; border-radius:50%; background:#8aa0a1; }
.dk-pill .d.on { background:#3DDC84; box-shadow:0 0 0 4px rgba(61,220,132,.18); }
.dk-pill .d.warn { background:#F0A634; }

/* ---- KPI strip ---- */
.dk-kpis { display:grid; grid-template-columns: repeat(4, 1fr); gap:12px; margin-bottom:6px; }
.dk-kpi { background:#fff; border-radius:16px; padding:14px 16px; border:1px solid rgba(19,43,45,.06);
  box-shadow:0 1px 3px rgba(19,43,45,.06); position:relative; overflow:hidden; }
.dk-kpi:before { content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:var(--c,#F0A634); }
.dk-kpi .n { font-size:28px; font-weight:800; color:#132B2D; letter-spacing:-.5px; line-height:1; }
.dk-kpi .l { font-size:12px; color:#6b7c7d; margin-top:6px; font-weight:600; text-transform:uppercase; letter-spacing:.4px; }
.dk-kpi .h { font-size:12px; color:#2b3f41; margin-top:4px; }

/* ---- tabs ---- */
[data-testid="stTabs"] [role="tablist"] { gap:4px; border-bottom:none; background:#E1E9E6; padding:4px; border-radius:12px; width:fit-content; }
[data-testid="stTabs"] [role="tab"] { border-radius:9px; padding:6px 16px; font-weight:600; color:#3f5254; }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background:#fff; color:#132B2D; box-shadow:0 1px 3px rgba(19,43,45,.12); }
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [data-baseweb="tab-border"] { display:none; }

/* ---- buttons ---- */
.stButton > button { border-radius:10px; font-weight:600; border:1px solid rgba(19,43,45,.14); background:#fff; color:#132B2D; }
.stButton > button:hover { border-color:#F0A634; color:#132B2D; background:#FFF7E8; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] { background:#F0A634; border:none; color:#132B2D; }
.stButton > button[kind="primary"]:hover { background:#f5b955; }

/* ---- board ---- */
.dk-colhead { display:flex; align-items:center; justify-content:space-between; font-weight:700; font-size:13px;
  text-transform:uppercase; letter-spacing:.6px; color:#3f5254; padding:10px 12px; margin-bottom:10px;
  border-radius:12px; background:#fff; border-top:4px solid var(--c,#9fb3b4); box-shadow:0 1px 3px rgba(19,43,45,.06); }
.dk-badge { background:#EEF3F1; color:#132B2D; border-radius:999px; padding:1px 9px; font-size:12px; font-weight:800; }
.dk-colhead.await { background:#FFF4DF; color:#7a4b00; }
.dk-colhead.await .dk-badge { background:#F0A634; color:#132B2D; }
.dk-card { background:#fff; border-radius:16px; padding:14px 14px 12px; margin-bottom:10px;
  box-shadow:0 1px 3px rgba(19,43,45,.07); border:1px solid rgba(19,43,45,.06); transition: box-shadow .15s; }
.dk-card:hover { box-shadow:0 6px 18px rgba(19,43,45,.12); }
.dk-card.await { border:1.5px solid #F0A634; box-shadow:0 8px 24px rgba(240,166,52,.22); background:linear-gradient(180deg,#FFFBF3,#fff); }
.dk-card .head { display:flex; align-items:center; gap:10px; }
.dk-av { width:36px; height:36px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  font-weight:800; font-size:14px; color:#fff; flex:none; }
.dk-card .name { font-weight:700; font-size:15px; color:#132B2D; line-height:1.1; }
.dk-card .phone { color:#8a9a9b; font-size:11px; margin-top:2px; }
.dk-card .price { margin-left:auto; text-align:right; }
.dk-card .price .v { font-weight:800; font-size:17px; color:#132B2D; }
.dk-card .price .f { font-size:10px; color:#8a9a9b; }
.dk-card .items { font-size:13px; color:#2b3f41; margin:10px 0 8px; font-weight:500; }
.dk-card .chips { display:flex; flex-wrap:wrap; gap:4px; }
.dk-card .meta { display:flex; justify-content:space-between; font-size:12px; color:#6b7c7d; margin-top:8px; }
.dk-card .last { font-size:12px; color:#3f5254; margin-top:8px; padding:7px 9px; background:#F3F6F5; border-radius:8px;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; border-left:3px solid #D5DEDC; }
.dk-card.await .last { background:#FFF4DF; border-left-color:#F0A634; }
.dk-pulse { display:inline-block; width:8px; height:8px; border-radius:50%; background:#F0A634; margin-right:6px;
  box-shadow:0 0 0 0 rgba(240,166,52,.6); animation: dkpulse 1.4s infinite; }
@keyframes dkpulse { 0%{box-shadow:0 0 0 0 rgba(240,166,52,.6)} 70%{box-shadow:0 0 0 8px rgba(240,166,52,0)} 100%{box-shadow:0 0 0 0 rgba(240,166,52,0)} }
.dk-chip { display:inline-block; border-radius:999px; padding:2px 9px; font-size:11px; font-weight:700; line-height:16px; }
.dk-chip.green { background:#DFF5E3; color:#1b6b34; }
.dk-chip.amber { background:#FDEBC8; color:#8a5a00; }
.dk-chip.red { background:#FBE0DD; color:#9b2a1f; }
.dk-chip.grey { background:#E8EDEC; color:#4b5c5e; }
.dk-chip.blue { background:#DDEBFA; color:#1f4f8a; }
.dk-chip.ink { background:#132B2D; color:#fff; }
.dk-empty { color:#8a9a9b; font-size:13px; padding:22px 10px; text-align:center; border:1.5px dashed #D5DEDC; border-radius:14px; background:rgba(255,255,255,.5); }

/* ---- chat ---- */
.dk-chatwrap { border-radius:18px; overflow:hidden; box-shadow:0 8px 28px rgba(19,43,45,.14); border:1px solid rgba(19,43,45,.08); }
.dk-chathead { background:#075E54; color:#fff; padding:10px 14px; display:flex; align-items:center; gap:10px; }
.dk-chathead .n { font-weight:700; font-size:14px; }
.dk-chathead .s { font-size:11px; opacity:.8; }
.dk-chathead .r { margin-left:auto; font-size:11px; opacity:.85; }
.dk-panel { background-color:#E5DDD5;
  background-image: radial-gradient(rgba(255,255,255,.35) 1px, transparent 1px), radial-gradient(rgba(19,43,45,.05) 1px, transparent 1px);
  background-size: 22px 22px, 22px 22px; background-position: 0 0, 11px 11px;
  padding:14px 14px 10px; min-height:420px; max-height:520px; overflow-y:auto; }
.dk-day { text-align:center; margin:2px 0 10px; }
.dk-day span { background:#fff; color:#5b6b6c; font-size:11px; padding:3px 10px; border-radius:8px; box-shadow:0 1px 1px rgba(0,0,0,.08); }
.dk-row { display:flex; flex-direction:column; margin:3px 0; }
.dk-row.cust { align-items:flex-end; }
.dk-row.agent { align-items:flex-start; }
.dk-bubble { max-width:80%; padding:7px 10px 6px; border-radius:10px; font-size:14px; line-height:1.4; position:relative;
  box-shadow:0 1px 1px rgba(0,0,0,.10); word-wrap:break-word; white-space:pre-wrap; color:#111; }
.dk-bubble.cust { background:#DCF8C6; border-top-right-radius:2px; }
.dk-bubble.agent { background:#fff; border-top-left-radius:2px; }
.dk-bubble.chef { background:#FFF1D6; border-top-left-radius:2px; border:1px solid #F7D9A3; }
.dk-bubble .ts { display:block; text-align:right; font-size:10px; color:#7c8b8c; margin-top:3px; }
.dk-bubble .ts .tick { color:#4FC3F7; margin-left:3px; }
.dk-sub { font-size:11px; color:#4b5c5e; margin:2px 4px 6px; display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
.dk-sub .why { background:rgba(19,43,45,.06); padding:1px 8px; border-radius:6px; }
.dk-sub .src { color:#8a9a9b; }
.dk-sub .src.fb { color:#9b2a1f; font-weight:600; }

/* ---- activity ---- */
.dk-flow { display:flex; align-items:stretch; gap:10px; margin:6px 0 16px; }
.dk-node { flex:1; background:#fff; border-radius:16px; padding:14px 16px; border:2px solid transparent;
  box-shadow:0 1px 3px rgba(19,43,45,.07); position:relative; }
.dk-node.active { border-color:#F0A634; background:linear-gradient(180deg,#FFF7E8,#fff); box-shadow:0 8px 20px rgba(240,166,52,.2); }
.dk-node .k { font-size:11px; color:#8a9a9b; font-weight:700; text-transform:uppercase; letter-spacing:.5px; }
.dk-node .t { font-size:16px; font-weight:800; color:#132B2D; margin-top:2px; }
.dk-node .s { font-size:12px; color:#5b6b6c; margin-top:4px; }
.dk-arrow { align-self:center; color:#9fb3b4; font-size:20px; font-weight:800; }
.dk-log { background:#fff; border-radius:14px; border:1px solid rgba(19,43,45,.06); overflow:hidden; }
.dk-logrow { display:grid; grid-template-columns: 64px 120px 110px 1fr; gap:10px; padding:9px 14px; font-size:13px;
  border-bottom:1px solid #EEF3F1; align-items:center; }
.dk-logrow:last-child { border-bottom:none; }
.dk-logrow .t { color:#8a9a9b; font-size:12px; font-variant-numeric: tabular-nums; }
.dk-logrow .a { font-weight:700; }
.dk-logrow .a.customer_agent { color:#1f4f8a; } .dk-logrow .a.guard { color:#9b2a1f; } .dk-logrow .a.chef { color:#8a5a00; }
.dk-logrow .r { color:#3f5254; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }

/* ---- menu ---- */
.dk-menu { display:grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap:12px; }
.dk-item { background:#fff; border-radius:16px; padding:14px; border:1px solid rgba(19,43,45,.06); box-shadow:0 1px 3px rgba(19,43,45,.06); }
.dk-item.off { opacity:.55; }
.dk-item .n { font-weight:800; color:#132B2D; font-size:15px; display:flex; justify-content:space-between; }
.dk-item .p { color:#132B2D; font-weight:800; }
.dk-item .d { font-size:12px; color:#6b7c7d; margin:4px 0 8px; min-height:16px; }
.dk-item .row { display:flex; gap:6px; flex-wrap:wrap; }
.dk-bar { height:6px; background:#EEF3F1; border-radius:4px; margin-top:10px; overflow:hidden; }
.dk-bar i { display:block; height:100%; background:#F0A634; border-radius:4px; }
.dk-item .cap { font-size:11px; color:#8a9a9b; margin-top:4px; display:flex; justify-content:space-between; }
.dk-rules { display:flex; flex-wrap:wrap; gap:8px; }
.dk-rule { background:#fff; border-radius:10px; padding:6px 10px; font-size:12px; border:1px solid rgba(19,43,45,.08); }
.dk-rule b { color:#132B2D; }
.dk-h { font-size:13px; font-weight:800; color:#3f5254; text-transform:uppercase; letter-spacing:.6px; margin:14px 0 8px; }

/* ---- drawer ---- */
.dk-drawer { background:#fff; border-radius:18px; padding:16px 18px; border:1px solid rgba(19,43,45,.08); box-shadow:0 10px 30px rgba(19,43,45,.12); }
.dk-drawer .hd { display:flex; align-items:center; gap:12px; }
.dk-drawer .hd .n { font-weight:800; font-size:18px; color:#132B2D; }
.dk-drawer .hd .p { font-size:12px; color:#8a9a9b; }
.dk-cart { width:100%; border-collapse:collapse; font-size:13px; margin-top:6px; }
.dk-cart th { text-align:left; font-size:11px; color:#8a9a9b; text-transform:uppercase; letter-spacing:.4px; padding:6px 4px; border-bottom:1px solid #EEF3F1; }
.dk-cart td { padding:8px 4px; border-bottom:1px solid #F3F6F5; color:#132B2D; }
.dk-cart td.r, .dk-cart th.r { text-align:right; }
.dk-total { display:flex; align-items:center; justify-content:space-between; margin-top:10px; padding:10px 12px; background:#F3F6F5; border-radius:12px; }
.dk-total .v { font-weight:800; font-size:18px; color:#132B2D; }
.dk-msgbox { background:#DFF5E3; border:1px solid #bfe6c7; color:#1b6b34; border-radius:12px; padding:10px 12px; font-size:13px; margin:8px 0; }

/* ---- mobile-first / WhatsApp feel ---- */
.stButton > button, .stFormSubmitButton > button { min-height:44px; font-size:15px; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] { background:#25D366; color:#0b3d22; }
.stButton > button[kind="primary"]:hover { background:#1fbf5b; }
.dk-timeline { display:flex; gap:6px; margin:10px 0 4px; }
.dk-step { flex:1; text-align:center; font-size:11px; color:#8a9a9b; padding-top:8px; border-top:4px solid #E1E9E6; border-radius:3px; }
.dk-step.done { border-top-color:#25D366; color:#132B2D; font-weight:600; }
.dk-step .t { display:block; font-size:10px; color:#8a9a9b; font-weight:400; }
.dk-tpl { font-size:11px; color:#6b7c7d; margin:-4px 0 6px; }
@media (max-width: 900px) {
  .block-container { padding-left:.6rem !important; padding-right:.6rem !important; }
  .dk-top { flex-direction:column; align-items:flex-start; border-radius:0 0 18px 18px; margin:-0.6rem -.6rem 12px; padding:14px 16px; }
  .dk-pills { justify-content:flex-start; }
  .dk-kpis { grid-template-columns: repeat(2, 1fr); }
  .dk-kpi .n { font-size:24px; }
  [data-testid="stHorizontalBlock"] { flex-direction:column; }
  [data-testid="stHorizontalBlock"] > div { width:100% !important; flex:1 1 100% !important; }
  .dk-menu { grid-template-columns: 1fr !important; }
}
</style>
"""

AVATAR_COLORS = ["#1f4f8a", "#8a5a00", "#1b6b34", "#9b2a1f", "#5b3fa0", "#0b7285", "#a61e4d", "#2b8a3e"]


def inject() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(s: object) -> str:
    return html.escape("" if s is None else str(s))


def chip(text: str, tone: str = "grey") -> str:
    return f'<span class="dk-chip {tone}">{esc(text)}</span>'


STATE_LABELS = {
    "new": "new chat", "browsing": "browsing menu", "asking": "asking about items", "building_cart": "choosing items",
    "negotiating": "negotiating price", "collecting_details": "getting delivery details", "ready_for_chef": "ready for you",
    "awaiting_chef": "waiting for you", "confirmed": "confirmed", "rejected": "declined", "closed": "completed",
    "blocked": "blocked (suspicious)", "countered": "counter sent", "delivered": "delivered",
}
AGENT_LABELS = {"customer_agent": "Customer Agent", "guard": "Guard", "chef": "You", "system": "System", "owner": "You"}


def pretty_state(state: object) -> str:
    s = str(state or "")
    return STATE_LABELS.get(s, s.replace("_", " "))


def state_chip(state: object) -> str:
    s = str(state or "")
    tone = {"awaiting_chef": "amber", "ready_for_chef": "amber", "confirmed": "green", "delivered": "green",
            "rejected": "red", "blocked": "red", "closed": "grey"}.get(s, "blue")
    return chip(pretty_state(s), tone)


def dot(on: bool, label: str) -> str:
    return f'<span class="dk-dot {"on" if on else "off"}"></span>{esc(label)}'


def avatar(name: str | None, size: int = 36) -> str:
    n = (name or "?").strip()
    initials = "".join(w[0] for w in n.split()[:2]).upper() or "?"
    color = AVATAR_COLORS[sum(ord(c) for c in n) % len(AVATAR_COLORS)]
    return (f'<div class="dk-av" style="background:{color};width:{size}px;height:{size}px;'
            f'font-size:{int(size * .4)}px">{esc(initials)}</div>')


def pill(on: bool, label: str, warn: bool = False) -> str:
    cls = "on" if on else ("warn" if warn else "")
    return f'<span class="dk-pill"><span class="d {cls}"></span>{esc(label)}</span>'


def topbar(shop: str, pills_html: str, subtitle: str = "KaamCrew · Customer Agent for home chefs") -> str:
    return (f'<div class="dk-top"><div class="dk-brand"><div class="dk-logo">{esc(shop[:1])}</div>'
            f'<div><div class="t">{esc(shop)}</div><div class="s">{esc(subtitle)}</div></div></div>'
            f'<div class="dk-pills">{pills_html}</div></div>')


def kpis(items: list[tuple[str, object, str, str]]) -> str:
    """items: (label, number, hint, color)"""
    cells = "".join(f'<div class="dk-kpi" style="--c:{c}"><div class="n">{esc(n)}</div><div class="l">{esc(l)}</div>'
                    f'<div class="h">{esc(h)}</div></div>' for l, n, h, c in items)
    return f'<div class="dk-kpis">{cells}</div>'


def _hm(ts: object) -> str:
    try:
        return datetime.fromisoformat(str(ts).replace(" ", "T")).strftime("%H:%M")
    except Exception:
        return ""


def bubbles_html(messages: list[dict], show_sub: bool = True, header: tuple[str, str] | None = None) -> str:
    """WhatsApp-style transcript: customer right (green), agent left (white), chef amber."""
    parts = ['<div class="dk-chatwrap">']
    if header:
        name, phone = header
        parts.append(f'<div class="dk-chathead">{avatar(name, 34)}<div><div class="n">{esc(name)}</div>'
                     f'<div class="s">{esc(phone)} · online</div></div><div class="r">Customer Agent · live</div></div>')
    parts.append('<div class="dk-panel">')
    if not messages:
        parts.append('<div class="dk-empty" style="background:rgba(255,255,255,.7)">No messages yet. Say salaam to start.</div>')
    else:
        parts.append('<div class="dk-day"><span>Today</span></div>')
    for m in messages:
        direction = m.get("direction")
        if direction == "in":
            side, cls = "cust", "cust"
        elif m.get("source") == "chef":
            side, cls = "agent", "chef"
        else:
            side, cls = "agent", "agent"
        text = m.get("text") or ""
        if not text and m.get("state_after") == "blocked":
            text = "(no reply sent: blocked by guard)"
        tick = '<span class="tick">✓✓</span>' if side == "agent" else ""
        parts.append(f'<div class="dk-row {side}"><div class="dk-bubble {cls}">{esc(text)}'
                     f'<span class="ts">{_hm(m.get("ts"))}{tick}</span></div>')
        if side == "agent" and show_sub and cls != "chef":
            bits = []
            if m.get("state_after"):
                bits.append(state_chip(m["state_after"]))
            reason = str(m.get("reason") or "")
            reason = reason.split(" | guards:")[0].strip()
            if reason and reason not in ("hold", "empty"):
                bits.append(f'<span class="why">{esc(reason[:140])}</span>')
            src = str(m.get("source") or "")
            if src.startswith("fallback"):
                bits.append('<span class="src fb">offline mode</span>')
            if bits:
                parts.append(f'<div class="dk-sub">{"".join(bits)}</div>')
        parts.append("</div>")
    parts.append("</div></div>")
    return "".join(parts)
