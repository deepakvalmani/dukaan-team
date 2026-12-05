"""SQLite store for the Dukaan Team MVP. One file, no ORM.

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
"""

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
    def audit(self, day: int, agent: str, action: str, entity: str, entity_id: int, reason: str) -> None:
        self.x("INSERT INTO audit(day,agent,action,entity,entity_id,reason) VALUES(?,?,?,?,?,?)",
               (day, agent, action, entity, entity_id, reason))

    def audit_rows(self, day: int | None = None, limit: int = 200) -> list[dict]:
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

    def orders(self, status: str | None = None) -> list[dict]:
        rows = (self.q("SELECT * FROM orders WHERE status=? ORDER BY id DESC", (status,)) if status
                else self.q("SELECT * FROM orders ORDER BY id DESC"))
        for r in rows:
            r["items"] = json.loads(r["items"] or "[]")
        return rows

    def update_order(self, order_id: int, day: int, agent: str, reason: str, **fields: Any) -> None:
        if not fields:
            return
        if "items" in fields:
            fields["items"] = _dumps(fields["items"])
        sets = ", ".join(f"{k}=?" for k in fields)
        self.x(f"UPDATE orders SET {sets} WHERE id=?", (*fields.values(), order_id))
        self.audit(day, agent, "update_order", "order", order_id, reason)

    # ---------- flags ----------
    def add_flag(self, day: int, event_id: int, kind: str, severity: str, evidence: dict, agent: str, reason: str) -> int | None:
        if self.one("SELECT 1 FROM flags WHERE event_id=?", (event_id,)):
            return None
        fid = self.x("INSERT INTO flags(day,event_id,kind,severity,evidence) VALUES(?,?,?,?,?)",
                     (day, event_id, kind, severity, _dumps(evidence)))
        self.audit(day, agent, "add_flag", "flag", fid, reason)
        return fid

    def flags(self, status: str | None = "open") -> list[dict]:
        rows = (self.q("SELECT * FROM flags WHERE status=? ORDER BY id DESC", (status,)) if status
                else self.q("SELECT * FROM flags ORDER BY id DESC"))
        for r in rows:
            r["evidence"] = json.loads(r["evidence"] or "{}")
        return rows

    def set_flag_status(self, flag_id: int, status: str, day: int = 0) -> None:
        self.x("UPDATE flags SET status=? WHERE id=?", (status, flag_id))
        self.audit(day, "owner", "flag_" + status, "flag", flag_id, "owner action")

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
