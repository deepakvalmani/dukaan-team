"""MongoDB store for KaamCrew accounts. One database, every document carries shop_id.

`MongoStore` owns the client and the cross-shop collections (users, shops, sessions).
`MongoStore.for_shop(shop_id)` returns a `ShopStore` with the same method names and
return shapes as the SQLite `Store`, bound to one shop, so `customer_agent` runs unchanged.

Rule keys contain dots ("chat.language"), so `shops.rules` is always read and written as a
whole dict; never addressed with a dotted `$set` path.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _oid(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(str(value))
    except Exception:
        return value


class MongoStore:
    def __init__(self, client: MongoClient, db_name: str = "kaamcrew"):
        self.client = client
        self.db = client[db_name]

    def ensure_indexes(self) -> None:
        db = self.db
        db.shops.create_index([("slug", ASCENDING)], unique=True)
        db.users.create_index([("google_sub", ASCENDING)], unique=True, sparse=True)
        db.users.create_index([("email", ASCENDING)])
        db.sessions.create_index([("token_hash", ASCENDING)], unique=True)
        db.menu_items.create_index([("shop_id", ASCENDING), ("item_id", ASCENDING)], unique=True)
        db.customers.create_index([("shop_id", ASCENDING), ("phone", ASCENDING)], unique=True)
        db.conversations.create_index([("shop_id", ASCENDING), ("updated_at", DESCENDING)])
        db.messages.create_index([("conversation_id", ASCENDING), ("seq", ASCENDING)])
        db.chef_orders.create_index([("shop_id", ASCENDING), ("status", ASCENDING)])
        db.audit.create_index([("shop_id", ASCENDING), ("seq", DESCENDING)])
        db.rate_limits.create_index([("key", ASCENDING)], unique=True)

    def for_shop(self, shop_id: str) -> "ShopStore":
        return ShopStore(self, str(shop_id))

    def next_seq(self, shop_id: str, name: str) -> int:
        """Per-shop integer counter stored on the shop document (audit_seq, conv_seq, ...)."""
        doc = self.db.shops.find_one_and_update(
            {"_id": _oid(shop_id)}, {"$inc": {name: 1}},
            return_document=ReturnDocument.AFTER, projection={name: 1})
        return int((doc or {}).get(name, 1))


class ShopStore:
    """Everything a chef's shop owns: menu, rules, customers, conversations, orders, audit."""

    def __init__(self, root: MongoStore, shop_id: str):
        self.root = root
        self.db = root.db
        self.shop_id = shop_id

    # ---------- shop document ----------
    def shop(self) -> dict | None:
        return self.db.shops.find_one({"_id": _oid(self.shop_id)})

    def _set_shop(self, **fields: Any) -> None:
        self.db.shops.update_one({"_id": _oid(self.shop_id)}, {"$set": fields})

    # ---------- menu ----------
    def load_menu(self, path: str | Path) -> None:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        shop = data.get("shop", {})
        if shop.get("name"):
            self.set_rule("shop.name", shop["name"])
        if shop.get("signature"):
            self.set_rule("chat.signature", shop["signature"])
        if shop.get("hours"):
            self.set_rule("kitchen.hours", shop["hours"])
        rules = self.all_rules()
        rules.update(data.get("rules") or {})
        self._set_shop(rules=rules)
        for item in data.get("items", []):
            self.upsert_menu_item(item)

    def upsert_menu_item(self, item: dict) -> str:
        iid = item.get("id") or item["name"].lower().replace(" ", "_")
        key = {"shop_id": self.shop_id, "item_id": iid}
        existing = self.db.menu_items.find_one(key, {"sold_today": 1})
        sold = int(existing["sold_today"]) if existing else 0
        doc = {
            "name": item["name"], "description": item.get("description", ""),
            "price": int(item["price"]), "floor_price": int(item.get("floor_price", item["price"])),
            "prep_minutes": int(item.get("prep_minutes", 30)),
            "ingredients": list(item.get("ingredients", [])), "allergens": list(item.get("allergens", [])),
            "add_ons": list(item.get("add_ons", [])), "portions": list(item.get("portions", [])),
            "daily_capacity": int(item.get("daily_capacity", 20)),
            "sold_today": int(item.get("sold_today", sold)),
            "available_today": bool(item.get("available_today", True)),
        }
        self.db.menu_items.update_one(key, {"$set": doc}, upsert=True)
        return iid

    @staticmethod
    def _menu_row(r: dict) -> dict:
        r = dict(r)
        r.pop("_id", None)
        r.pop("shop_id", None)
        r["id"] = r.pop("item_id")
        r["remaining"] = max(0, int(r.get("daily_capacity", 0)) - int(r.get("sold_today", 0)))
        return r

    def menu_items(self, available_only: bool = False) -> list[dict]:
        q: dict = {"shop_id": self.shop_id}
        if available_only:
            q["available_today"] = True
        return [self._menu_row(r) for r in self.db.menu_items.find(q).sort("name", ASCENDING)]

    def menu_item(self, item_id: str) -> dict | None:
        r = self.db.menu_items.find_one({"shop_id": self.shop_id, "item_id": item_id})
        return self._menu_row(r) if r else None

    def set_available(self, item_id: str, available: bool) -> None:
        self.db.menu_items.update_one({"shop_id": self.shop_id, "item_id": item_id},
                                      {"$set": {"available_today": bool(available)}})
        self.audit("chef", "edit_menu", "menu_item", 0, f"{item_id} {'back on' if available else 'sold out'}")

    def adjust_sold(self, item_id: str, delta: int) -> None:
        key = {"shop_id": self.shop_id, "item_id": item_id}
        r = self.db.menu_items.find_one(key, {"sold_today": 1})
        if r is None:
            return
        self.db.menu_items.update_one(key, {"$set": {"sold_today": max(0, int(r.get("sold_today", 0)) + int(delta))}})

    def reset_sold_if_new_day(self, today: str) -> None:
        shop = self.shop() or {}
        if shop.get("sold_reset_day") == today:
            return
        self.db.menu_items.update_many({"shop_id": self.shop_id}, {"$set": {"sold_today": 0}})
        self._set_shop(sold_reset_day=today)

    # ---------- rules ----------
    def all_rules(self) -> dict[str, Any]:
        shop = self.db.shops.find_one({"_id": _oid(self.shop_id)}, {"rules": 1}) or {}
        return dict(shop.get("rules") or {})

    def rule(self, key: str, default: Any = None) -> Any:
        return self.all_rules().get(key, default)

    def set_rule(self, key: str, value: Any) -> None:
        rules = self.all_rules()
        rules[key] = value
        self._set_shop(rules=rules)

    # ---------- audit ----------
    def audit(self, agent: str, action: str, target_type: str, target_id: Any, reason: str) -> None:
        self.db.audit.insert_one({
            "shop_id": self.shop_id, "seq": self.root.next_seq(self.shop_id, "audit_seq"),
            "ts": _now_iso(), "agent": agent, "action": action, "target_type": target_type,
            "target_id": target_id, "reason": reason,
        })

    def audit_rows(self, limit: int = 50) -> list[dict]:
        rows = []
        for r in self.db.audit.find({"shop_id": self.shop_id}).sort("seq", DESCENDING).limit(int(limit)):
            r.pop("_id", None)
            r["id"] = r.get("seq")
            rows.append(r)
        return rows
