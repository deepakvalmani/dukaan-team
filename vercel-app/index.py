"""KaamCrew lite: FastAPI version of the chef dashboard that runs as a Vercel Python function.

Same agent, same guards, same store. State lives in a temporary SQLite file, so it resets when
Vercel recycles the function (fine for a demo). Set GEMINI_API_KEY in Vercel's environment variables.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import customer_agent as agent  # noqa: E402
from agents import llm_available  # noqa: E402
from store import Store  # noqa: E402

DB_PATH = os.environ.get("DUKAAN_DB") or ("/tmp/kaamcrew.sqlite" if os.name != "nt" else str(HERE / "kaamcrew.sqlite"))
app = FastAPI(title="KaamCrew lite")
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store(DB_PATH)
    if not _store.menu_items():
        _store.load_menu(HERE / "demo" / "menu.json")
    return _store


class ChatIn(BaseModel):
    phone: str
    name: str | None = None
    text: str


class DecideIn(BaseModel):
    order_id: int
    decision: str
    eta_minutes: int | None = None
    note: str = ""


class SendIn(BaseModel):
    conversation_id: int
    text: str


class AvailIn(BaseModel):
    item_id: str
    available: bool


class PriceIn(BaseModel):
    item_id: str
    price: int
    floor_price: int


DEMO_LINES = ["biryani kitne ki hai? 2 plate chahiye, 900 mein do do", "theek hai, Gulshan block 6, 8 baje", "Ahmed"]


@app.get("/api/state")
def state():
    s = store()
    convs = []
    for c in s.conversations():
        msgs = s.messages(c["id"], limit=1)
        convs.append({**c, "last": msgs[-1]["text"] if msgs else ""})
    rules = s.all_rules()
    return {"llm": llm_available(), "orders": s.orders(), "conversations": convs, "menu": s.menu_items(),
            "counts": s.today_counts(), "shop": rules.get("shop.name", "Amna's Kitchen"), "rules": rules,
            "report": s.day_report() if hasattr(s, "day_report") else {},
            "audit": s.audit_rows(80)}


class PauseIn(BaseModel):
    conversation_id: int
    paused: bool


class ItemIn(BaseModel):
    item_id: str
    price: int
    floor_price: int
    prep_minutes: int
    daily_capacity: int
    available_today: bool


class RulesIn(BaseModel):
    rules: dict


@app.post("/api/pause")
def pause(body: PauseIn):
    store().set_paused(body.conversation_id, body.paused)
    return {"ok": True}


@app.post("/api/menu/item")
def menu_item(body: ItemIn):
    s = store()
    item = s.menu_item(body.item_id)
    if not item:
        raise HTTPException(404, "no such item")
    if body.floor_price > body.price or body.price <= 0 or body.prep_minutes <= 0 or body.daily_capacity < 0:
        raise HTTPException(400, "floor must be <= price; price and prep > 0; capacity >= 0")
    item.update(price=body.price, floor_price=body.floor_price, prep_minutes=body.prep_minutes,
                daily_capacity=body.daily_capacity, available_today=body.available_today)
    s.upsert_menu_item(item)
    s.audit("chef", "edit_menu", "menu_item", 0, f"{body.item_id} price {body.price} floor {body.floor_price}")
    return {"ok": True}


ALLOWED_RULES = {"shop.name", "chat.signature", "chat.greeting", "chat.tone", "chat.language", "chat.templates",
                 "negotiation.style", "negotiation.max_discount_pct", "negotiation.max_rounds",
                 "kitchen.hours", "kitchen.buffer_minutes", "kitchen.max_parallel_orders",
                 "delivery.areas", "delivery.pickup_allowed"}


@app.post("/api/rules")
def rules(body: RulesIn):
    s = store()
    for k, v in body.rules.items():
        if k in ALLOWED_RULES:
            s.set_rule(k, v)
    s.audit("chef", "edit_rules", "rules", 0, ", ".join(body.rules.keys())[:80])
    return {"ok": True}


@app.post("/api/seed")
def seed():
    s = store()
    out = {}
    for line in DEMO_LINES:
        out = agent.handle_inbound(s, "0300-1112222", "Sana", line, channel="sim")
    if out.get("order_id"):
        agent.chef_decide(s, out["order_id"], "confirm", eta_minutes=40)
    agent.handle_inbound(s, "0321-5556666", "Bilal", "haleem hai aaj? 3 portion 1000 mein", channel="sim")
    return {"ok": True}


@app.get("/api/messages/{conv_id}")
def messages(conv_id: int):
    return store().messages(conv_id, limit=60)


@app.post("/api/chat")
def chat(body: ChatIn):
    if not body.phone.strip() or not body.text.strip():
        raise HTTPException(400, "phone and text required")
    return agent.handle_inbound(store(), body.phone.strip(), (body.name or "").strip() or None, body.text.strip(), channel="sim")


@app.post("/api/decide")
def decide(body: DecideIn):
    try:
        return agent.chef_decide(store(), body.order_id, body.decision, eta_minutes=body.eta_minutes, note=body.note)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/send")
def send(body: SendIn):
    return agent.chef_send(store(), body.conversation_id, body.text)


@app.post("/api/delivered/{order_id}")
def delivered(order_id: int):
    store().mark_delivered(order_id)
    return {"ok": True}


@app.post("/api/menu/available")
def set_available(body: AvailIn):
    store().set_available(body.item_id, body.available)
    return {"ok": True}


@app.post("/api/menu/price")
def set_price(body: PriceIn):
    s = store()
    item = s.menu_item(body.item_id)
    if not item:
        raise HTTPException(404, "no such item")
    if body.floor_price > body.price or body.price <= 0:
        raise HTTPException(400, "floor must be <= price and price > 0")
    item.update(price=body.price, floor_price=body.floor_price)
    s.upsert_menu_item(item)
    s.audit("chef", "edit_menu", "menu_item", 0, f"{body.item_id} price {body.price} floor {body.floor_price}")
    return {"ok": True}


@app.post("/api/reset")
def reset():
    s = store()
    for t in ("conversations", "messages", "chef_orders", "conv_flags", "customers", "audit", "menu_items", "rules"):
        s.x(f"DELETE FROM {t}")
    s.load_menu(HERE / "demo" / "menu.json")
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def landing():
    """Pitch page; its buttons link to /app."""
    return (HERE / "landing.html").read_text(encoding="utf-8")


@app.get("/app", response_class=HTMLResponse)
def dashboard():
    return (HERE / "ui.html").read_text(encoding="utf-8")


@app.get("/dashboard.jpg")
def shot():
    return FileResponse(HERE / "dashboard.jpg", media_type="image/jpeg")


@app.get("/health")
def health():
    return JSONResponse({"ok": True, "llm": llm_available(), "db": DB_PATH})
