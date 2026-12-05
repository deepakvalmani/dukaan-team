"""MongoDB store for KaamCrew accounts. One database, every document carries shop_id.

`MongoStore` owns the client and the cross-shop collections (users, shops, sessions).
`MongoStore.for_shop(shop_id)` returns a `ShopStore` with the same method names and
return shapes as the SQLite `Store`, bound to one shop, so `customer_agent` runs unchanged.

Rule keys contain dots ("chat.language"), so `shops.rules` is always read and written as a
whole dict; never addressed with a dotted `$set` path.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument


ACTIVE_STATES = ("new", "browsing", "asking", "building_cart", "negotiating", "collecting_details",
                 "ready_for_chef", "awaiting_chef")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def item_id(name: str) -> str:
    """Menu item id from a name: ascii slug, or a short hash when the name has no ascii letters (Urdu)."""
    base = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    if base:
        return base
    return "item_" + hashlib.sha1((name or "").strip().encode("utf-8")).hexdigest()[:8]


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
        db.sessions.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
        db.menu_items.create_index([("shop_id", ASCENDING), ("item_id", ASCENDING)], unique=True)
        db.customers.create_index([("shop_id", ASCENDING), ("phone", ASCENDING)], unique=True)
        db.conversations.create_index([("shop_id", ASCENDING), ("updated_at", DESCENDING)])
        db.messages.create_index([("conversation_id", ASCENDING), ("seq", ASCENDING)])
        db.chef_orders.create_index([("shop_id", ASCENDING), ("status", ASCENDING)])
        db.audit.create_index([("shop_id", ASCENDING), ("seq", DESCENDING)])
        db.rate_limits.create_index([("key", ASCENDING)], unique=True)
        db.rate_limits.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)

    def for_shop(self, shop_id: str) -> "ShopStore":
        return ShopStore(self, str(shop_id))

    def rate_limit_hit(self, key: str, limit: int, window_s: int, now: datetime) -> bool:
        """Fixed window per key: True when this call is past `limit` hits inside `window_s` seconds."""
        doc = self.db.rate_limits.find_one({"key": key})
        if not doc or doc.get("expires_at") is None or doc["expires_at"] <= now:
            self.db.rate_limits.replace_one(
                {"key": key}, {"key": key, "count": 1, "expires_at": now + timedelta(seconds=window_s)}, upsert=True)
            return False
        doc = self.db.rate_limits.find_one_and_update({"key": key}, {"$inc": {"count": 1}},
                                                      return_document=ReturnDocument.AFTER)
        return int(doc.get("count", 0)) > limit

    def next_seq(self, shop_id: str, name: str) -> int:
        """Per-shop integer counter stored on the shop document (audit_seq, conv_seq, ...)."""
        doc = self.db.shops.find_one_and_update(
            {"_id": _oid(shop_id)}, {"$inc": {name: 1}},
            return_document=ReturnDocument.AFTER, projection={name: 1})
        return int((doc or {}).get(name, 1))

    def reserve_seq(self, shop_id: str, name: str, n: int) -> int:
        """Reserve `n` consecutive values of a counter in one round trip; returns the first one."""
        if n <= 0:
            return 0
        doc = self.db.shops.find_one_and_update(
            {"_id": _oid(shop_id)}, {"$inc": {name: int(n)}},
            return_document=ReturnDocument.AFTER, projection={name: 1})
        return int((doc or {}).get(name, n)) - int(n) + 1


class ShopStore:
    """Everything a chef's shop owns: menu, rules, customers, conversations, orders, audit."""

    def __init__(self, root: MongoStore, shop_id: str):
        self.root = root
        self.db = root.db
        self.shop_id = shop_id
        self.now_fn = None  # auth.bind sets the shop-local clock; timestamps are written in it

    def _ts(self) -> str:
        if self.now_fn:
            return self.now_fn().replace(microsecond=0).isoformat()
        return _now_iso()

    def _today(self) -> str:
        return self._ts()[:10]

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

    @staticmethod
    def _menu_doc(item: dict, sold: int = 0) -> dict:
        return {
            "name": item["name"], "description": item.get("description", ""),
            "price": int(item["price"]), "floor_price": int(item.get("floor_price", item["price"])),
            "prep_minutes": int(item.get("prep_minutes", 30)),
            "ingredients": list(item.get("ingredients", [])), "allergens": list(item.get("allergens", [])),
            "add_ons": list(item.get("add_ons", [])), "portions": list(item.get("portions", [])),
            "daily_capacity": int(item.get("daily_capacity", 20)),
            "sold_today": int(item.get("sold_today", sold)),
            "available_today": bool(item.get("available_today", True)),
        }

    def upsert_menu_item(self, item: dict) -> str:
        iid = item.get("id") or item_id(item["name"])
        key = {"shop_id": self.shop_id, "item_id": iid}
        existing = self.db.menu_items.find_one(key, {"sold_today": 1})
        sold = int(existing["sold_today"]) if existing else 0
        self.db.menu_items.update_one(key, {"$set": self._menu_doc(item, sold)}, upsert=True)
        return iid

    def insert_menu(self, items: list[dict]) -> None:
        """One round trip for a fresh shop's whole menu (no per-item upsert)."""
        docs = []
        for item in items:
            docs.append({"shop_id": self.shop_id, "item_id": item.get("id") or item_id(item["name"]),
                         **self._menu_doc(item)})
        if docs:
            self.db.menu_items.insert_many(docs)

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

    def delete_menu_item(self, item_id: str) -> bool:
        res = self.db.menu_items.delete_one({"shop_id": self.shop_id, "item_id": item_id})
        return res.deleted_count > 0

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

    # ---------- customers ----------
    def upsert_customer(self, phone: str, name: str | None) -> dict:
        key = {"shop_id": self.shop_id, "phone": phone}
        ts = self._ts()
        update: dict = {"$set": {"last_seen_at": ts},
                        "$setOnInsert": {"shop_id": self.shop_id, "phone": phone, "first_seen_at": ts,
                                         "orders_count": 0, "notes": ""}}
        if name:
            update["$set"]["name"] = name
        else:
            update["$setOnInsert"]["name"] = phone
        return self.db.customers.find_one_and_update(key, update, upsert=True, return_document=ReturnDocument.AFTER)

    def _customer(self, customer_id: Any) -> dict:
        return self.db.customers.find_one({"_id": _oid(customer_id)}) or {}

    def _customers_by_id(self, ids: list) -> dict[str, dict]:
        oids = list({_oid(i) for i in ids if i})
        if not oids:
            return {}
        return {str(c["_id"]): c for c in self.db.customers.find({"_id": {"$in": oids}})}

    def _rows_with_customers(self, rows: list[dict]) -> list[dict]:
        """Attach phone/name to many rows with ONE customers query instead of one per row."""
        cmap = self._customers_by_id([r.get("customer_id") for r in rows])
        out = []
        for r in rows:
            r = dict(r)
            r["id"] = str(r.pop("_id"))
            r.pop("shop_id", None)
            c = cmap.get(str(r.get("customer_id")), {})
            r["phone"] = c.get("phone")
            r["name"] = c.get("name")
            out.append(r)
        return out

    def set_customer_name(self, customer_id: Any, name: str) -> None:
        self.db.customers.update_one({"_id": _oid(customer_id)}, {"$set": {"name": name}})

    def customer_history(self, phone: str) -> dict:
        cust = self.db.customers.find_one({"shop_id": self.shop_id, "phone": phone}, {"_id": 1})
        if not cust:
            return {"orders": 0, "last": None}
        rows = self.db.chef_orders.find({"shop_id": self.shop_id, "customer_id": str(cust["_id"]),
                                         "status": {"$in": ["confirmed", "delivered"]}}).sort("seq", DESCENDING).limit(5)
        past = [{"items": r.get("items", []), "total": r.get("total"), "at": r.get("created_at")} for r in rows]
        return {"orders": len(past), "last": past[0] if past else None}

    def customers(self) -> list[dict]:
        done_by: dict[str, list[dict]] = {}
        for o in self.db.chef_orders.find({"shop_id": self.shop_id, "status": {"$in": ["confirmed", "delivered"]}},
                                          {"customer_id": 1, "total": 1, "created_at": 1}):
            done_by.setdefault(str(o.get("customer_id")), []).append(o)
        out = []
        for c in self.db.customers.find({"shop_id": self.shop_id}):
            done = done_by.get(str(c["_id"]), [])
            c["id"] = str(c.pop("_id"))
            c.pop("shop_id", None)
            c["total_spent"] = sum(int(o.get("total") or 0) for o in done)
            c["last_order_at"] = max((o.get("created_at") or "" for o in done), default=None)
            out.append(c)
        out.sort(key=lambda c: (-int(c.get("orders_count") or 0), str(c.get("name") or "")))
        return out

    # ---------- conversations ----------
    def _conv_row(self, r: dict) -> dict:
        r = dict(r)
        r["id"] = str(r.pop("_id"))
        r.pop("shop_id", None)
        c = self._customer(r.get("customer_id"))
        r["phone"] = c.get("phone")
        r["name"] = c.get("name")
        return r

    def get_or_create_conversation(self, phone: str, name: str | None = None, channel: str = "sim") -> dict:
        cust = self.upsert_customer(phone, name)
        cid = str(cust["_id"])
        row = self.db.conversations.find_one({"shop_id": self.shop_id, "customer_id": cid,
                                              "state": {"$in": list(ACTIVE_STATES)}}, sort=[("seq", DESCENDING)])
        if row:
            return self._conv_row(row)
        ts = self._ts()
        doc = {"shop_id": self.shop_id, "seq": self.root.next_seq(self.shop_id, "conv_seq"),
               "customer_id": cid, "channel": channel, "state": "new", "cart": [], "agreed_total": 0,
               "floor_total": 0, "delivery": {}, "requested_time": None, "rounds": 0, "last_offer": None,
               "agent_paused": 0, "chef_note": "", "created_at": ts, "updated_at": ts}
        res = self.db.conversations.insert_one(doc)
        return self.conversation(res.inserted_id)

    def conversation(self, conversation_id: Any) -> dict | None:
        r = self.db.conversations.find_one({"_id": _oid(conversation_id), "shop_id": self.shop_id})
        return self._conv_row(r) if r else None

    def conversations(self, state: str | list | tuple | None = None) -> list[dict]:
        q: dict = {"shop_id": self.shop_id}
        if state is not None:
            q["state"] = {"$in": [state] if isinstance(state, str) else list(state)}
        return self._rows_with_customers(list(self.db.conversations.find(q).sort("updated_at", DESCENDING)))

    def update_conversation(self, conversation_id: Any, **fields: Any) -> None:
        fields["updated_at"] = self._ts()
        self.db.conversations.update_one({"_id": _oid(conversation_id), "shop_id": self.shop_id}, {"$set": fields})

    def set_paused(self, conversation_id: Any, paused: bool) -> None:
        self.update_conversation(conversation_id, agent_paused=1 if paused else 0)
        self.audit("chef", "take_over" if paused else "hand_back", "conversation", str(conversation_id),
                   "chef is replying personally" if paused else "agent resumes")

    # ---------- messages ----------
    def add_message(self, conversation_id: Any, direction: str, text: str, state_after: str | None = None,
                    reason: str | None = None, source: str | None = None) -> str:
        res = self.db.messages.insert_one({
            "shop_id": self.shop_id, "conversation_id": str(conversation_id),
            "seq": self.root.next_seq(self.shop_id, "msg_seq"), "ts": self._ts(), "direction": direction,
            "text": text, "state_after": state_after, "reason": reason, "source": source})
        return str(res.inserted_id)

    def messages(self, conversation_id: Any, limit: int = 10) -> list[dict]:
        rows = list(self.db.messages.find({"conversation_id": str(conversation_id)})
                    .sort("seq", DESCENDING).limit(int(limit)))
        for r in rows:
            r["id"] = str(r.pop("_id"))
            r.pop("shop_id", None)
        return list(reversed(rows))

    def last_messages(self, conversation_ids: list[str]) -> dict[str, str]:
        """{conversation_id: text of its latest message} in one query."""
        ids = [str(i) for i in conversation_ids]
        if not ids:
            return {}
        out: dict[str, str] = {}
        for m in self.db.messages.find({"shop_id": self.shop_id, "conversation_id": {"$in": ids}},
                                       {"conversation_id": 1, "text": 1, "seq": 1}).sort("seq", DESCENDING):
            out.setdefault(m["conversation_id"], m.get("text") or "")
            if len(out) == len(ids):
                break
        return out

    # ---------- chef orders ----------
    def create_order(self, conversation_id: Any, customer_id: Any, items: list[dict], total: int,
                     floor_total: int = 0) -> str:
        res = self.db.chef_orders.insert_one({
            "shop_id": self.shop_id, "seq": self.root.next_seq(self.shop_id, "order_seq"),
            "conversation_id": str(conversation_id), "customer_id": str(customer_id), "items": list(items),
            "total": int(total), "floor_total": int(floor_total), "status": "awaiting_chef",
            "eta_minutes": None, "ready_at": None, "created_at": self._ts(), "decided_at": None,
            "decision_note": ""})
        self.db.customers.update_one({"_id": _oid(customer_id)}, {"$inc": {"orders_count": 1}})
        return str(res.inserted_id)

    def _order_row(self, r: dict) -> dict:
        r = dict(r)
        r["id"] = str(r.pop("_id"))
        r.pop("shop_id", None)
        c = self._customer(r.get("customer_id"))
        r["phone"] = c.get("phone")
        r["name"] = c.get("name")
        return r

    def orders(self, status: str | None = None) -> list[dict]:
        q: dict = {"shop_id": self.shop_id}
        if status:
            q["status"] = status
        return self._rows_with_customers(list(self.db.chef_orders.find(q).sort("seq", DESCENDING)))

    def order(self, order_id: Any) -> dict | None:
        r = self.db.chef_orders.find_one({"_id": _oid(order_id), "shop_id": self.shop_id})
        return self._order_row(r) if r else None

    def update_order(self, order_id: Any, **fields: Any) -> None:
        if not fields:
            return
        self.db.chef_orders.update_one({"_id": _oid(order_id), "shop_id": self.shop_id}, {"$set": fields})

    def mark_delivered(self, order_id: Any) -> None:
        self.update_order(order_id, status="delivered", decided_at=self._ts())
        o = self.order(order_id)
        if o:
            self.update_conversation(o["conversation_id"], state="closed")
        self.audit("chef", "delivered", "order", str(order_id), "handed to customer")

    # ---------- flags ----------
    def add_flag(self, conversation_id: Any, kind: str, evidence: Any) -> str:
        res = self.db.conv_flags.insert_one({
            "shop_id": self.shop_id, "conversation_id": str(conversation_id), "kind": kind,
            "evidence": evidence, "status": "open", "created_at": self._ts()})
        return str(res.inserted_id)

    def flags(self, status: str | None = "open") -> list[dict]:
        q: dict = {"shop_id": self.shop_id}
        if status:
            q["status"] = status
        rows = list(self.db.conv_flags.find(q).sort("created_at", DESCENDING))
        for r in rows:
            r["id"] = str(r.pop("_id"))
            r.pop("shop_id", None)
        return rows

    # ---------- reports ----------
    def today_counts(self) -> dict:
        today = {"$regex": f"^{self._today()}"}
        return {
            "conversations": self.db.conversations.count_documents({"shop_id": self.shop_id, "updated_at": today}),
            "orders": self.db.chef_orders.count_documents({"shop_id": self.shop_id, "created_at": today}),
            "chef_actions": self.db.audit.count_documents({"shop_id": self.shop_id, "agent": "chef", "ts": today}),
            "auto_replies": self.db.messages.count_documents({"shop_id": self.shop_id, "direction": "out",
                                                              "source": {"$ne": "chef"}, "ts": today}),
        }

    def day_report(self, orders: list[dict] | None = None, convs: list[dict] | None = None,
                   counts: dict | None = None) -> dict:
        """Today's numbers in the shop's local day; 'awaiting' counts every open order whatever its age.
        Callers that already hold orders/conversations/counts pass them in to save round trips."""
        today = self._today()
        all_orders = self.orders() if orders is None else orders
        orders = [o for o in all_orders if str(o.get("created_at") or "").startswith(today)]
        done = [o for o in orders if o["status"] in ("confirmed", "delivered")]
        revenue = sum(int(o["total"]) for o in done)
        floor = sum(int(o.get("floor_total") or 0) for o in done)
        items: dict[str, int] = {}
        for o in done:
            for line in o.get("items", []):
                k = line.get("name") or line.get("item_id")
                items[k] = items.get(k, 0) + int(line.get("qty", 1))
        top = sorted(items.items(), key=lambda kv: -kv[1])[:5]
        convs = [c for c in (self.conversations() if convs is None else convs) if str(c.get("updated_at") or "").startswith(today)]
        counts = self.today_counts() if counts is None else counts
        lowballs = self.db.audit.count_documents({"shop_id": self.shop_id, "agent": "guard",
                                                  "reason": {"$regex": "floor"}, "ts": {"$regex": f"^{today}"}})
        return {
            "chats": len(convs), "orders": len(orders), "confirmed": len(done),
            "awaiting": sum(1 for o in all_orders if o["status"] == "awaiting_chef"),
            "rejected": sum(1 for o in orders if o["status"] == "rejected"),
            "delivered": sum(1 for o in orders if o["status"] == "delivered"),
            "blocked": sum(1 for c in convs if c["state"] == "blocked"),
            "revenue": revenue, "above_floor": revenue - floor, "lowballs_held": lowballs,
            "chef_taps": counts["chef_actions"], "auto_replies": counts["auto_replies"], "top_items": top,
        }

    def clear_chats(self) -> None:
        q = {"shop_id": self.shop_id}
        for name in ("conversations", "messages", "chef_orders", "conv_flags", "audit", "customers"):
            self.db[name].delete_many(q)

    # ---------- audit ----------
    def audit(self, agent: str, action: str, target_type: str, target_id: Any, reason: str) -> None:
        self.db.audit.insert_one({
            "shop_id": self.shop_id, "seq": self.root.next_seq(self.shop_id, "audit_seq"),
            "ts": self._ts(), "agent": agent, "action": action, "target_type": target_type,
            "target_id": target_id, "reason": reason,
        })

    def audit_rows(self, limit: int = 50) -> list[dict]:
        rows = []
        for r in self.db.audit.find({"shop_id": self.shop_id}).sort("seq", DESCENDING).limit(int(limit)):
            r.pop("_id", None)
            r["id"] = r.get("seq")
            rows.append(r)
        return rows
