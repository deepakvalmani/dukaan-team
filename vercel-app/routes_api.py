"""Session-bound JSON API used by the app pages. Every route resolves the chef's shop first."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import auth
import customer_agent as agent
from agents import llm_available
from mongo_store import ShopStore

router = APIRouter(prefix="/api")


class ChatIn(BaseModel):
    phone: str
    name: str | None = None
    text: str
    csrf: str | None = None


class DecideIn(BaseModel):
    order_id: str
    decision: str
    eta_minutes: int | None = None
    note: str = ""
    csrf: str | None = None


class SendIn(BaseModel):
    conversation_id: str
    text: str
    csrf: str | None = None


class PauseIn(BaseModel):
    conversation_id: str
    paused: bool
    csrf: str | None = None


class Csrf(BaseModel):
    csrf: str | None = None


def ctx(request: Request) -> ShopStore:
    """User + shop + bound store, or 401 JSON (fetch) / 303 to /login (navigation)."""
    wants_json = "application/json" in request.headers.get("accept", "") or request.method != "GET" \
        or request.headers.get("x-requested-with")
    user = auth.resolve_session(request.app.state.mstore, auth.session_token(request), auth.utcnow())
    if not user:
        if wants_json:
            raise HTTPException(401, "sign in first")
        raise HTTPException(303, headers={"Location": "/login"})
    request.state.user = user
    shop = auth.current_shop(request, user)
    return auth.bind(request, shop)


def guard(request: Request, body_csrf: str | None = None) -> ShopStore:
    """ctx + CSRF for state-changing calls (header X-CSRF or body.csrf)."""
    st = ctx(request)
    auth.require_csrf(request, request.headers.get("x-csrf") or body_csrf)
    return st


def shop_summary(request: Request) -> dict:
    shop = request.state.shop
    return {"name": shop.get("name"), "slug": shop.get("slug"), "demo": bool(shop.get("demo")), "city": shop.get("city", ""),
            "timezone": shop.get("timezone"), "expires_at": str(shop.get("expires_at") or "")}


@router.get("/state")
def state(request: Request):
    st = ctx(request)
    convs = []
    for c in st.conversations():
        msgs = st.messages(c["id"], limit=1)
        convs.append({**c, "last": msgs[-1]["text"] if msgs else ""})
    rules = st.all_rules()
    user = request.state.user
    return {"llm": llm_available(), "orders": st.orders(), "conversations": convs, "menu": st.menu_items(),
            "counts": st.today_counts(), "shop": shop_summary(request), "rules": rules, "report": st.day_report(),
            "audit": st.audit_rows(80), "customers": st.customers(), "flags": st.flags("open"),
            "user": {"name": user.get("name"), "email": user.get("email"), "picture": user.get("picture")}}


@router.get("/messages/{conv_id}")
def messages(request: Request, conv_id: str):
    st = ctx(request)
    if not st.conversation(conv_id):
        raise HTTPException(404, "no such conversation")
    return st.messages(conv_id, limit=60)


@router.post("/chat")
def chat(request: Request, body: ChatIn):
    st = guard(request, body.csrf)
    if not body.phone.strip() or not body.text.strip():
        raise HTTPException(400, "phone and text required")
    return agent.handle_inbound(st, body.phone.strip(), (body.name or "").strip() or None, body.text.strip()[:2000], channel="sim")


@router.post("/decide")
def decide(request: Request, body: DecideIn):
    st = guard(request, body.csrf)
    if not st.order(body.order_id):
        raise HTTPException(404, "no such order")
    try:
        return agent.chef_decide(st, body.order_id, body.decision, eta_minutes=body.eta_minutes, note=body.note)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/send")
def send(request: Request, body: SendIn):
    st = guard(request, body.csrf)
    if not st.conversation(body.conversation_id):
        raise HTTPException(404, "no such conversation")
    if not body.text.strip():
        raise HTTPException(400, "text required")
    return agent.chef_send(st, body.conversation_id, body.text.strip()[:2000])


@router.post("/delivered/{order_id}")
def delivered(request: Request, order_id: str, body: Csrf | None = None):
    st = guard(request, body.csrf if body else None)
    if not st.order(order_id):
        raise HTTPException(404, "no such order")
    st.mark_delivered(order_id)
    return {"ok": True}


@router.post("/pause")
def pause(request: Request, body: PauseIn):
    st = guard(request, body.csrf)
    if not st.conversation(body.conversation_id):
        raise HTTPException(404, "no such conversation")
    st.set_paused(body.conversation_id, body.paused)
    return {"ok": True}


@router.get("/csrf")
def csrf(request: Request):
    ctx(request)
    return {"csrf": auth.csrf_token(auth.session_token(request))}
