"""Public routes: landing, login, Google OAuth, demo sign-in, logout, health."""
from __future__ import annotations

import secrets
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response

import auth
import config
import shops
from agents import llm_available
from config import SESSION_COOKIE, SESSION_DAYS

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
