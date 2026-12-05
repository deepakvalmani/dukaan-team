"""End-to-end smoke check against a running KaamCrew app (local or deployed).

    python scripts/e2e_demo.py                      # http://localhost:8000
    python scripts/e2e_demo.py https://app.vercel.app

Creates a demo kitchen, checks the seeded state, runs Sana's three-line order through the
assistant, confirms it as the chef, and prints OK with the order total. Exit code 1 on failure.
"""
from __future__ import annotations

import sys

import httpx

SANA_LINES = ["biryani kitne ki hai? 2 plate chahiye, 900 mein do do", "theek hai, Gulshan block 6, 8 baje", "Ahmed"]


def fail(msg: str) -> None:
    print(f"FAIL: {msg}")
    sys.exit(1)


def main(base: str) -> None:
    base = base.rstrip("/")
    with httpx.Client(base_url=base, timeout=60, follow_redirects=False) as c:
        r = c.post("/auth/demo")
        if r.status_code != 303 or "kc_session" not in c.cookies:
            fail(f"demo login: {r.status_code}")
        state = c.get("/api/state", headers={"Accept": "application/json"})
        if state.status_code != 200:
            fail(f"/api/state: {state.status_code}")
        s = state.json()
        awaiting = [o for o in s["orders"] if o["status"] == "awaiting_chef"]
        if len(awaiting) != 1:
            fail(f"expected 1 awaiting order in the demo, got {len(awaiting)}")
        csrf = c.get("/api/csrf", headers={"Accept": "application/json"}).json()["csrf"]
        h = {"X-CSRF": csrf}
        phone = "0300-e2e-0001"
        for line in SANA_LINES:
            r = c.post("/api/chat", json={"phone": phone, "name": "Sana", "text": line}, headers=h)
            if r.status_code != 200:
                fail(f"/api/chat {r.status_code}: {r.text[:200]}")
            print(f"  Sana: {line}\n  Agent: {r.json().get('reply', '')[:120]}")
        s = c.get("/api/state", headers={"Accept": "application/json"}).json()
        mine = [o for o in s["orders"] if o["status"] == "awaiting_chef" and o.get("phone") == phone]
        if not mine:
            mine = [o for o in s["orders"] if o["status"] == "awaiting_chef" and o["id"] not in {a["id"] for a in awaiting}]
        if len(mine) != 1:
            fail(f"expected Sana's order awaiting the chef, got {len(mine)}")
        order = mine[0]
        r = c.post("/api/decide", json={"order_id": order["id"], "decision": "confirm", "eta_minutes": 40}, headers=h)
        if r.status_code != 200 or r.json().get("state") != "confirmed":
            fail(f"/api/decide {r.status_code}: {r.text[:200]}")
        print(f"OK  order confirmed, total Rs {order['total']}  ({base})")


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000")
    except httpx.HTTPError as exc:
        fail(f"connection: {exc}")
