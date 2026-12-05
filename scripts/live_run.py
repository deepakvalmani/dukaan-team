"""Replay demo/conversations/demo_script.json through the REAL LLM and print
every reply, state, guards and source, then confirm the order with ETA 45.

Exit 1 if any turn fell back to the heuristic path, so we know before going
on stage whether the Gemini key still has quota.

    python scripts/live_run.py [--db live_run.sqlite] [--file demo/conversations/demo_script.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(ROOT / "demo" / "conversations" / "demo_script.json"))
    ap.add_argument("--menu", default=str(ROOT / "demo" / "menu.json"))
    ap.add_argument("--db", default=str(ROOT / "live_run.sqlite"))
    ap.add_argument("--eta", type=int, default=45)
    args = ap.parse_args()

    try:
        import customer_agent  # noqa: F401
        from store import Store
    except ImportError as e:
        print(f"FAIL: cannot import agent/store ({e}). Is customer_agent.py merged?")
        return 1
    if not hasattr(Store, "load_menu"):
        print("FAIL: store.Store has no load_menu yet.")
        return 1

    if os.path.exists(args.db):
        os.remove(args.db)
    store = Store(args.db)
    store.load_menu(args.menu)

    messages = json.loads(Path(args.file).read_text(encoding="utf-8"))
    fallbacks = 0
    last = None
    print(f"== live run: {Path(args.file).name} ({len(messages)} messages)\n")
    for i, m in enumerate(messages, 1):
        print(f"[{i}] customer ({m.get('name') or m['phone']}): {m['text']}")
        try:
            r = customer_agent.handle_inbound(store, m["phone"], m.get("name"), m["text"], channel="sim")
        except Exception as e:  # noqa: BLE001
            print(f"    !! handle_inbound raised {type(e).__name__}: {e}")
            return 1
        last = r
        src = r.get("source", "?")
        if not str(src).startswith("llm"):
            fallbacks += 1
        print(f"    agent : {r.get('reply')!r}")
        print(f"    state : {r.get('state')}   guards: {r.get('guards')}   source: {src}")
        print(f"    reason: {r.get('reason')}\n")

    order_id = (last or {}).get("order_id")
    if order_id is None:
        pending = store.orders(status="awaiting_chef")
        order_id = pending[-1]["id"] if pending else None
    if order_id is None:
        print("FAIL: no order reached the chef; cannot run chef_decide.")
        return 1
    out = customer_agent.chef_decide(store, order_id, "confirm", eta_minutes=args.eta)
    print(f"== chef confirm eta {args.eta} -> state {out.get('state')}")
    print(f"   to customer: {out.get('customer_message')!r}")
    order = store.order(order_id)
    print(f"   order #{order_id}: status={order.get('status')} ready_at={order.get('ready_at')}")

    if fallbacks:
        print(f"\nFAIL: {fallbacks}/{len(messages)} turns used the fallback path (quota?).")
        return 1
    print("\nOK: every turn answered by the LLM.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
