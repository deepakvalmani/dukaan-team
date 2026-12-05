"""Run the demo script live (real Gemini) and print every reply, state, guard and source.
Usage: python scripts/live_turns.py [demo/conversations/demo_script.json]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import customer_agent as c  # noqa: E402
from store import Store  # noqa: E402

path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "demo" / "conversations" / "demo_script.json"
s = Store(":memory:")
s.load_menu(ROOT / "demo" / "menu.json")
last = None
for m in json.loads(path.read_text(encoding="utf-8")):
    last = c.handle_inbound(s, m["phone"], m.get("name"), m["text"])
    print(f"> {m['text']}")
    print(f"  [{last['state']}] guards={last['guards']} source={last['source']}")
    print("  " + last["reply"].replace("\n", "\n  "))
if last and last.get("order_id"):
    d = c.chef_decide(s, last["order_id"], "confirm", eta_minutes=45)
    print("CHEF confirm ->", d["customer_message"])
