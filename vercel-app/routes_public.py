"""Public routes: landing, login, Google OAuth, demo sign-in, logout, health."""
from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

import auth
import config
import customer_agent as agent
import shops
from agents import llm_available
from config import SESSION_COOKIE, SESSION_DAYS
from mongo_store import ShopStore

HERE = Path(__file__).resolve().parent
router = APIRouter()


def set_session_cookie(resp: Response, token: str) -> None:
    resp.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax",
                    secure=config.COOKIE_SECURE, path="/")


def _templates(request: Request):
    return request.app.state.templates


@router.get("/")
def landing(request: Request):
    return _templates(request).TemplateResponse(request, "landing.html", {})


@router.get("/login")
def login(request: Request, error: str = ""):
    return _templates(request).TemplateResponse(request, "login.html",
                                                {"demo_mode": config.is_demo_mode(), "error": error})


@router.get("/auth/google")
def google_start(request: Request):
    if config.is_demo_mode():
        return RedirectResponse("/login?error=Google+sign-in+is+not+configured", status_code=303)
    state, nonce = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    resp = RedirectResponse(auth.google_auth_url(state, nonce), status_code=303)
    resp.set_cookie("kc_oauth", state, max_age=600, httponly=True, samesite="lax", secure=config.COOKIE_SECURE, path="/")
    return resp


@router.get("/auth/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if error or not code or not state or state != request.cookies.get("kc_oauth"):
        return RedirectResponse("/login?error=Sign-in+was+cancelled+or+expired,+please+try+again", status_code=303)
    try:
        info = auth.exchange_code(code)
    except Exception:
        return RedirectResponse("/login?error=Google+did+not+accept+the+sign-in,+please+try+again", status_code=303)
    mstore = request.app.state.mstore
    user = auth.upsert_google_user(mstore, info)
    token = auth.create_session(mstore, user["_id"], auth.utcnow())
    resp = RedirectResponse("/app" if user.get("shop_id") else "/setup", status_code=303)
    resp.delete_cookie("kc_oauth", path="/")
    set_session_cookie(resp, token)
    return resp


@router.post("/auth/demo")
def demo_login(request: Request):
    mstore = request.app.state.mstore
    now = auth.utcnow()
    shops.purge_expired_demos(mstore, now)
    user, _shop = shops.create_demo_shop(mstore, now)
    token = auth.create_session(mstore, user["_id"], now)
    resp = RedirectResponse("/app", status_code=303)
    set_session_cookie(resp, token)
    return resp


@router.post("/logout")
def logout(request: Request):
    auth.delete_session(request.app.state.mstore, request.cookies.get(SESSION_COOKIE))
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie(SESSION_COOKIE, path="/")
    return resp


# ---------- public chat link (no sign-in; one shop per slug) ----------
class PublicChatIn(BaseModel):
    phone: str
    name: str | None = None
    text: str


SLOW_DOWN = {"roman_urdu": "Thora rukiye, bohat messages aa gaye. 10 min baad try karein.",
             "english": "Please slow down, too many messages. Try again in 10 minutes."}


def _public_shop(request: Request, slug: str) -> tuple[dict, "ShopStore"]:
    mstore = request.app.state.mstore
    shop = mstore.db.shops.find_one({"slug": slug, "setup_done": True})
    if not shop:
        raise HTTPException(404, "no such kitchen")
    shop["_id"] = str(shop["_id"])
    request.state.shop = shop
    return shop, auth.bind(request, shop)


def _clean_phone(phone: str) -> str:
    return "".join(ch for ch in (phone or "") if ch.isdigit() or ch in "+-")[:20]


@router.get("/c/{slug}")
def public_chat_page(request: Request, slug: str):
    shop, st = _public_shop(request, slug)
    rules = st.all_rules()
    return _templates(request).TemplateResponse(request, "public_chat.html", {
        "shop": shop, "slug": slug, "greeting": rules.get("chat.greeting") or f"Welcome to {shop['name']}!",
        "english": rules.get("chat.language") == "english", "menu": st.menu_items(available_only=True)})


@router.post("/api/public/{slug}/chat")
def public_chat(request: Request, slug: str, body: PublicChatIn):
    shop, st = _public_shop(request, slug)
    phone, text = _clean_phone(body.phone), (body.text or "").strip()
    if not phone or not text:
        raise HTTPException(400, "phone and text required")
    if request.app.state.mstore.rate_limit_hit(f"pub:{slug}:{phone}", 20, 600, auth.utcnow()):
        lang = st.rule("chat.language") or "roman_urdu"
        return JSONResponse({"reply": SLOW_DOWN.get(lang, SLOW_DOWN["roman_urdu"]), "rate_limited": True}, status_code=429)
    return agent.handle_inbound(st, phone, (body.name or "").strip()[:60] or None, text[:2000], channel="web")


@router.get("/api/public/{slug}/messages")
def public_messages(request: Request, slug: str, phone: str = ""):
    shop, st = _public_shop(request, slug)
    phone = _clean_phone(phone)
    cust = request.app.state.mstore.db.customers.find_one({"shop_id": shop["_id"], "phone": phone}, {"_id": 1}) if phone else None
    if not cust:
        return {"messages": [], "state": None}
    conv = request.app.state.mstore.db.conversations.find_one(
        {"shop_id": shop["_id"], "customer_id": str(cust["_id"])}, sort=[("seq", -1)])
    if not conv:
        return {"messages": [], "state": None}
    msgs = [{"direction": m["direction"], "text": m["text"], "ts": m.get("ts")} for m in st.messages(conv["_id"], limit=60)]
    return {"messages": msgs, "state": conv.get("state"), "agent_paused": bool(conv.get("agent_paused"))}


# ---------- WhatsApp webhook (per-shop secret URL; AutoResponder-for-WA shape or plain) ----------
@router.post("/hook/{slug}/{secret}")
async def whatsapp_hook(request: Request, slug: str, secret: str):
    mstore = request.app.state.mstore
    shop = mstore.db.shops.find_one({"slug": slug, "setup_done": True})
    if not shop or not secret or not secrets.compare_digest(str(shop.get("webhook_secret") or ""), secret):
        raise HTTPException(404, "no such hook")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "json body required")
    if not isinstance(body, dict):
        raise HTTPException(400, "json object required")
    q = body.get("query") if isinstance(body.get("query"), dict) else {}
    phone = _clean_phone(str(body.get("phone") or q.get("sender") or ""))
    text = str(body.get("text") or body.get("message") or q.get("message") or "").strip()
    name = str(body.get("name") or q.get("senderName") or body.get("senderName") or "").strip()[:60] or None
    if not phone or not text:
        raise HTTPException(400, "sender and message required")
    if mstore.rate_limit_hit(f"hook:{slug}", 120, 60, auth.utcnow()):
        return JSONResponse({"reply": "", "replies": []}, status_code=429)
    shop["_id"] = str(shop["_id"])
    request.state.shop = shop
    st = auth.bind(request, shop)
    out = agent.handle_inbound(st, phone, name, text[:2000], channel="whatsapp")
    reply = out.get("reply") or ""
    return {**out, "replies": [{"message": reply}] if reply else []}


@router.get("/dashboard.jpg")
def shot():
    return FileResponse(HERE / "dashboard.jpg", media_type="image/jpeg")


@router.get("/health")
def health(request: Request):
    db = "ok"
    try:
        request.app.state.mstore.db.command("ping")
    except Exception as exc:  # noqa: BLE001
        db = f"error: {type(exc).__name__}"
    return JSONResponse({"ok": True, "llm": llm_available(), "db": db, "google": not config.is_demo_mode()})
