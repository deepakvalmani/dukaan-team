"""Build vercel-app/demo/snapshot.json: the state of Amna's Kitchen after a few demo chats.

Runs the demo seeds through the real agent on a throwaway SQLite store with the LLM disabled
(heuristic path, deterministic), then exports menu, customers, conversations, messages, orders
and audit with timestamps as minutes-before-now offsets. `shops.create_demo_shop` replays it
into a fresh Mongo shop.  Run from the repo root:  python scripts/make_demo_snapshot.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import customer_agent  # noqa: E402
from store import Store  # noqa: E402

OUT = ROOT / "vercel-app" / "demo" / "snapshot.json"
NOW = datetime(2026, 12, 5, 17, 30)

# What the model would answer for Ali's three lines (same canned replies as tests/test_flow.py);
# the guards still run on them, so the floor fix and the delivery fee come from code.
ALI_CANNED = [
    {"next_state": "negotiating", "reply": "2 plates 1100. 900 mushkil, Raita free + 1000?",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 450, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": None}, "requested_time": None, "offer_price": 450, "reason": "lowball"},
    {"next_state": "collecting_details", "reply": "Done! Aapka naam?",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 500, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": "delivery", "area": "Gulshan", "address": "Gulshan block 6"}, "requested_time": "8 baje",
     "offer_price": None, "reason": "details"},
    {"next_state": "ready_for_chef", "reply": "Shukriya Ali!",
     "cart": [{"item_id": "biryani_chicken", "qty": 2, "unit_price": 500, "add_ons": [{"name": "Raita", "price": 0}]}],
     "delivery": {"mode": "delivery", "area": "Gulshan", "address": "Gulshan block 6"}, "requested_time": "8 baje",
     "offer_price": None, "customer_name": "Ali", "reason": "complete"},
]

SCRIPTS = [
    # (file of lines or inline lines, confirm the order at the end?, canned model replies or None)
    ("demo/conversations/seed_confirmed.json", True, None),  # Sara: daal chawal, confirmed by the chef (heuristic)
    ([{"phone": "+923215550123", "name": None, "text": "biryani kitne ki hai? 2 plate chahiye, 900 mein do do"},
      {"phone": "+923215550123", "name": None, "text": "theek hai, Gulshan block 6, 8 baje"},
      {"phone": "+923215550123", "name": None, "text": "Ali"}], False, ALI_CANNED),  # Ali: waiting for the chef
    ([{"phone": "+923009998877", "name": "Bilal", "text": "haleem hai aaj? 3 portion 1000 mein"}], False, None),
]

_canned: list = []


def _llm(*a, **k):
    if _canned:
        return _canned.pop(0)
    raise RuntimeError("LLM disabled for the snapshot")


def main() -> None:
    customer_agent.agents.llm_json = _llm
    customer_agent.now_fn = lambda: NOW
    with tempfile.TemporaryDirectory() as tmp:
        s = Store(Path(tmp) / "snap.sqlite")
        s.load_menu(ROOT / "demo" / "menu.json")
        for src, confirm, canned in SCRIPTS:
            lines = json.loads((ROOT / src).read_text(encoding="utf-8")) if isinstance(src, str) else src
            _canned[:] = list(canned or [])
            for m in lines:
                customer_agent.handle_inbound(s, m["phone"], m.get("name"), m["text"], channel="sim")
            if confirm:
                for o in s.orders("awaiting_chef"):
                    if o["phone"] == lines[-1]["phone"]:
                        customer_agent.chef_decide(s, o["id"], "confirm", eta_minutes=40)

        customers = s.q("SELECT * FROM customers ORDER BY id")
        convs = s.q("SELECT * FROM conversations ORDER BY id")
        msgs = s.q("SELECT * FROM messages ORDER BY id")
        orders = s.q("SELECT * FROM chef_orders ORDER BY id")
        audit = s.q("SELECT * FROM audit ORDER BY id")

        cust_key = {c["id"]: f"u{i + 1}" for i, c in enumerate(customers)}
        conv_key = {c["id"]: f"c{i + 1}" for i, c in enumerate(convs)}
        n_msgs = len(msgs)

        snapshot = {
            "shop": s.all_rules(),
            "menu": s.menu_items(),
            "customers": [{"key": cust_key[c["id"]], "phone": c["phone"], "name": c["name"],
                           "orders_count": c["orders_count"]} for c in customers],
            "conversations": [{
                "key": conv_key[c["id"]], "customer": cust_key[c["customer_id"]], "channel": c["channel"],
                "state": c["state"], "cart": json.loads(c["cart_json"] or "[]"), "agreed_total": c["agreed_total"],
                "floor_total": c["floor_total"], "delivery": json.loads(c["delivery_json"] or "{}"),
                "requested_time": c["requested_time"], "rounds": c["rounds"], "last_offer": c["last_offer"],
                "agent_paused": c.get("agent_paused") or 0, "chef_note": c["chef_note"] or "",
                "ts_offset_min": (len(convs) - i) * 25,
            } for i, c in enumerate(convs)],
            "messages": [{
                "conv": conv_key[m["conversation_id"]], "direction": m["direction"], "text": m["text"],
                "state_after": m["state_after"], "reason": m["reason"], "source": m["source"],
                "ts_offset_min": (n_msgs - i) * 3,
            } for i, m in enumerate(msgs)],
            "orders": [{
                "key": f"o{i + 1}", "conv": conv_key[o["conversation_id"]], "customer": cust_key[o["customer_id"]],
                "items": json.loads(o["items_json"] or "[]"), "total": o["total"], "floor_total": o["floor_total"],
                "status": o["status"], "eta_minutes": o["eta_minutes"], "ready_at": o["ready_at"],
                "decision_note": o["decision_note"] or "", "ts_offset_min": (len(orders) - i) * 20,
                "decided_offset_min": (len(orders) - i) * 20 - 5 if o["decided_at"] else None,
            } for i, o in enumerate(orders)],
            "audit": [{"agent": a["agent"], "action": a["action"], "target_type": a["entity"],
                       "target_id": a["entity_id"], "reason": a["reason"],
                       "ts_offset_min": (len(audit) - i) * 2} for i, a in enumerate(audit)],
        }
        s.conn.close()  # Windows cannot delete the temp dir while SQLite holds the file
    for item in snapshot["menu"]:
        item.pop("remaining", None)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(convs)} conversations, {len(msgs)} messages, "
          f"{len(orders)} orders ({[o['status'] for o in orders]}), {len(audit)} audit rows")


if __name__ == "__main__":
    main()
