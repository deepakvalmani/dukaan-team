"""SQLite store for the KaamCrew MVP. One file, no ORM.

Every write that matters goes through a helper that also logs an audit row,
so the UI can show *why* an agent did something.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY, name TEXT, variant TEXT, cost INTEGER, price INTEGER,
  stock INTEGER, reorder_point INTEGER DEFAULT 3, aliases TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS customers(
  id INTEGER PRIMARY KEY, phone TEXT UNIQUE, name TEXT, first_seen_day INTEGER,
  last_seen_day INTEGER, orders_count INTEGER DEFAULT 0, notes TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, day INTEGER, ts TEXT, sender_phone TEXT, sender_name TEXT,
  text TEXT, processed INTEGER DEFAULT 0, classification TEXT, confidence REAL,
  extracted TEXT, reply_text TEXT, reply_mode TEXT, reply_status TEXT);
CREATE TABLE IF NOT EXISTS orders(
  id INTEGER PRIMARY KEY, day INTEGER, customer_id INTEGER, status TEXT,
  items TEXT, total INTEGER, payment_method TEXT, source_event_id INTEGER UNIQUE,
  confidence REAL, deducted INTEGER DEFAULT 0, booked INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS flags(
  id INTEGER PRIMARY KEY, day INTEGER, event_id INTEGER UNIQUE, kind TEXT,
  severity TEXT, evidence TEXT, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS ledger(
  id INTEGER PRIMARY KEY, day INTEGER, kind TEXT, amount INTEGER,
  ref_type TEXT, ref_id INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS corrections(
  id INTEGER PRIMARY KEY, day INTEGER, entity TEXT, entity_id INTEGER,
  field TEXT, agent_value TEXT, owner_value TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, day INTEGER, agent TEXT, action TEXT, entity TEXT,
  entity_id INTEGER, reason TEXT);
CREATE TABLE IF NOT EXISTS briefs(day INTEGER PRIMARY KEY, text TEXT, sections TEXT);

-- ---- home-chef (v3) tables ----
CREATE TABLE IF NOT EXISTS menu_items(
  id TEXT PRIMARY KEY, name TEXT, description TEXT DEFAULT '', price INTEGER, floor_price INTEGER,
  prep_minutes INTEGER DEFAULT 30, ingredients_json TEXT DEFAULT '[]', allergens_json TEXT DEFAULT '[]',
  add_ons_json TEXT DEFAULT '[]', portions_json TEXT DEFAULT '[]', daily_capacity INTEGER DEFAULT 20,
  sold_today INTEGER DEFAULT 0, available_today INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS rules(key TEXT PRIMARY KEY, value_json TEXT);
CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY, customer_id INTEGER, channel TEXT DEFAULT 'sim', state TEXT DEFAULT 'new',
  cart_json TEXT DEFAULT '[]', agreed_total INTEGER DEFAULT 0, floor_total INTEGER DEFAULT 0,
  delivery_json TEXT DEFAULT '{}', requested_time TEXT, rounds INTEGER DEFAULT 0, last_offer INTEGER,
  created_at TEXT, updated_at TEXT, chef_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS messages(
  id INTEGER PRIMARY KEY, conversation_id INTEGER, ts TEXT, direction TEXT, text TEXT,
  state_after TEXT, reason TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS chef_orders(
  id INTEGER PRIMARY KEY, conversation_id INTEGER, customer_id INTEGER, items_json TEXT, total INTEGER,
  floor_total INTEGER DEFAULT 0, status TEXT DEFAULT 'awaiting_chef', eta_minutes INTEGER, ready_at TEXT,
  created_at TEXT, decided_at TEXT, decision_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS conv_flags(
  id INTEGER PRIMARY KEY, conversation_id INTEGER, kind TEXT, evidence TEXT, status TEXT DEFAULT 'open',
  created_at TEXT);
"""

# Home-chef rule defaults (spec v3 §8). store.rule(key) falls back to these.
DEFAULT_RULES: dict[str, Any] = {
    "shop.name": "Amna's Kitchen",
    "chat.templates": ["Aaj ka special: Chicken Biryani, Rs 550 per plate 🍛",
                       "Aaj kitchen band hai, kal zaroor! 🙏",
                       "Order ready hai, 10 min mein pohanch jayega 🛵"],
    "negotiation.style": "bundle_first",
    "negotiation.max_discount_pct": 10,
    "negotiation.max_rounds": 3,
    "negotiation.allow_free_addon_as_sweetener": True,
    "delivery.areas": {"Gulshan": 150, "Johar": 150, "DHA": 250, "Clifton": 250},
    "delivery.pickup_allowed": True,
    "kitchen.hours": "11:00-22:00",
    "kitchen.buffer_minutes": 15,
    "kitchen.max_parallel_orders": 4,
    "chat.language": "roman_urdu",
    "chat.tone": "warm",
    "chat.signature": "- Amna's Kitchen",
    "chat.greeting": "Assalam o alaikum! Amna's Kitchen mein khush aamdeed. Aaj kya khana pasand karenge?",
    "chat.outside_hours_message": "Kitchen 11 baje khulti hai, order note kar leti hoon.",
    "safety.block_patterns": ["otp", "account block", "verify", "click", "link", "advance payment", "pin"],
}

ACTIVE_STATES = ("new", "browsing", "asking", "building_cart", "negotiating", "collecting_details",
                 "ready_for_chef", "awaiting_chef")


def _now_iso() -> str:
    from datetime import datetime
    return datetime.now().replace(microsecond=0).isoformat()

DEFAULT_SETTINGS: dict[str, Any] = {
    "shop.name": "Amna's Lawn",
    "shop.delivery_fee": 200,
    "shop.delivery_text": "Karachi 2-3 din, baqi Pakistan 4-5 din",
    "shop.payment_methods": ["COD", "JazzCash", "Easypaisa", "Bank transfer"],
    "analyzer.order_confidence_threshold": 0.85,
    # reply mode per message type: auto | draft | off
    "customer.mode.price": "auto",
    "customer.mode.stock": "auto",
    "customer.mode.delivery_time": "auto",
    "customer.mode.payment": "auto",
    "customer.mode.order": "draft",
    "customer.mode.complaint": "draft",
    "customer.mode.bargain": "draft",
    "customer.mode.question": "draft",
    "customer.mode.chit_chat": "off",
    "customer.mode.scam": "off",
    "customer.mode.harassment": "off",
    "customer.signature": "- Amna's Lawn",
    "inventory.stockout_warning_days": 3,
    "finance.margin_alert_pct": 20,
    "finance.cod_pending_alert": 15000,
}


def _dumps(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False)


class Store:
    def __init__(self, path: str | Path = "dukaan.sqlite"):
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        self._migrate()

    def _migrate(self) -> None:
        """Add columns introduced after the first schema, for databases created earlier."""
        cols = {r["name"] for r in self.q("PRAGMA table_info(conversations)")}
        if "agent_paused" not in cols:
            self.x("ALTER TABLE conversations ADD COLUMN agent_paused INTEGER DEFAULT 0")

    # ---------- generic ----------
    def q(self, sql: str, params: Iterable = ()) -> list[dict]:
        cur = self.conn.execute(sql, tuple(params))
        return [dict(r) for r in cur.fetchall()]

    def one(self, sql: str, params: Iterable = ()) -> dict | None:
        rows = self.q(sql, params)
        return rows[0] if rows else None

    def x(self, sql: str, params: Iterable = ()) -> int:
        cur = self.conn.execute(sql, tuple(params))
        self.conn.commit()
        return cur.lastrowid

    # ---------- settings ----------
    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        if row:
            return json.loads(row["value"])
        return DEFAULT_SETTINGS.get(key, default)

    def set_setting(self, key: str, value: Any, day: int = 0, reason: str = "") -> None:
        self.x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, _dumps(value)))
        if reason:
            self.audit(day, "owner", "set_setting", "setting", 0, f"{key} = {value!r}: {reason}")

    def all_settings(self) -> dict[str, Any]:
        merged = dict(DEFAULT_SETTINGS)
        for r in self.q("SELECT key,value FROM settings"):
            merged[r["key"]] = json.loads(r["value"])
        return merged

    # ---------- audit ----------
    def audit(self, *args: Any) -> None:
        """New: audit(agent, action, entity, entity_id, reason). Legacy: audit(day, agent, ...)."""
        if len(args) == 6:
            day, agent, action, entity, entity_id, reason = args
        else:
            agent, action, entity, entity_id, reason = args
            day = 0
        self.x("INSERT INTO audit(day,agent,action,entity,entity_id,reason) VALUES(?,?,?,?,?,?)",
               (day, agent, action, entity, entity_id, reason))

    def audit_rows(self, limit: int = 50, day: int | None = None) -> list[dict]:
        if day is None:
            return self.q("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        return self.q("SELECT * FROM audit WHERE day=? ORDER BY id DESC LIMIT ?", (day, limit))

    # ---------- products ----------
    def seed_products(self, products: list[dict]) -> None:
        if self.one("SELECT 1 FROM products LIMIT 1"):
            return
        for p in products:
            self.x("INSERT INTO products(name,variant,cost,price,stock,reorder_point,aliases) VALUES(?,?,?,?,?,?,?)",
                   (p["name"], p.get("variant", ""), p["cost"], p["price"], p["stock"],
                    p.get("reorder_point", 3), _dumps(p.get("aliases", []))))

    def products(self) -> list[dict]:
        rows = self.q("SELECT * FROM products ORDER BY name, variant")
        for r in rows:
            r["aliases"] = json.loads(r["aliases"] or "[]")
        return rows

    def product(self, product_id: int) -> dict | None:
        r = self.one("SELECT * FROM products WHERE id=?", (product_id,))
        if r:
            r["aliases"] = json.loads(r["aliases"] or "[]")
        return r

    def find_product(self, text: str) -> dict | None:
        """Exact (case-insensitive) match on name+variant, name, or any alias."""
        t = (text or "").strip().lower()
        for p in self.products():
            names = {f"{p['name']} {p['variant']}".strip().lower(), p["name"].lower()}
            if t in names or t in [a.lower() for a in p["aliases"]]:
                return p
        return None

    def adjust_stock(self, product_id: int, delta: int, day: int, agent: str, reason: str) -> None:
        self.x("UPDATE products SET stock = stock + ? WHERE id=?", (delta, product_id))
        self.audit(day, agent, "adjust_stock", "product", product_id, f"{delta:+d}: {reason}")

    # ---------- customers ----------
    def upsert_customer(self, phone: str, name: str | None, day: int) -> dict:
        row = self.one("SELECT * FROM customers WHERE phone=?", (phone,))
        if row:
            self.x("UPDATE customers SET last_seen_day=?, name=COALESCE(?, name) WHERE id=?",
                   (day, name, row["id"]))
            return self.one("SELECT * FROM customers WHERE id=?", (row["id"],))
        cid = self.x("INSERT INTO customers(phone,name,first_seen_day,last_seen_day) VALUES(?,?,?,?)",
                     (phone, name or phone, day, day))
        return self.one("SELECT * FROM customers WHERE id=?", (cid,))

    def customers(self) -> list[dict]:
        return self.q("SELECT * FROM customers ORDER BY orders_count DESC, name")

    # ---------- events ----------
    def add_events(self, day: int, events: list[dict]) -> int:
        n = 0
        for e in events:
            exists = self.one("SELECT 1 FROM events WHERE day=? AND ts=? AND sender_phone=? AND text=?",
                              (day, e["ts"], e["sender_phone"], e["text"]))
            if exists:
                continue
            self.x("INSERT INTO events(day,ts,sender_phone,sender_name,text) VALUES(?,?,?,?,?)",
                   (day, e["ts"], e["sender_phone"], e.get("sender_name"), e["text"]))
            n += 1
        return n

    def unprocessed_events(self, day: int) -> list[dict]:
        return self.q("SELECT * FROM events WHERE day=? AND processed=0 ORDER BY id", (day,))

    def events(self, day: int) -> list[dict]:
        rows = self.q("SELECT * FROM events WHERE day=? ORDER BY id", (day,))
        for r in rows:
            r["extracted"] = json.loads(r["extracted"]) if r["extracted"] else None
        return rows

    def mark_event(self, event_id: int, classification: str, confidence: float, extracted: dict | None,
                   reply_text: str | None, reply_mode: str | None, reply_status: str | None) -> None:
        self.x("""UPDATE events SET processed=1, classification=?, confidence=?, extracted=?,
                  reply_text=?, reply_mode=?, reply_status=? WHERE id=?""",
               (classification, confidence, _dumps(extracted) if extracted else None,
                reply_text, reply_mode, reply_status, event_id))

    def set_reply_status(self, event_id: int, status: str, text: str | None = None, day: int = 0) -> None:
        if text is not None:
            self.x("UPDATE events SET reply_status=?, reply_text=? WHERE id=?", (status, text, event_id))
        else:
            self.x("UPDATE events SET reply_status=? WHERE id=?", (status, event_id))
        self.audit(day, "owner", "reply_" + status, "event", event_id, "owner action on draft")

    # ---------- orders ----------
    def add_order(self, day: int, customer_id: int, status: str, items: list[dict], total: int,
                  payment_method: str, source_event_id: int, confidence: float, agent: str, reason: str) -> int | None:
        if self.one("SELECT 1 FROM orders WHERE source_event_id=?", (source_event_id,)):
            return None
        oid = self.x("""INSERT INTO orders(day,customer_id,status,items,total,payment_method,source_event_id,confidence)
                        VALUES(?,?,?,?,?,?,?,?)""",
                     (day, customer_id, status, _dumps(items), total, payment_method, source_event_id, confidence))
        self.x("UPDATE customers SET orders_count = orders_count + 1 WHERE id=?", (customer_id,))
        self.audit(day, agent, "add_order", "order", oid, reason)
        return oid

    def legacy_orders(self, status: str | None = None) -> list[dict]:
        rows = (self.q("SELECT * FROM orders WHERE status=? ORDER BY id DESC", (status,)) if status
                else self.q("SELECT * FROM orders ORDER BY id DESC"))
        for r in rows:
            r["items"] = json.loads(r["items"] or "[]")
        return rows

    def update_order(self, order_id: int, *legacy: Any, **fields: Any) -> None:
        """New: update_order(order_id, **fields) on chef_orders.
        Legacy: update_order(order_id, day, agent, reason, **fields) on the old orders table."""
        if not fields:
            return
        if legacy:
            day, agent, reason = legacy
            if "items" in fields:
                fields["items"] = _dumps(fields["items"])
            sets = ", ".join(f"{k}=?" for k in fields)
            self.x(f"UPDATE orders SET {sets} WHERE id=?", (*fields.values(), order_id))
            self.audit(day, agent, "update_order", "order", order_id, reason)
            return
        if "items" in fields:
            fields["items_json"] = _dumps(fields.pop("items"))
        sets = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE chef_orders SET {sets} WHERE id=?", (*fields.values(), order_id))

    # ---------- flags ----------
    def add_flag(self, *args: Any) -> int | None:
        """New: add_flag(conversation_id, kind, evidence) -> conv_flags.
        Legacy: add_flag(day, event_id, kind, severity, evidence, agent, reason)."""
        if len(args) == 3:
            conversation_id, kind, evidence = args
            return self.x("INSERT INTO conv_flags(conversation_id,kind,evidence,created_at) VALUES(?,?,?,?)",
                          (conversation_id, kind, _dumps(evidence), _now_iso()))
        day, event_id, kind, severity, evidence, agent, reason = args
        if self.one("SELECT 1 FROM flags WHERE event_id=?", (event_id,)):
            return None
        fid = self.x("INSERT INTO flags(day,event_id,kind,severity,evidence) VALUES(?,?,?,?,?)",
                     (day, event_id, kind, severity, _dumps(evidence)))
        self.audit(day, agent, "add_flag", "flag", fid, reason)
        return fid

    def flags(self, status: str | None = "open") -> list[dict]:
        rows = (self.q("SELECT * FROM conv_flags WHERE status=? ORDER BY id DESC", (status,)) if status
                else self.q("SELECT * FROM conv_flags ORDER BY id DESC"))
        for r in rows:
            r["evidence"] = json.loads(r["evidence"] or "{}")
        return rows

    def set_flag_status(self, flag_id: int, status: str, day: int = 0) -> None:
        self.x("UPDATE conv_flags SET status=? WHERE id=?", (status, flag_id))
        self.audit("chef", "flag_" + status, "flag", flag_id, "chef action")

    # ======================================================================
    # Home-chef (v3): menu, rules, conversations, messages, chef orders
    # ======================================================================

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
        for k, v in (data.get("rules") or {}).items():
            self.set_rule(k, v)
        for item in data.get("items", []):
            self.upsert_menu_item(item)

    def upsert_menu_item(self, item: dict) -> str:
        iid = item.get("id") or item["name"].lower().replace(" ", "_")
        existing = self.one("SELECT sold_today FROM menu_items WHERE id=?", (iid,))
        sold = existing["sold_today"] if existing else 0
        self.x("""INSERT OR REPLACE INTO menu_items(id,name,description,price,floor_price,prep_minutes,
                  ingredients_json,allergens_json,add_ons_json,portions_json,daily_capacity,sold_today,available_today)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (iid, item["name"], item.get("description", ""), int(item["price"]),
                int(item.get("floor_price", item["price"])), int(item.get("prep_minutes", 30)),
                _dumps(item.get("ingredients", [])), _dumps(item.get("allergens", [])),
                _dumps(item.get("add_ons", [])), _dumps(item.get("portions", [])),
                int(item.get("daily_capacity", 20)), int(item.get("sold_today", sold)),
                1 if item.get("available_today", True) else 0))
        return iid

    def _menu_row(self, r: dict) -> dict:
        r["ingredients"] = json.loads(r.pop("ingredients_json") or "[]")
        r["allergens"] = json.loads(r.pop("allergens_json") or "[]")
        r["add_ons"] = json.loads(r.pop("add_ons_json") or "[]")
        r["portions"] = json.loads(r.pop("portions_json") or "[]")
        r["available_today"] = bool(r["available_today"])
        r["remaining"] = max(0, int(r["daily_capacity"]) - int(r["sold_today"]))
        return r

    def menu_items(self, available_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM menu_items" + (" WHERE available_today=1" if available_only else "") + " ORDER BY name"
        return [self._menu_row(r) for r in self.q(sql)]

    def menu_item(self, item_id: str) -> dict | None:
        r = self.one("SELECT * FROM menu_items WHERE id=?", (item_id,))
        return self._menu_row(r) if r else None

    def set_available(self, item_id: str, available: bool) -> None:
        """Sold-out toggle: the agent stops offering the item instantly."""
        self.x("UPDATE menu_items SET available_today=? WHERE id=?", (1 if available else 0, item_id))
        self.audit("chef", "edit_menu", "menu_item", 0, f"{item_id} {'back on' if available else 'sold out'}")

    def customer_history(self, phone: str) -> dict:
        """Customer memory: past confirmed/delivered orders for a phone, newest first."""
        rows = self.q("""SELECT o.items_json, o.total, o.created_at FROM chef_orders o JOIN customers c ON c.id=o.customer_id
                         WHERE c.phone=? AND o.status IN ('confirmed','delivered') ORDER BY o.id DESC LIMIT 5""", (phone,))
        past = [{"items": json.loads(r["items_json"] or "[]"), "total": r["total"], "at": r["created_at"]} for r in rows]
        return {"orders": len(past), "last": past[0] if past else None}

    def adjust_sold(self, item_id: str, delta: int) -> None:
        self.x("UPDATE menu_items SET sold_today = MAX(0, sold_today + ?) WHERE id=?", (delta, item_id))

    # ---------- rules ----------
    def rule(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value_json FROM rules WHERE key=?", (key,))
        if row:
            return json.loads(row["value_json"])
        return DEFAULT_RULES.get(key, default)

    def set_rule(self, key: str, value: Any) -> None:
        self.x("INSERT OR REPLACE INTO rules(key,value_json) VALUES(?,?)", (key, _dumps(value)))

    def all_rules(self) -> dict[str, Any]:
        merged = dict(DEFAULT_RULES)
        for r in self.q("SELECT key,value_json FROM rules"):
            merged[r["key"]] = json.loads(r["value_json"])
        return merged

    # ---------- conversations ----------
    def _conv_row(self, r: dict) -> dict:
        r["cart"] = json.loads(r.pop("cart_json") or "[]")
        r["delivery"] = json.loads(r.pop("delivery_json") or "{}")
        c = self.one("SELECT phone,name FROM customers WHERE id=?", (r["customer_id"],)) or {}
        r["phone"] = c.get("phone")
        r["name"] = c.get("name")
        return r

    def get_or_create_conversation(self, phone: str, name: str | None, channel: str = "sim") -> dict:
        cust = self.upsert_customer(phone, name, 0)
        row = self.one("""SELECT * FROM conversations WHERE customer_id=? AND state IN (%s)
                          ORDER BY id DESC LIMIT 1""" % ",".join("?" * len(ACTIVE_STATES)),
                       (cust["id"], *ACTIVE_STATES))
        if row:
            return self._conv_row(row)
        ts = _now_iso()
        cid = self.x("INSERT INTO conversations(customer_id,channel,created_at,updated_at) VALUES(?,?,?,?)",
                     (cust["id"], channel, ts, ts))
        return self.conversation(cid)

    def conversation(self, conversation_id: int) -> dict | None:
        r = self.one("SELECT * FROM conversations WHERE id=?", (conversation_id,))
        return self._conv_row(r) if r else None

    def conversations(self, state: str | list | tuple | None = None) -> list[dict]:
        if state is None:
            rows = self.q("SELECT * FROM conversations ORDER BY updated_at DESC")
        else:
            states = [state] if isinstance(state, str) else list(state)
            rows = self.q("SELECT * FROM conversations WHERE state IN (%s) ORDER BY updated_at DESC"
                          % ",".join("?" * len(states)), states)
        return [self._conv_row(r) for r in rows]

    def update_conversation(self, conversation_id: int, **fields: Any) -> None:
        if "cart" in fields:
            fields["cart_json"] = _dumps(fields.pop("cart"))
        if "delivery" in fields:
            fields["delivery_json"] = _dumps(fields.pop("delivery"))
        fields["updated_at"] = _now_iso()
        sets = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE conversations SET {sets} WHERE id=?", (*fields.values(), conversation_id))

    def set_customer_name(self, customer_id: int, name: str) -> None:
        self.x("UPDATE customers SET name=? WHERE id=?", (name, customer_id))

    # ---------- messages ----------
    def add_message(self, conversation_id: int, direction: str, text: str, state_after: str | None = None,
                    reason: str | None = None, source: str | None = None) -> int:
        return self.x("INSERT INTO messages(conversation_id,ts,direction,text,state_after,reason,source) VALUES(?,?,?,?,?,?,?)",
                      (conversation_id, _now_iso(), direction, text, state_after, reason, source))

    def messages(self, conversation_id: int, limit: int = 10) -> list[dict]:
        rows = self.q("SELECT * FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                      (conversation_id, limit))
        return list(reversed(rows))

    # ---------- chef orders ----------
    def create_order(self, conversation_id: int, customer_id: int, items: list[dict], total: int,
                     floor_total: int = 0) -> int:
        oid = self.x("""INSERT INTO chef_orders(conversation_id,customer_id,items_json,total,floor_total,status,created_at)
                        VALUES(?,?,?,?,?,'awaiting_chef',?)""",
                     (conversation_id, customer_id, _dumps(items), total, floor_total, _now_iso()))
        self.x("UPDATE customers SET orders_count = orders_count + 1 WHERE id=?", (customer_id,))
        return oid

    def _order_row(self, r: dict) -> dict:
        r["items"] = json.loads(r.pop("items_json") or "[]")
        c = self.one("SELECT phone,name FROM customers WHERE id=?", (r["customer_id"],)) or {}
        r["phone"] = c.get("phone")
        r["name"] = c.get("name")
        return r

    def orders(self, status: str | None = None) -> list[dict]:
        rows = (self.q("SELECT * FROM chef_orders WHERE status=? ORDER BY id DESC", (status,)) if status
                else self.q("SELECT * FROM chef_orders ORDER BY id DESC"))
        return [self._order_row(r) for r in rows]

    def order(self, order_id: int) -> dict | None:
        r = self.one("SELECT * FROM chef_orders WHERE id=?", (order_id,))
        return self._order_row(r) if r else None

    def set_paused(self, conversation_id: int, paused: bool) -> None:
        self.update_conversation(conversation_id, agent_paused=1 if paused else 0)
        self.audit("chef", "take_over" if paused else "hand_back", "conversation", conversation_id,
                   "chef is replying personally" if paused else "agent resumes")

    def mark_delivered(self, order_id: int) -> None:
        self.update_order(order_id, status="delivered", decided_at=_now_iso())
        o = self.order(order_id)
        if o:
            self.update_conversation(o["conversation_id"], state="closed")
        self.audit("chef", "delivered", "order", order_id, "handed to customer")

    # ---------- day report ----------
    def day_report(self) -> dict:
        orders = self.orders()
        done = [o for o in orders if o["status"] in ("confirmed", "delivered")]
        revenue = sum(int(o["total"]) for o in done)
        floor = sum(int(o.get("floor_total") or 0) for o in done)
        items: dict[str, int] = {}
        for o in done:
            for l in o["items"]:
                items[l.get("name") or l["item_id"]] = items.get(l.get("name") or l["item_id"], 0) + int(l.get("qty", 1))
        top = sorted(items.items(), key=lambda kv: -kv[1])[:5]
        convs = self.conversations()
        counts = self.today_counts()
        lowballs = int(self.one("SELECT COUNT(*) c FROM audit WHERE agent='guard' AND reason LIKE '%floor%'")["c"])
        return {
            "chats": len(convs), "orders": len(orders), "confirmed": len(done),
            "awaiting": sum(1 for o in orders if o["status"] == "awaiting_chef"),
            "rejected": sum(1 for o in orders if o["status"] == "rejected"),
            "delivered": sum(1 for o in orders if o["status"] == "delivered"),
            "blocked": sum(1 for c in convs if c["state"] == "blocked"),
            "revenue": revenue, "above_floor": revenue - floor, "lowballs_held": lowballs,
            "chef_taps": counts["chef_actions"], "auto_replies": counts["auto_replies"], "top_items": top,
        }

    # ---------- counters / demo ----------
    def today_counts(self) -> dict:
        def c(sql: str) -> int:
            return int(self.one(sql)["c"])
        return {
            "conversations": c("SELECT COUNT(*) c FROM conversations"),
            "orders": c("SELECT COUNT(*) c FROM chef_orders"),
            "chef_actions": c("SELECT COUNT(*) c FROM audit WHERE agent='chef'"),
            "auto_replies": c("SELECT COUNT(*) c FROM messages WHERE direction='out' AND source != 'chef'"),
        }

    def reset_demo(self, menu_path: str | Path = "demo/menu.json", seeds_dir: str | Path = "demo/conversations") -> None:
        for t in ("conversations", "messages", "chef_orders", "conv_flags", "customers", "audit", "menu_items", "rules"):
            self.x(f"DELETE FROM {t}")
        if Path(menu_path).exists():
            self.load_menu(menu_path)
        import glob
        try:
            import customer_agent  # lazy: avoids a circular import
        except ImportError:
            return
        for f in sorted(glob.glob(str(Path(seeds_dir) / "seed_*.json"))):
            try:
                msgs = json.loads(Path(f).read_text(encoding="utf-8"))
                res = None
                for m in msgs:
                    res = customer_agent.handle_inbound(self, m["phone"], m.get("name"), m["text"], channel="sim")
                if "confirmed" in Path(f).name and res and res.get("order_id"):
                    customer_agent.chef_decide(self, res["order_id"], "confirm", eta_minutes=40)
            except Exception as exc:  # noqa: BLE001 - a bad seed must not kill the reset
                self.audit("system", "seed_error", "file", 0, f"{Path(f).name}: {exc}")

    # ---------- ledger / corrections / briefs ----------
    def add_ledger(self, day: int, kind: str, amount: int, ref_type: str, ref_id: int, note: str = "") -> None:
        self.x("INSERT INTO ledger(day,kind,amount,ref_type,ref_id,note) VALUES(?,?,?,?,?,?)",
               (day, kind, amount, ref_type, ref_id, note))

    def ledger_sum(self, kind: str, day: int | None = None) -> int:
        row = (self.one("SELECT COALESCE(SUM(amount),0) s FROM ledger WHERE kind=? AND day=?", (kind, day)) if day
               else self.one("SELECT COALESCE(SUM(amount),0) s FROM ledger WHERE kind=?", (kind,)))
        return int(row["s"]) if row else 0

    def add_correction(self, day: int, entity: str, entity_id: int, field: str, agent_value: Any, owner_value: Any) -> None:
        self.x("INSERT INTO corrections(day,entity,entity_id,field,agent_value,owner_value) VALUES(?,?,?,?,?,?)",
               (day, entity, entity_id, field, _dumps(agent_value), _dumps(owner_value)))
        self.audit(day, "owner", "correction", entity, entity_id, f"{field}: {agent_value!r} -> {owner_value!r}")

    def recent_corrections(self, n: int = 10) -> list[dict]:
        return self.q("SELECT * FROM corrections ORDER BY id DESC LIMIT ?", (n,))

    def save_brief(self, day: int, text: str, sections: dict) -> None:
        self.x("INSERT OR REPLACE INTO briefs(day,text,sections) VALUES(?,?,?)", (day, text, _dumps(sections)))

    def brief(self, day: int) -> dict | None:
        r = self.one("SELECT * FROM briefs WHERE day=?", (day,))
        if r:
            r["sections"] = json.loads(r["sections"] or "{}")
        return r

    # ---------- counters for the demo headline ----------
    def handled_vs_needed(self, day: int) -> tuple[int, int]:
        total = self.one("SELECT COUNT(*) c FROM events WHERE day=?", (day,))["c"]
        needed = self.one("""SELECT COUNT(*) c FROM events WHERE day=? AND
                             (reply_status='pending' OR classification IN ('scam','harassment')
                              OR id IN (SELECT source_event_id FROM orders WHERE status='pending_confirm'))""",
                          (day,))["c"]
        return int(total), int(needed)
