"""Plain-language labels for the dashboard (copied from the Streamlit ui/styles.py and app.py)."""
from __future__ import annotations

STATE_LABELS = {
    "new": "new", "browsing": "browsing menu", "asking": "asking a question", "building_cart": "building order",
    "negotiating": "negotiating price", "collecting_details": "getting delivery details", "ready_for_chef": "sent to you",
    "awaiting_chef": "waiting for you", "confirmed": "confirmed", "rejected": "declined", "closed": "done",
    "blocked": "blocked", "countered": "countered", "delivered": "delivered",
}
CHIP_COLORS = {
    "negotiating": "blue", "collecting_details": "blue", "awaiting_chef": "amber", "ready_for_chef": "amber",
    "confirmed": "green", "delivered": "green", "rejected": "red", "blocked": "red", "countered": "amber",
}
AGENT_LABELS = {"customer_agent": "Customer Agent", "guard": "Guard", "chef": "You", "system": "System"}
ACTIONS = {
    "reply": "replied", "handoff": "sent order to you", "enforce": "applied rule", "block": "blocked chat",
    "confirm": "confirmed order", "counter": "sent counter", "reject": "declined order", "delivered": "marked delivered",
    "take_over": "took over chat", "hand_back": "handed back to assistant", "edit_menu": "edited menu",
    "edit_rules": "edited rules", "edit_profile": "edited profile", "seed_error": "seed problem",
}
DEMO_LINES = ["biryani kitne ki hai? 2 plate chahiye, 900 mein do do", "theek hai, Gulshan block 6, 8 baje", "Ahmed"]
NEGOTIATING_STATES = ["browsing", "asking", "building_cart", "negotiating", "collecting_details", "new"]


def pretty_state(state: str | None) -> str:
    return STATE_LABELS.get(state or "", str(state or "").replace("_", " "))


_REPHRASE = [("payload", "chat"), ("bundle_first", "bundle-first"), ("hand off to chef", "sent to you"),
             ("handoff to chef", "sent to you"), ("the chef", "you"), ("chef", "you"), ("sweetener", "extra"),
             ("cart state", "order"), ("cart", "order"), ("_", " ")]


def humanise(row: dict) -> dict:
    """One audit row as the chef reads it: who, what, why (same rules as the dashboard script)."""
    reason = str(row.get("reason") or "")
    if row.get("action") == "reply" and "->" in reason:
        parts = reason.split(";")
        tail = ";".join(parts[2:]).strip().split(" | guards:")[0]
        reason = tail or pretty_state(parts[0].split("->")[-1].strip())
    for a, b in _REPHRASE:
        reason = reason.replace(a, b)
    agent = str(row.get("agent") or "")
    ts = str(row.get("ts") or "").replace("T", " ")
    return {"id": row.get("id"), "agent": agent, "who": AGENT_LABELS.get(agent, agent.replace("_", " ")),
            "what": ACTIONS.get(row.get("action") or "", str(row.get("action") or "").replace("_", " ")),
            "why": reason, "time": ts[11:16] if len(ts) >= 16 and ts[4:5] == "-" else ts}


UI = {"states": STATE_LABELS, "chips": CHIP_COLORS, "agents": AGENT_LABELS, "actions": ACTIONS,
      "demo_lines": DEMO_LINES, "negotiating": NEGOTIATING_STATES}
