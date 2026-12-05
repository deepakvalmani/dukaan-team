"""Dukaan Team agents: chat_analyzer (per event), books_agent + daily_brief (per day).

Public API used by app.py:
    run_event_tick(store, day) -> dict
    run_day_tick(store, day)   -> dict
    llm_json(system, user, model=None) -> dict
    llm_available() -> bool

Everything degrades to a heuristic path when Gemini is unavailable, so the demo
never dies. Every decision is written to the audit table with a readable reason.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path
from typing import Any

from store import Store

HERE = Path(__file__).resolve().parent
PROMPTS_DIR = HERE / "prompts"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _load_dotenv(path: Path = HERE / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines); never overrides a real env var."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

CLASSIFICATIONS = {"order", "price", "stock", "delivery_time", "payment", "complaint",
                   "bargain", "question", "chit_chat", "scam", "harassment"}
SCAM_RE = re.compile(r"otp|account block|verify karein|click.*link|advance payment|send.*pin", re.I)
DISCOUNT_RE = re.compile(r"(\d{1,3})\s*%")
MAX_AUTO_REPLIES_PER_SENDER = 3

DEFAULT_ANALYZER_PROMPT = (
    "You are the chat analyzer for a small Pakistani online clothing shop. The customer writes in "
    "Roman Urdu or English. Using ONLY the facts in the payload (products, prices, stock, settings), "
    "return strict JSON: {classification, confidence, items:[{alias_text, product_id, qty}], "
    "payment_method, address, reply_text, flag:{kind, severity, evidence}, reason}. "
    "classification is one of order|price|stock|delivery_time|payment|complaint|bargain|question|"
    "chit_chat|scam|harassment. reply_text mirrors the customer's language, is short, invents no "
    "facts, offers no discounts, and ends with the signature. For scam/harassment set reply_text to "
    "an empty string and fill flag."
)
DEFAULT_BRIEF_PROMPT = (
    "You write the evening brief for a small Pakistani online shop owner. You get pre-computed "
    "sections as JSON. Write at most 7 short lines in friendly Roman Urdu, no emoji. Never change, "
    "round or recompute any number. Return strict JSON: {\"text\": \"...\"}."
)

# ----------------------------------------------------------------------------
# LLM wrapper
# ----------------------------------------------------------------------------
_client: Any = None


def llm_available() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY"))


def _get_client() -> Any:
    global _client
    if _client is None:
        from google import genai  # imported lazily so the fallback path needs no package
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client


def _strip_fences(text: str) -> str:
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def llm_json(system: str, user: str, model: str | None = None) -> dict:
    """Call Gemini and return parsed JSON. Retries once; raises on second failure."""
    if not llm_available():
        raise RuntimeError("GEMINI_API_KEY not set")
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)
    last_exc: Exception | None = None
    attempts = int(os.environ.get("LLM_ATTEMPTS", "2"))
    for attempt in range(attempts):
        try:
            resp = _get_client().models.generate_content(
                model=model,
                contents=user,
                config={"system_instruction": system, "response_mime_type": "application/json",
                        "temperature": 0.2},
            )
            data = json.loads(_strip_fences(resp.text))
            if not isinstance(data, dict):
                raise ValueError("LLM returned non-object JSON")
            return data
        except Exception as exc:  # noqa: BLE001 - retry with backoff, then surface
            last_exc = exc
            msg = str(exc)
            if attempt == attempts - 1:
                break
            # Rate limit: short wait then one retry; a live chat cannot stall for 30 s.
            time.sleep(6.0 if ("429" in msg or "RESOURCE_EXHAUSTED" in msg) else 1.5)
    raise RuntimeError(f"LLM failed after {attempts} attempts: {str(last_exc)[:200]}")


def _short_err(exc: Exception) -> str:
    msg = str(exc).replace("\n", " ")
    for key in ("RESOURCE_EXHAUSTED", "NOT_FOUND", "PERMISSION_DENIED", "INVALID_ARGUMENT"):
        if key in msg:
            return key
    return f"{type(exc).__name__}: {msg[:80]}"


def _load_prompt(name: str, default: str) -> str:
    path = PROMPTS_DIR / name
    try:
        text = path.read_text(encoding="utf-8").strip()
        return text or default
    except OSError:
        return default


# ----------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------
def _norm_payment(raw: str | None, settings: dict) -> str | None:
    if not raw:
        return None
    t = raw.lower()
    if "cod" in t or "cash" in t:
        return "COD"
    if "jazz" in t:
        return "JazzCash"
    if "easy" in t:
        return "Easypaisa"
    if "bank" in t or "transfer" in t:
        return "Bank transfer"
    for m in settings.get("shop.payment_methods", []):
        if m.lower() in t:
            return m
    return raw.strip()


def _detect_payment(text: str, settings: dict) -> str | None:
    t = text.lower()
    for key in ("cod", "cash on delivery", "jazzcash", "jazz cash", "easypaisa", "easy paisa", "bank"):
        if key in t:
            return _norm_payment(key, settings)
    return None


def _sender_reply_counts(store: Store, day: int, phone: str, exclude_event_id: int) -> tuple[int, int]:
    """(any replies today, auto-sent replies today) for this sender, excluding the current event."""
    rows = store.q("SELECT reply_status FROM events WHERE day=? AND sender_phone=? AND id<>? "
                   "AND reply_status IS NOT NULL", (day, phone, exclude_event_id))
    sent = sum(1 for r in rows if r["reply_status"] == "sent")
    return len(rows), sent


def _resolve_items(items: list[dict], store: Store) -> tuple[list[dict], bool]:
    """Fill product_id/name/variant/price from the catalogue. Returns (items, all_resolved)."""
    resolved: list[dict] = []
    all_ok = True
    for it in items or []:
        alias = str(it.get("alias_text") or "").strip()
        qty = _safe_int(it.get("qty"), 1)
        pid = it.get("product_id")
        product = store.product(int(pid)) if isinstance(pid, (int, float)) and pid else None
        if product is None and alias:
            product = store.find_product(alias) or _fuzzy_product(alias, store)
        if product is None:
            all_ok = False
            resolved.append({"alias_text": alias, "product_id": None, "name": None, "variant": None,
                             "qty": qty, "price": 0})
        else:
            resolved.append({"alias_text": alias or product["name"], "product_id": product["id"],
                             "name": product["name"], "variant": product["variant"], "qty": qty,
                             "price": product["price"]})
    return resolved, all_ok


def _fuzzy_product(alias: str, store: Store) -> dict | None:
    """Substring alias match (store.find_product is exact-only)."""
    matches = _match_products_in_text(alias, store)
    return matches[0][2] if matches else None


def _safe_int(v: Any, default: int) -> int:
    try:
        n = int(v)
        return n if n > 0 else default
    except (TypeError, ValueError):
        return default


def _safe_conf(v: Any) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.5


# ----------------------------------------------------------------------------
# Agent 1: chat_analyzer
# ----------------------------------------------------------------------------
def _build_payload(event: dict, customer: dict, store: Store, settings: dict, had_reply: bool) -> dict:
    products = [{"id": p["id"], "name": p["name"], "variant": p["variant"], "price": p["price"],
                 "stock": p["stock"], "aliases": p["aliases"]} for p in store.products()]
    return {
        "text": event["text"],
        "sender": {"phone": event["sender_phone"], "name": event.get("sender_name")},
        "customer": {"orders_count": customer["orders_count"], "first_seen_day": customer["first_seen_day"],
                     "last_seen_day": customer["last_seen_day"], "notes": customer.get("notes", "")},
        "products": products,
        "settings": {
            "order_confidence_threshold": settings["analyzer.order_confidence_threshold"],
            "reply_modes": {k.split(".")[-1]: v for k, v in settings.items() if k.startswith("customer.mode.")},
            "delivery_text": settings["shop.delivery_text"],
            "delivery_fee": settings["shop.delivery_fee"],
            "payment_methods": settings["shop.payment_methods"],
            "signature": settings["customer.signature"],
        },
        "recent_corrections": store.recent_corrections(10),
        "sender_already_replied_today": had_reply,
    }


def _analyze(event: dict, customer: dict, store: Store, settings: dict, had_reply: bool) -> tuple[dict, str]:
    """Return (analysis json, source) where source is 'gemini' or 'fallback'."""
    if llm_available():
        try:
            system = _load_prompt("chat_analyzer.md", DEFAULT_ANALYZER_PROMPT)
            payload = _build_payload(event, customer, store, settings, had_reply)
            return _validate_analysis(llm_json(system, json.dumps(payload, ensure_ascii=False))), "gemini"
        except Exception as exc:  # noqa: BLE001
            return _heuristic_analyze(event, store, settings), f"fallback ({_short_err(exc)})"
    return _heuristic_analyze(event, store, settings), "fallback"


def _validate_analysis(a: dict) -> dict:
    cls = str(a.get("classification") or "question").lower()
    a["classification"] = cls if cls in CLASSIFICATIONS else "question"
    a["confidence"] = _safe_conf(a.get("confidence"))
    a["items"] = [i for i in (a.get("items") or []) if isinstance(i, dict)]
    a["reply_text"] = a.get("reply_text") or ""
    a["flag"] = a.get("flag") if isinstance(a.get("flag"), dict) else {"kind": None}
    a["reason"] = str(a.get("reason") or "")
    return a


def _handle_order(event: dict, customer: dict, items: list[dict], all_resolved: bool, conf: float,
                  payment: str | None, store: Store, settings: dict, day: int) -> tuple[str, int | None, str]:
    threshold = float(settings["analyzer.order_confidence_threshold"])
    fee = int(settings["shop.delivery_fee"])
    total = sum(i["qty"] * i["price"] for i in items) + fee
    stock_ok = all_resolved and all(
        (store.product(i["product_id"]) or {}).get("stock", 0) >= i["qty"] for i in items)
    ok = conf >= threshold and all_resolved and stock_ok and len(items) > 0
    status = "confirmed" if ok else "pending_confirm"
    n_res = sum(1 for i in items if i["product_id"])
    reason = (f"conf {conf:.2f} {'>=' if conf >= threshold else '<'} {threshold}, "
              f"{n_res}/{len(items)} items resolved, stock {'ok' if stock_ok else 'short'} -> {status}")
    oid = store.add_order(day, customer["id"], status, items, total, payment or "COD",
                          event["id"], conf, "chat_analyzer", reason)
    return status, oid, reason


def _handle_payment(customer: dict, conf: float, store: Store, settings: dict, day: int, event_id: int) -> str:
    threshold = float(settings["analyzer.order_confidence_threshold"])
    row = store.one("SELECT id, status FROM orders WHERE customer_id=? AND status IN ('confirmed','pending_confirm') "
                    "ORDER BY id DESC LIMIT 1", (customer["id"],))
    if row is None:
        return "payment claimed but no open order for customer"
    if conf < threshold:
        return f"payment claimed (conf {conf:.2f} < {threshold}), order #{row['id']} left {row['status']}"
    store.update_order(row["id"], day, "chat_analyzer",
                       f"payment reported in event #{event_id} (conf {conf:.2f})", status="paid")
    return f"order #{row['id']} marked paid"


def _decide_reply(cls: str, reply_text: str, settings: dict, auto_sent_today: int,
                  is_flagged: bool) -> tuple[str, str | None, str | None, str]:
    """Return (mode, reply_text, reply_status, note)."""
    mode = settings.get("customer.mode." + cls, "draft") or "draft"
    note = f"mode {mode}"
    if is_flagged or cls in ("scam", "harassment"):
        return "off", None, None, "mode off (flagged)"
    if not reply_text:
        return mode, None, None, note + " (no reply text)"
    pcts = [int(m) for m in DISCOUNT_RE.findall(reply_text)]
    if mode == "auto" and any(p > 10 for p in pcts):
        mode, note = "draft", note + " -> draft (discount >10% in reply)"
    if mode == "auto" and auto_sent_today >= MAX_AUTO_REPLIES_PER_SENDER:
        mode, note = "draft", note + f" -> draft (sender already got {auto_sent_today} auto replies)"
    if mode == "auto":
        return "auto", reply_text, "sent", note
    if mode == "draft":
        return "draft", reply_text, "pending", note
    return "off", None, None, note


def _process_event(event: dict, store: Store, settings: dict, day: int, counters: dict) -> None:
    customer = store.upsert_customer(event["sender_phone"], event.get("sender_name"), day)
    had_reply, auto_sent = _sender_reply_counts(store, day, event["sender_phone"], event["id"])
    analysis, source = _analyze(event, customer, store, settings, had_reply > 0)

    cls = analysis["classification"]
    conf = analysis["confidence"]
    items, all_resolved = _resolve_items(analysis["items"], store)
    if not all_resolved:
        conf = min(conf, 0.6)
    payment = _norm_payment(analysis.get("payment_method"), settings) or _detect_payment(event["text"], settings)
    reasons = [f"llm {source}", f"{cls} conf {conf:.2f}", analysis["reason"]]

    # safety first: flags override everything
    regex_hit = bool(SCAM_RE.search(event["text"]))
    flag = analysis.get("flag") or {}
    flag_kind = flag.get("kind") if flag.get("kind") in ("scam", "harassment") else None
    if cls in ("scam", "harassment") or regex_hit or flag_kind:
        kind = flag_kind or (cls if cls in ("scam", "harassment") else "scam")
        severity = flag.get("severity") if flag.get("severity") in ("low", "medium", "high") else "high"
        evidence = {"text": event["text"], "evidence": flag.get("evidence") or
                    ("regex pattern matched" if regex_hit else cls), "regex_hit": regex_hit}
        if store.add_flag(day, event["id"], kind, severity, evidence, "chat_analyzer",
                          f"{kind} ({severity}): {evidence['evidence']}") is not None:
            counters["flags"] += 1
        if cls not in ("scam", "harassment"):
            cls = kind
        reasons.append(f"flagged {kind}/{severity}")
        is_flagged = True
    else:
        is_flagged = False

    order_id: int | None = None
    if cls == "order" and not is_flagged:
        status, order_id, why = _handle_order(event, customer, items, all_resolved, conf, payment,
                                              store, settings, day)
        counters["orders" if status == "confirmed" else "pending"] += 1
        reasons.append(why)
    elif cls == "payment" and not is_flagged:
        reasons.append(_handle_payment(customer, conf, store, settings, day, event["id"]))

    mode, reply_text, reply_status, note = _decide_reply(cls, analysis["reply_text"], settings,
                                                         auto_sent, is_flagged)
    reasons.append(note)
    if reply_status == "sent":
        counters["auto_sent"] += 1
    elif reply_status == "pending":
        counters["drafts"] += 1

    extracted = {"items": items, "payment_method": payment, "address": analysis.get("address"),
                 "order_id": order_id, "flag": flag if is_flagged else None, "llm": source}
    store.mark_event(event["id"], cls, conf, extracted, reply_text, mode, reply_status)
    store.audit(day, "chat_analyzer", "classify", "event", event["id"], "; ".join(r for r in reasons if r))


def run_event_tick(store: Store, day: int) -> dict:
    settings = store.all_settings()
    counters = {"processed": 0, "orders": 0, "pending": 0, "flags": 0, "auto_sent": 0, "drafts": 0}
    for event in store.unprocessed_events(day):
        try:
            _process_event(event, store, settings, day, counters)
            counters["processed"] += 1
        except Exception as exc:  # noqa: BLE001 - never let one event kill the tick
            store.audit(day, "chat_analyzer", "error", "event", event["id"], f"{type(exc).__name__}: {exc}")
            store.mark_event(event["id"], "question", 0.0, {"error": str(exc)}, None, "draft", "pending")
            counters["processed"] += 1
    return counters


# ----------------------------------------------------------------------------
# Heuristic analyzer (fallback, no LLM)
# ----------------------------------------------------------------------------
def _match_products_in_text(text: str, store: Store) -> list[tuple[int, int, dict]]:
    """Whole-word alias/name matches as (start, end, product); longest span wins on overlap."""
    t = text.lower()
    hits: list[tuple[int, int, dict]] = []
    for p in store.products():
        names = {p["name"].lower(), f"{p['name']} {p['variant']}".strip().lower(), *[a.lower() for a in p["aliases"]]}
        for n in sorted(names, key=len, reverse=True):
            if not n:
                continue
            for m in re.finditer(r"\b" + re.escape(n) + r"\b", t):
                hits.append((m.start(), m.end(), p))
    hits.sort(key=lambda h: (h[1] - h[0]), reverse=True)
    kept: list[tuple[int, int, dict]] = []
    for s, e, p in hits:
        if any(s >= ks and e <= ke for ks, ke, _ in kept):
            continue
        kept.append((s, e, p))
    kept.sort(key=lambda h: h[0])
    return kept


def _qty_near(text: str, end: int) -> int:
    window = text[end:end + 20]
    m = re.search(r"\b(\d{1,2})\b(?!\s*%)", window)
    return int(m.group(1)) if m and int(m.group(1)) > 0 else 1


def _heuristic_items(text: str, store: Store) -> list[dict]:
    items: list[dict] = []
    seen: set[int] = set()
    for s, e, p in _match_products_in_text(text, store):
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        items.append({"alias_text": text[s:e], "product_id": p["id"], "qty": _qty_near(text, e)})
    return items


def _heuristic_classify(text: str) -> str:
    t = text.lower()
    if SCAM_RE.search(t) or re.search(r"\botp\b|verify kar|password|pin code bata", t):
        return "scam"
    if re.search(r"exchange|different|kharab|return|wapis|ghalat|complain|shikayat", t):
        return "complaint"
    if re.search(r"discount|kam kar|sasta|rate kam|less", t):
        return "bargain"
    if re.search(r"payment|kar di|paid|bhej di|transfer kar|screenshot", t):
        return "payment"
    if re.search(r"bhej dein|bhej do|bhejdo|chahiye|piece|order|book kar|le lun|chahiya", t):
        return "order"
    if re.search(r"price|kitne ka|kitna|rate|kya hai|cost", t):
        return "price"
    if re.search(r"available|stock|hai\?|milega|mil jayega", t) and re.search(r"stock|available|milega", t):
        return "stock"
    if re.search(r"kitne din|kab tak|pohanch|pahunch|deliver|kab milega|kal tak", t):
        return "delivery_time"
    if re.search(r"^(salam|assalam|hi|hello|hey|thanks|shukriya|ok|theek)\b", t.strip()):
        return "chit_chat"
    return "question"


def _loose_products(text: str, store: Store) -> list[dict]:
    """Products whose name shares a word (>3 chars) with the text; whole catalogue if none."""
    words = set(re.findall(r"[a-z]{4,}", text.lower()))
    hits = [p for p in store.products() if words & set(p["name"].lower().split())]
    return hits or store.products()


def _heuristic_reply(cls: str, items: list[dict], store: Store, settings: dict, text: str = "") -> str:
    sig = settings["customer.signature"]
    fee = settings["shop.delivery_fee"]
    delivery = settings["shop.delivery_text"]
    pm = ", ".join(settings["shop.payment_methods"])
    products = [store.product(i["product_id"]) for i in items if i.get("product_id")]
    products = [p for p in products if p]

    def line(p: dict) -> str:
        v = f" ({p['variant']})" if p["variant"] else ""
        return f"{p['name']}{v}: Rs {p['price']}"

    if cls == "order":
        if products:
            names = ", ".join(f"{i['qty']} x {p['name']} {p['variant']}".strip() for i, p in zip(items, products))
            total = sum(i["qty"] * p["price"] for i, p in zip(items, products)) + fee
            return f"Shukriya! Aapka order note kar liya: {names}. Total Rs {total} (delivery Rs {fee} shamil). Confirm kar dein? {sig}"
        return f"Shukriya! Please batayein kaunsa item aur kitne piece chahiye, hum order confirm kar dete hain. {sig}"
    if cls == "price":
        facts = "; ".join(dict.fromkeys(line(p) for p in (products or _loose_products(text, store))))
        return f"Prices: {facts}. Delivery Rs {fee}, {delivery}. {sig}"
    if cls == "stock":
        facts = "; ".join(f"{p['name']} {p['variant']}: {'available' if p['stock'] > 0 else 'out of stock'}".strip()
                          for p in products) or "Jo item chahiye uska naam batayein, stock check kar dete hain"
        return f"{facts}. {sig}"
    if cls == "delivery_time":
        return f"Delivery time: {delivery}. Delivery charges Rs {fee}. {sig}"
    if cls == "payment":
        return f"Shukriya! Payment receive hotay hi confirm kar dein ge. Methods: {pm}. {sig}"
    if cls == "complaint":
        return f"Bohat maazrat! Please item ki picture bhej dein, hum exchange ka process shuru kar dete hain. {sig}"
    if cls == "bargain":
        return f"Shukriya! Hamare rates fixed hain, quality ki guarantee ke sath. Delivery {delivery}. {sig}"
    if cls == "question":
        return f"Shukriya for your message! Hum thori dair mein detail se jawab dete hain. {sig}"
    return ""


def _heuristic_analyze(event: dict, store: Store, settings: dict) -> dict:
    text = event["text"]
    cls = _heuristic_classify(text)
    items = _heuristic_items(text, store) if cls in ("order", "price", "stock", "bargain") else []
    if cls == "order":
        conf = 0.9 if items else 0.5
    elif cls in ("scam", "harassment"):
        conf = 0.95
    else:
        conf = 0.8
    reply = "" if cls in ("scam", "harassment", "chit_chat") else _heuristic_reply(cls, items, store, settings, text)
    flag = ({"kind": "scam", "severity": "high", "evidence": "keyword match (otp/block/verify)"}
            if cls == "scam" else {"kind": None, "severity": None, "evidence": ""})
    addr = re.search(r"address\s+([^,.]+)", text, re.I)
    return {
        "classification": cls,
        "confidence": conf,
        "items": items,
        "payment_method": _detect_payment(text, settings),
        "address": addr.group(1).strip() if addr else None,
        "reply_text": reply,
        "flag": flag,
        "reason": f"heuristic keyword rules -> {cls}, {len(items)} item(s) matched",
    }


# ----------------------------------------------------------------------------
# Agent 2: books_agent (inventory + finance, pure code)
# ----------------------------------------------------------------------------
def _sold_orders(store: Store) -> list[dict]:
    return [o for o in store.legacy_orders() if o["status"] in ("confirmed", "paid")]


def _deduct_and_book(store: Store, day: int, fee: int) -> tuple[int, int]:
    deducted = booked = 0
    for o in _sold_orders(store):
        if not o["deducted"]:
            for it in o["items"]:
                if it.get("product_id"):
                    store.adjust_stock(it["product_id"], -int(it["qty"]), day, "books", f"order #{o['id']}")
            store.update_order(o["id"], day, "books", f"stock deducted for order #{o['id']}", deducted=1)
            deducted += 1
        if not o["booked"]:
            sale = int(o["total"]) - fee
            cogs = sum(int(it["qty"]) * int((store.product(it["product_id"]) or {}).get("cost", 0))
                       for it in o["items"] if it.get("product_id"))
            store.add_ledger(day, "sale", sale, "order", o["id"], f"order #{o['id']}")
            store.add_ledger(day, "cogs", cogs, "order", o["id"], f"order #{o['id']}")
            store.update_order(o["id"], day, "books", f"booked sale {sale} cogs {cogs}", booked=1)
            booked += 1
    return deducted, booked


def _units_sold(store: Store) -> dict[int, dict]:
    """product_id -> {units, sale, cogs} over all confirmed/paid orders."""
    acc: dict[int, dict] = {}
    for o in _sold_orders(store):
        for it in o["items"]:
            pid = it.get("product_id")
            if not pid:
                continue
            p = store.product(pid) or {}
            a = acc.setdefault(pid, {"units": 0, "sale": 0, "cogs": 0})
            a["units"] += int(it["qty"])
            a["sale"] += int(it["qty"]) * int(it.get("price") or p.get("price", 0))
            a["cogs"] += int(it["qty"]) * int(p.get("cost", 0))
    return acc


def _stock_warnings(store: Store, sold: dict[int, dict], day: int, settings: dict) -> list[dict]:
    warn_days = float(settings["inventory.stockout_warning_days"])
    out: list[dict] = []
    for p in store.products():
        velocity = sold.get(p["id"], {}).get("units", 0) / max(day, 1)
        dts = (p["stock"] / velocity) if velocity > 0 else None
        if (dts is not None and dts <= warn_days) or p["stock"] <= p["reorder_point"]:
            out.append({"product_id": p["id"], "name": p["name"], "variant": p["variant"], "stock": p["stock"],
                        "velocity_per_day": round(velocity, 2),
                        "days_to_stockout": round(dts, 1) if dts is not None else None,
                        "suggested_qty": max(5, math.ceil(velocity * 14 - p["stock"]))})
    return out


def _margins(store: Store, sold: dict[int, dict], settings: dict) -> tuple[list[dict], list[dict]]:
    alert_pct = float(settings["finance.margin_alert_pct"])
    rows, alerts = [], []
    for pid, a in sold.items():
        p = store.product(pid) or {}
        pct = round((a["sale"] - a["cogs"]) / a["sale"] * 100, 1) if a["sale"] else 0.0
        row = {"product_id": pid, "name": p.get("name"), "variant": p.get("variant"), "sale": a["sale"],
               "cogs": a["cogs"], "margin_pct": pct}
        rows.append(row)
        if pct < alert_pct:
            alerts.append(row)
    return rows, alerts


def run_books(store: Store, day: int) -> dict:
    settings = store.all_settings()
    fee = int(settings["shop.delivery_fee"])
    deducted, booked = _deduct_and_book(store, day, fee)
    sold = _units_sold(store)
    warnings = _stock_warnings(store, sold, day, settings)
    margins, margin_alerts = _margins(store, sold, settings)

    cod_pending = sum(int(o["total"]) for o in store.legacy_orders("confirmed") if (o["payment_method"] or "") == "COD")
    week_lo = day - 6
    week_rows = {r["kind"]: int(r["s"]) for r in store.q(
        "SELECT kind, COALESCE(SUM(amount),0) s FROM ledger WHERE day BETWEEN ? AND ? GROUP BY kind", (week_lo, day))}
    sale_today, cogs_today = store.ledger_sum("sale", day), store.ledger_sum("cogs", day)

    summary = {
        "day": day,
        "deducted_orders": deducted,
        "booked_orders": booked,
        "revenue_today": sale_today,
        "cogs_today": cogs_today,
        "profit_today": sale_today - cogs_today,
        "revenue_week": week_rows.get("sale", 0),
        "profit_week": week_rows.get("sale", 0) - week_rows.get("cogs", 0),
        "revenue_total": store.ledger_sum("sale"),
        "profit_total": store.ledger_sum("sale") - store.ledger_sum("cogs"),
        "cod_pending": cod_pending,
        "cod_alert": cod_pending >= int(settings["finance.cod_pending_alert"]),
        "stock_warnings": warnings,
        "margins": margins,
        "margin_alerts": margin_alerts,
    }
    store.set_setting("books.summary", summary, day, "")
    store.audit(day, "books", "recompute", "summary", day,
                f"deducted {deducted}, booked {booked}; revenue today Rs {sale_today}, profit Rs {sale_today - cogs_today}; "
                f"COD pending Rs {cod_pending}{' (ALERT)' if summary['cod_alert'] else ''}; "
                f"{len(warnings)} stock warning(s): {', '.join(w['name'] + ' ' + w['variant'] for w in warnings).strip() or 'none'}; "
                f"{len(margin_alerts)} margin alert(s)")
    return summary


# ----------------------------------------------------------------------------
# Agent 3: daily_brief
# ----------------------------------------------------------------------------
def _brief_sections(store: Store, day: int, books: dict) -> dict:
    orders_today = [o for o in store.legacy_orders() if o["day"] == day]
    events = store.events(day)
    flags = [f for f in store.flags("open")]
    total, needed = store.handled_vs_needed(day)
    return {
        "day": day,
        "shop_name": store.get_setting("shop.name"),
        "orders_today": {"count": sum(1 for o in orders_today if o["status"] in ("confirmed", "paid")),
                         "revenue": books["revenue_today"], "profit": books["profit_today"]},
        "pending_confirms": sum(1 for o in orders_today if o["status"] == "pending_confirm"),
        "cod_pending": books["cod_pending"],
        "cod_alert": books["cod_alert"],
        "stock_warnings": [f"{w['name']} {w['variant']}".strip() + f" ({w['stock']} left)" for w in books["stock_warnings"]],
        "margin_alerts": [f"{m['name']} {m['variant']}".strip() + f" ({m['margin_pct']}%)" for m in books["margin_alerts"]],
        "flags": {"count": len(flags), "kinds": sorted({f["kind"] for f in flags})},
        "replies": {"auto_sent": sum(1 for e in events if e["reply_status"] == "sent"),
                    "drafts": sum(1 for e in events if e["reply_status"] == "pending")},
        "handled_vs_needed": {"messages_in": total, "owner_touched": needed},
    }


def _heuristic_brief(s: dict) -> str:
    o = s["orders_today"]
    lines = [
        f"Aaj {s['handled_vs_needed']['messages_in']} messages aaye, sirf {s['handled_vs_needed']['owner_touched']} par aapka dhyan chahiye.",
        f"Orders: {o['count']} confirm, Rs {o['revenue']} sale, Rs {o['profit']} munafa. {s['pending_confirms']} order aapki confirmation ke intezar mein.",
        f"COD pending Rs {s['cod_pending']}" + (" - had se zyada, dhyan dein." if s["cod_alert"] else "."),
        ("Stock kam: " + ", ".join(s["stock_warnings"]) + ".") if s["stock_warnings"] else "Stock theek hai.",
        f"Replies: {s['replies']['auto_sent']} khud bhej diye, {s['replies']['drafts']} draft aapke review ke liye.",
    ]
    if s["flags"]["count"]:
        lines.append(f"{s['flags']['count']} mashkook message flag kiya ({', '.join(s['flags']['kinds'])}) - reply na karein.")
    if s["margin_alerts"]:
        lines.append("Kam margin: " + ", ".join(s["margin_alerts"]) + ".")
    return "\n".join(lines[:7])


def run_brief(store: Store, day: int, books: dict) -> str:
    sections = _brief_sections(store, day, books)
    source = "fallback"
    text = ""
    if llm_available():
        try:
            system = _load_prompt("daily_brief.md", DEFAULT_BRIEF_PROMPT)
            out = llm_json(system, json.dumps(sections, ensure_ascii=False))
            text = str(out.get("text") or "").strip()
            source = "gemini" if text else "fallback (empty text)"
        except Exception as exc:  # noqa: BLE001
            text = ""
            source = f"fallback ({_short_err(exc)})"
    if not text:
        text = _heuristic_brief(sections)
    store.save_brief(day, text, sections)
    store.audit(day, "daily_brief", "write", "brief", day, f"llm {source}; {len(text.splitlines())} lines")
    return text


def run_day_tick(store: Store, day: int) -> dict:
    try:
        books = run_books(store, day)
    except Exception as exc:  # noqa: BLE001
        store.audit(day, "books", "error", "summary", day, f"{type(exc).__name__}: {exc}")
        books = store.get_setting("books.summary", {}) or _empty_books(day)
    try:
        brief = run_brief(store, day, books)
    except Exception as exc:  # noqa: BLE001
        store.audit(day, "daily_brief", "error", "brief", day, f"{type(exc).__name__}: {exc}")
        brief = f"Brief tayar nahi ho saka (day {day}). Audit log check karein."
    return {"books": books, "brief": brief}


def _empty_books(day: int) -> dict:
    return {"day": day, "revenue_today": 0, "cogs_today": 0, "profit_today": 0, "revenue_week": 0, "profit_week": 0,
            "revenue_total": 0, "profit_total": 0, "cod_pending": 0, "cod_alert": False,
            "stock_warnings": [], "margins": [], "margin_alerts": [], "deducted_orders": 0, "booked_orders": 0}


# ----------------------------------------------------------------------------
# Smoke test
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]

    s = Store(":memory:")
    s.seed_products(json.loads((HERE / "demo" / "catalogue.json").read_text(encoding="utf-8")))
    n = s.add_events(1, json.loads((HERE / "demo" / "day_1.json").read_text(encoding="utf-8")))
    print(f"llm_available={llm_available()}  events added={n}")

    print("\n== run_event_tick(1) ==")
    print(run_event_tick(s, 1))
    for e in s.events(1):
        print(f"  #{e['id']} {e['sender_name'] or e['sender_phone']:<14} {e['classification']:<13} "
              f"conf={e['confidence']:.2f} mode={e['reply_mode']} status={e['reply_status']}")
        if e["reply_text"]:
            print(f"      reply: {e['reply_text']}")
    print("\n  orders:")
    for o in s.orders():
        print(f"    #{o['id']} {o['status']:<15} total={o['total']} pay={o['payment_method']} "
              f"items={[(i['name'], i['variant'], i['qty']) for i in o['items']]}")
    print("  flags:", [(f["kind"], f["severity"]) for f in s.flags()])

    print("\n== run_day_tick(1) ==")
    out = run_day_tick(s, 1)
    b = out["books"]
    print(json.dumps({k: v for k, v in b.items() if k != "margins"}, ensure_ascii=False, indent=1))
    print("\n-- brief --")
    print(out["brief"])

    print("\n== idempotency: second run ==")
    print(run_event_tick(s, 1), "| orders:", len(s.orders()), "| flags:", len(s.flags()))
    run_day_tick(s, 1)
    print("stock after 2nd day tick:", [(p["name"], p["variant"], p["stock"]) for p in s.products()])
    print("ledger sale total:", s.ledger_sum("sale"), "cogs:", s.ledger_sum("cogs"))
    print("\n-- audit (last 12) --")
    for a in reversed(s.audit_rows(1, 12)):
        print(f"  [{a['agent']}/{a['action']}] {a['entity']}#{a['entity_id']}: {a['reason']}")
