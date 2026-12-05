"""In-memory stand-in for the home-chef store helpers (contract in docs/briefs/10).

Only used while store.Store lacks the new helpers. Delete at integration.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent.parent
MENU_PATH = HERE / "demo" / "menu.json"

DEFAULT_MENU: dict = {
    "shop": {"name": "Amna's Kitchen", "signature": "- Amna's Kitchen"},
    "rules": {
        "negotiation.style": "bundle_first", "negotiation.max_discount_pct": 10,
        "negotiation.max_rounds": 3, "delivery.areas": {"Gulshan": 150, "Clifton": 250, "DHA": 250},
        "delivery.pickup_allowed": True, "kitchen.hours": "11:00-22:00",
        "kitchen.buffer_minutes": 15, "kitchen.max_parallel_orders": 4,
        "chat.language": "roman_urdu", "chat.tone": "warm",
    },
    "items": [
        {"id": "biryani_chicken", "name": "Chicken Biryani", "description": "Sindhi style, slow cooked",
         "price": 550, "floor_price": 500, "prep_minutes": 40, "ingredients": ["chicken", "basmati", "yogurt"],
         "allergens": ["dairy"], "add_ons": [{"name": "Raita", "price": 50}, {"name": "Shami", "price": 80}],
         "portions": ["single", "family (4)"], "daily_capacity": 20, "available_today": True},
        {"id": "haleem", "name": "Haleem", "description": "Beef haleem with garnish",
         "price": 450, "floor_price": 400, "prep_minutes": 30, "ingredients": ["beef", "wheat", "lentils"],
         "allergens": ["gluten"], "add_ons": [{"name": "Extra garnish", "price": 40}],
         "portions": ["single", "family (4)"], "daily_capacity": 15, "available_today": True},
        {"id": "nihari", "name": "Nihari", "description": "Overnight beef nihari",
         "price": 600, "floor_price": 550, "prep_minutes": 45, "ingredients": ["beef", "atta", "ghee"],
         "allergens": ["gluten"], "add_ons": [{"name": "Naan x2", "price": 60}],
         "portions": ["single"], "daily_capacity": 10, "available_today": False},
    ],
}


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class FakeStore:
    def __init__(self, path: str = "dukaan.sqlite"):
        self.path = path
        self._reset_tables()
        self.load_menu(MENU_PATH)

    # ---- internals -------------------------------------------------------
    def _reset_tables(self) -> None:
        self._menu: dict[str, dict] = {}
        self._rules: dict[str, Any] = {}
        self._convs: dict[int, dict] = {}
        self._msgs: list[dict] = []
        self._orders: dict[int, dict] = {}
        self._flags: list[dict] = []
        self._audit: list[dict] = []
        self._seq = {"conv": 0, "msg": 0, "order": 0, "flag": 0}

    def _next(self, k: str) -> int:
        self._seq[k] += 1
        return self._seq[k]

    # ---- menu & rules ----------------------------------------------------
    def load_menu(self, path) -> None:
        data = DEFAULT_MENU
        p = Path(path)
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                data = DEFAULT_MENU
        self._menu = {}
        for it in data.get("items", []):
            self.upsert_menu_item(dict(it))
        self._rules = dict(data.get("rules", {}))
        shop = data.get("shop", {})
        self._rules.setdefault("shop.name", shop.get("name", "Amna's Kitchen"))
        self._rules.setdefault("shop.signature", shop.get("signature", "- Amna's Kitchen"))

    def menu_items(self, available_only: bool = False) -> list[dict]:
        items = [dict(v) for v in self._menu.values()]
        if available_only:
            items = [i for i in items if i.get("available_today")]
        return items

    def menu_item(self, item_id: str) -> dict | None:
        v = self._menu.get(item_id)
        return dict(v) if v else None

    def upsert_menu_item(self, item: dict) -> int:
        item = dict(item)
        item.setdefault("id", item.get("name", "item").lower().replace(" ", "_"))
        item.setdefault("sold_today", self._menu.get(item["id"], {}).get("sold_today", 0))
        self._menu[item["id"]] = item
        return list(self._menu).index(item["id"]) + 1

    def rule(self, key: str, default: Any = None) -> Any:
        return self._rules.get(key, default)

    def set_rule(self, key: str, value: Any) -> None:
        self._rules[key] = value

    def all_rules(self) -> dict:
        return dict(self._rules)

    # ---- conversations ---------------------------------------------------
    def get_or_create_conversation(self, phone: str, name: str | None, channel: str) -> dict:
        for c in self._convs.values():
            if c["phone"] == phone and c["state"] not in ("closed",):
                if name and not c.get("name"):
                    c["name"] = name
                return self._conv_row(c)
        cid = self._next("conv")
        c = {"id": cid, "phone": phone, "name": name, "channel": channel, "state": "new",
             "customer_id": cid, "cart_json": [], "delivery_json": None, "rounds": 0,
             "last_text": "", "created_at": _now(), "updated_at": _now()}
        self._convs[cid] = c
        return self._conv_row(c)

    def _conv_row(self, c: dict) -> dict:
        r = dict(c)
        r["cart"] = r.get("cart_json") or []
        r["delivery"] = r.get("delivery_json") or {}
        return r

    def conversation(self, conversation_id: int) -> dict:
        return self._conv_row(self._convs[conversation_id])

    def conversations(self, state: str | None = None) -> list[dict]:
        if isinstance(state, (list, tuple)):
            rows = [self._conv_row(c) for c in self._convs.values() if c["state"] in state]
        else:
            rows = [self._conv_row(c) for c in self._convs.values() if state is None or c["state"] == state]
        rows.sort(key=lambda c: c["updated_at"], reverse=True)
        return rows

    def update_conversation(self, conversation_id: int, **fields: Any) -> None:
        c = self._convs[conversation_id]
        if "cart" in fields:
            fields["cart_json"] = fields.pop("cart")
        if "delivery" in fields:
            fields["delivery_json"] = fields.pop("delivery")
        c.update(fields)
        c["updated_at"] = _now()

    def add_message(self, conversation_id: int, direction: str, text: str, state_after: str | None = None,
                    reason: str | None = None, source: str | None = None) -> int:
        mid = self._next("msg")
        self._msgs.append({"id": mid, "conversation_id": conversation_id, "direction": direction,
                           "text": text, "state_after": state_after, "reason": reason, "source": source,
                           "ts": _now(), "created_at": _now()})
        c = self._convs.get(conversation_id)
        if c is not None:
            c["last_text"] = text
            c["updated_at"] = _now()
            if state_after:
                c["state"] = state_after
        return mid

    def set_customer_name(self, customer_id: int, name: str) -> None:
        for c in self._convs.values():
            if c.get("customer_id") == customer_id:
                c["name"] = name

    def messages(self, conversation_id: int, limit: int = 10) -> list[dict]:
        rows = [dict(m) for m in self._msgs if m["conversation_id"] == conversation_id]
        return rows[-limit:]

    # ---- orders ----------------------------------------------------------
    def create_order(self, conversation_id: int, customer_id: int, items: list[dict], total: int,
                     floor_total: int) -> int:
        oid = self._next("order")
        conv = self._convs.get(conversation_id, {})
        self._orders[oid] = {"id": oid, "conversation_id": conversation_id, "customer_id": customer_id,
                             "customer_name": conv.get("name"), "phone": conv.get("phone"),
                             "items": [dict(i) for i in items], "total": total, "floor_total": floor_total,
                             "status": "awaiting_chef", "eta_minutes": None, "ready_at": None, "note": "",
                             "delivery_json": conv.get("delivery_json"),
                             "created_at": _now(), "updated_at": _now()}
        for i in items:
            m = self._menu.get(i.get("item_id"))
            if m is not None:
                m["sold_today"] = m.get("sold_today", 0) + int(i.get("qty", 1))
        return oid

    def orders(self, status: str | None = None) -> list[dict]:
        rows = [dict(o) for o in self._orders.values() if status is None or o["status"] == status]
        rows.sort(key=lambda o: o["updated_at"], reverse=True)
        return rows

    def order(self, order_id: int) -> dict:
        return dict(self._orders[order_id])

    def update_order(self, order_id: int, **fields: Any) -> None:
        o = self._orders[order_id]
        o.update(fields)
        o["updated_at"] = _now()

    # ---- flags & audit ---------------------------------------------------
    def add_flag(self, conversation_id: int, kind: str, evidence: Any) -> int:
        fid = self._next("flag")
        self._flags.append({"id": fid, "conversation_id": conversation_id, "kind": kind,
                            "evidence": evidence, "status": "open", "created_at": _now()})
        return fid

    def flags(self, status: str | None = "open") -> list[dict]:
        return [dict(f) for f in self._flags if status is None or f["status"] == status]

    def audit(self, agent: str, action: str, entity: str, entity_id: int | None, reason: str) -> None:
        self._audit.append({"id": len(self._audit) + 1, "ts": _now(), "agent": agent, "action": action,
                            "entity": entity, "entity_id": entity_id, "reason": reason})

    def audit_rows(self, limit: int = 50) -> list[dict]:
        return [dict(r) for r in self._audit[-limit:]][::-1]

    def today_counts(self) -> dict:
        return {
            "conversations": len(self._convs),
            "orders": len(self._orders),
            "chef_actions": sum(1 for r in self._audit if r["agent"] == "chef"),
            "auto_replies": sum(1 for m in self._msgs if m["direction"] == "out" and m.get("source") != "chef"),
        }

    def reset_demo(self) -> None:
        self._reset_tables()
        self.load_menu(MENU_PATH)
        seeds = sorted((HERE / "demo" / "conversations").glob("seed_*.json"))
        for p in seeds:
            try:
                self._replay_seed(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                continue

    def _replay_seed(self, seed: dict) -> None:
        """Best-effort replay of {"phone","name","messages":[{"direction","text","state_after"}]}."""
        conv = self.get_or_create_conversation(seed.get("phone", "0300-0000000"), seed.get("name"), "seed")
        for m in seed.get("messages", []):
            self.add_message(conv["id"], m.get("direction", "in"), m.get("text", ""),
                             state_after=m.get("state_after"), reason=m.get("reason"), source="seed")
