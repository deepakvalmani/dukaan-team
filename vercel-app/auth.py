"""Sessions, Google sign-in and CSRF for the KaamCrew app.

Sessions are server-side: the cookie holds a random token, Mongo holds sha256(token) with an
expiry. Google OAuth is the only real sign-in; `POST /auth/demo` (Task 7) creates a throwaway
shop and a session without Google.
"""
from __future__ import annotations

import contextvars
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from bson import ObjectId
from fastapi import HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pymongo import ReturnDocument

import config
import customer_agent
from config import SESSION_COOKIE, SESSION_DAYS, env
from mongo_store import MongoStore, ShopStore

SESSION_SECRET: str = env("SESSION_SECRET") or secrets.token_urlsafe(32)
GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"


def utcnow() -> datetime:
    """Naive UTC (Mongo stores naive datetimes; sessions compare against this)."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_out(doc: dict | None) -> dict | None:
    if not doc:
        return None
    doc = dict(doc)
    doc["_id"] = str(doc["_id"])
    return doc


# ---------- sessions ----------
def create_session(mstore: MongoStore, user_id: str, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    mstore.db.sessions.insert_one({"_id": _hash(token), "user_id": str(user_id), "created_at": now,
                                   "expires_at": now + timedelta(days=SESSION_DAYS)})
    return token


def resolve_session(mstore: MongoStore, token: str | None, now: datetime) -> dict | None:
    if not token:
        return None
    s = mstore.db.sessions.find_one({"_id": _hash(token)})
    if not s or s["expires_at"] <= now:
        return None
    try:
        user = mstore.db.users.find_one({"_id": ObjectId(s["user_id"])})
    except Exception:
        return None
    return _user_out(user)


def delete_session(mstore: MongoStore, token: str | None) -> None:
    if token:
        mstore.db.sessions.delete_one({"_id": _hash(token)})


# ---------- google ----------
def upsert_google_user(mstore: MongoStore, info: dict) -> dict:
    now = utcnow()
    doc = mstore.db.users.find_one_and_update(
        {"google_sub": info["sub"]},
        {"$set": {"email": info.get("email"), "name": info.get("name") or info.get("email"),
                  "picture": info.get("picture"), "last_login_at": now},
         "$setOnInsert": {"google_sub": info["sub"], "created_at": now}},
        upsert=True, return_document=ReturnDocument.AFTER)
    return _user_out(doc)  # type: ignore[return-value]


def google_auth_url(state: str, nonce: str) -> str:
    params = {
        "client_id": env("GOOGLE_CLIENT_ID", ""), "redirect_uri": f"{config.BASE_URL}/auth/google/callback",
        "response_type": "code", "scope": "openid email profile", "state": state, "nonce": nonce,
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH}?{urlencode(params)}"


def exchange_code(code: str) -> dict:
    data = {
        "code": code, "client_id": env("GOOGLE_CLIENT_ID", ""), "client_secret": env("GOOGLE_CLIENT_SECRET", ""),
        "redirect_uri": f"{config.BASE_URL}/auth/google/callback", "grant_type": "authorization_code",
    }
    with httpx.Client(timeout=15) as http:
        tok = http.post(GOOGLE_TOKEN, data=data)
        tok.raise_for_status()
        access = tok.json()["access_token"]
        info = http.get(GOOGLE_USERINFO, headers={"Authorization": f"Bearer {access}"})
        info.raise_for_status()
        return info.json()


# ---------- csrf ----------
def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(SESSION_SECRET, salt="kc-csrf")


def csrf_token(session_token: str | None) -> str:
    return _serializer().dumps(_hash(session_token or ""))


def check_csrf(session_token: str | None, token: str | None) -> bool:
    if not token:
        return False
    try:
        return _serializer().loads(token, max_age=SESSION_DAYS * 86400) == _hash(session_token or "")
    except BadSignature:
        return False


# ---------- fastapi deps ----------
def _redirect(location: str) -> HTTPException:
    return HTTPException(status_code=303, headers={"Location": location})


def session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


def current_user(request: Request) -> dict:
    mstore: MongoStore = request.app.state.mstore
    user = resolve_session(mstore, session_token(request), utcnow())
    if not user:
        raise _redirect("/login")
    request.state.user = user
    return user


def current_shop(request: Request, user: dict) -> dict:
    mstore: MongoStore = request.app.state.mstore
    sid = user.get("shop_id")
    if not sid:
        raise _redirect("/setup")
    try:
        shop = mstore.db.shops.find_one({"_id": ObjectId(sid)})
    except Exception:
        shop = None
    if not shop:
        raise _redirect("/login")
    shop["_id"] = str(shop["_id"])
    request.state.shop = shop
    return shop


FROZEN_NOW: datetime | None = None  # tests pin the agent clock here


def shop_now(shop: dict) -> datetime:
    """Naive local time in the shop's timezone (the agent's clock)."""
    if FROZEN_NOW is not None:
        return FROZEN_NOW
    tz = ZoneInfo(shop.get("timezone") or "Asia/Karachi")
    return datetime.now(tz).replace(tzinfo=None)


# The agent reads the clock through a module-level `now_fn`. Requests run concurrently in a thread
# pool, so the current shop lives in a ContextVar (per request) and `now_fn` is installed once.
_shop_ctx: contextvars.ContextVar[dict | None] = contextvars.ContextVar("kc_shop", default=None)
customer_agent.now_fn = lambda: shop_now(_shop_ctx.get() or {})


def bind(request: Request, shop: dict | None = None) -> ShopStore:
    """ShopStore for the signed-in chef's shop; rolls the daily counters and sets the request's clock."""
    mstore: MongoStore = request.app.state.mstore
    if shop is None:
        shop = current_shop(request, current_user(request))
    _shop_ctx.set(shop)
    st = mstore.for_shop(shop["_id"])
    st.now_fn = lambda: shop_now(shop)
    st.reset_sold_if_new_day(shop_now(shop).strftime("%Y-%m-%d"))
    return st


def api_user(request: Request) -> dict:
    """Like current_user but answers 401 JSON instead of a redirect (for /api/*)."""
    mstore: MongoStore = request.app.state.mstore
    user = resolve_session(mstore, session_token(request), utcnow())
    if not user:
        raise HTTPException(status_code=401, detail="sign in first")
    request.state.user = user
    return user


def require_not_demo(shop: dict) -> None:
    """Demo shops are shared throwaways: no rename, slug change, profile edit or deletion."""
    if shop.get("demo"):
        raise HTTPException(status_code=403, detail="not available in the demo kitchen; sign in with Google to get your own shop")


def require_csrf(request: Request, token: Any) -> None:
    if not check_csrf(session_token(request), token):
        raise HTTPException(status_code=403, detail="bad csrf token")
