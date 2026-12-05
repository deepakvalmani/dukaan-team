"""Signed-in pages. Every page goes through `render`, which binds the shop store and fills the layout."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

import auth
import config
import wizard
from agents import llm_available
from mongo_store import ShopStore
from strings_ui import UI, humanise

router = APIRouter()


def page_context(request: Request, st: ShopStore, nav: str, **extra) -> dict:
    shop = request.state.shop
    user = request.state.user
    counts = st.today_counts()
    report = st.day_report(counts=counts)
    awaiting = report.get("awaiting", 0)
    pills = [
        {"kind": "on" if llm_available() else "warn", "text": "Assistant online" if llm_available() else "Assistant: fallback replies"},
        {"kind": "warn", "text": "WhatsApp: not connected"},
        {"kind": "on" if awaiting else "", "text": f"{awaiting} awaiting you"},
    ]
    kpis = [
        {"value": awaiting, "label": "Awaiting you", "hint": "orders ready for a decision", "color": "#F0A634"},
        {"value": report.get("confirmed", 0), "label": "Confirmed", "hint": f"{report.get('delivered', 0)} delivered", "color": "#25D366"},
        {"value": f"Rs {report.get('revenue', 0):,}", "label": "Revenue today", "hint": f"Rs {report.get('above_floor', 0):,} above floor", "color": "#1C4042"},
        {"value": counts.get("conversations", 0), "label": "Chats", "hint": f"{counts.get('auto_replies', 0)} replies sent for you", "color": "#1f4f8a"},
    ]
    ctx = {"shop": shop, "user": user, "nav": nav, "pills": pills, "kpis": kpis, "awaiting": awaiting,
           "counts": counts, "report": report, "csrf": auth.csrf_token(auth.session_token(request)), "rules": dict(shop.get("rules") or {}),
           "ui": UI, "public_link": f"{config.BASE_URL}/c/{shop['slug']}", "base_url": config.BASE_URL}
    ctx.update(extra)
    return ctx


def render(request: Request, template: str, nav: str, **extra):
    user = auth.current_user(request)
    shop = auth.current_shop(request, user)
    if not shop.get("setup_done") and not template.startswith("setup"):
        return RedirectResponse("/setup", status_code=303)
    st = auth.bind(request, shop)
    extra = {k: (v(st) if callable(v) else v) for k, v in extra.items()}  # lazy values get the bound store
    return request.app.state.templates.TemplateResponse(request, template, page_context(request, st, nav, **extra))


@router.get("/app")
def orders_page(request: Request):
    return render(request, "app/orders.html", "orders")


@router.get("/app/chat")
def chat_page(request: Request):
    return render(request, "app/chat.html", "chat")


@router.get("/app/menu")
def menu_page(request: Request):
    return render(request, "app/menu.html", "menu")


@router.get("/app/customers")
def customers_page(request: Request):
    return render(request, "app/customers.html", "customers",
                  customers=lambda st: st.customers())


@router.get("/app/settings")
@router.get("/settings")
def settings_page(request: Request):
    return render(request, "app/settings.html", "settings", timezones=wizard.TIMEZONES)


@router.get("/app/whatsapp")
def whatsapp_page(request: Request):
    return render(request, "app/whatsapp.html", "whatsapp",
                  hook_url=lambda st: f"{config.BASE_URL}/hook/{request.state.shop['slug']}/{request.state.shop.get('webhook_secret', '')}")


@router.get("/app/activity")
def activity_page(request: Request):
    return render(request, "app/activity.html", "activity",
                  log=lambda st: [humanise(a) for a in st.audit_rows(80) if a.get("action") != "paused"])
