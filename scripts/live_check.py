"""Run the 3 demo days against live Gemini and print what the agents decided."""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import agents  # noqa: E402
from store import Store  # noqa: E402

print("llm_available:", agents.llm_available())
probe = agents.llm_json('Return JSON {"ok": true, "lang": "<language of the user text>"}',
                        "wo blue wala medium 2 piece bhej dein")
print("probe:", probe)

s = Store(":memory:")
s.seed_products(json.load(open(ROOT / "demo/catalogue.json", encoding="utf-8")))
days = int(sys.argv[1]) if len(sys.argv) > 1 else 3
for d in range(1, days + 1):
    s.add_events(d, json.load(open(ROOT / f"demo/day_{d}.json", encoding="utf-8")))
    print(f"\n== day {d} ==", agents.run_event_tick(s, d))
    for e in s.events(d):
        print(f"  #{e['id']:<2} {str(e['sender_name'] or e['sender_phone']):<14} {e['classification']:<13} "
              f"{e['confidence']:.2f} {e['reply_mode'] or '-':<5} {e['reply_status'] or '-'}")
        if e["reply_text"]:
            print("      ->", e["reply_text"][:160])
    out = agents.run_day_tick(s, d)
    print("  pending:", len(s.orders("pending_confirm")), "flags:", [(f["kind"], f["severity"]) for f in s.flags()])
    print("  brief:\n   ", out["brief"].replace("\n", "\n    "))
fallbacks = [a for a in s.audit_rows(None, 1000) if "fallback" in (a["reason"] or "")]
print("\nfallback audit rows:", len(fallbacks))
for a in fallbacks[:5]:
    print("  ", a["reason"][:140])
