"""Session-bound JSON API used by the app pages. Every route resolves the chef's shop first."""
from __future__ import annotations

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import auth
import customer_agent as agent
import shops
import wizard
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
    raw_convs = st.conversations()
    last = st.last_messages([c["id"] for c in raw_convs])
    convs = [{**c, "last": last.get(c["id"], "")} for c in raw_convs]
    orders = st.orders()
    counts = st.today_counts()
    rules = dict(request.state.shop.get("rules") or {})  # the shop doc is already loaded by ctx
    user = request.state.user
    return {"llm": llm_available(), "orders": orders, "conversations": convs, "menu": st.menu_items(),
            "counts": counts, "shop": shop_summary(request), "rules": rules,
            "report": st.day_report(orders, raw_convs, counts),
            "audit": st.audit_rows(80), "customers": st.customers(), "flags": st.flags("open"),
            "user": {"name": user.get("name"), "email": user.get("email"), "picture": user.get("picture")}}


@router.get("/customers")
def customers(request: Request):
    return ctx(request).customers()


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


# ---------- menu & rules ----------
class ItemIn(BaseModel):
    item_id: str | None = None
    name: str
    price: int
    floor_price: int
    prep_minutes: int = 30
    daily_capacity: int = 20
    available_today: bool = True
    description: str = ""
    csrf: str | None = None


class DetailsIn(BaseModel):
    item_id: str
    ingredients: list[str] = []
    allergens: list[str] = []
    add_ons: list[dict] = []
    portions: list[str] = []
    description: str | None = None
    csrf: str | None = None


class AvailIn(BaseModel):
    item_id: str
    available: bool
    csrf: str | None = None


class ItemRef(BaseModel):
    item_id: str
    csrf: str | None = None


class RulesIn(BaseModel):
    rules: dict
    csrf: str | None = None


class ProfileIn(BaseModel):
    model_config = {"populate_by_name": True}
    shop_name: str = Field(alias="shop.name")
    signature: str = Field(alias="chat.signature")
    greeting: str = Field(alias="chat.greeting")
    tone: str = Field("warm", alias="chat.tone")
    language: str = Field("roman_urdu", alias="chat.language")
    templates: list[str] = Field([], alias="chat.templates")
    csrf: str | None = None


ALLOWED_RULES = {"negotiation.style", "negotiation.max_discount_pct", "negotiation.max_rounds",
                 "negotiation.allow_free_addon_as_sweetener", "kitchen.hours", "kitchen.buffer_minutes",
                 "kitchen.max_parallel_orders", "delivery.areas", "delivery.pickup_allowed",
                 "chat.outside_hours_message"}


@router.post("/menu/item")
def menu_item(request: Request, body: ItemIn):
    st = guard(request, body.csrf)
    row = {"name": body.name.strip(), "price": body.price, "floor_price": body.floor_price,
           "prep_minutes": body.prep_minutes, "daily_capacity": body.daily_capacity}
    errors = wizard.validate_items([row])
    if errors:
        raise HTTPException(400, "; ".join(errors))
    iid = body.item_id or wizard.slug(body.name)
    existing = st.menu_item(iid)
    if body.item_id and not existing:
        raise HTTPException(404, "no such item")
    item = dict(existing or {})
    item.update({"id": iid, "name": row["name"], "price": body.price, "floor_price": body.floor_price,
                 "prep_minutes": body.prep_minutes, "daily_capacity": body.daily_capacity,
                 "available_today": body.available_today, "description": body.description.strip()})
    st.upsert_menu_item(item)
    st.audit("chef", "edit_menu", "menu_item", 0, f"{iid} price {body.price} floor {body.floor_price}" + ("" if existing else " (new)"))
    return {"ok": True, "item_id": iid}


@router.post("/menu/details")
def menu_details(request: Request, body: DetailsIn):
    st = guard(request, body.csrf)
    item = st.menu_item(body.item_id)
    if not item:
        raise HTTPException(404, "no such item")
    add_ons = []
    for a in body.add_ons:
        name = str(a.get("name") or "").strip()
        if not name:
            continue
        try:
            price = int(a.get("price") or 0)
        except (TypeError, ValueError):
            raise HTTPException(400, f"add-on {name}: price must be a number")
        if price < 0:
            raise HTTPException(400, f"add-on {name}: price cannot be negative")
        add_ons.append({"name": name, "price": price})
    item.update({"ingredients": [s.strip() for s in body.ingredients if s.strip()],
                 "allergens": [s.strip() for s in body.allergens if s.strip()],
                 "portions": [s.strip() for s in body.portions if s.strip()], "add_ons": add_ons})
    if body.description is not None:
        item["description"] = body.description.strip()
    st.upsert_menu_item(item)
    st.audit("chef", "edit_menu", "menu_item", 0, f"{body.item_id} details")
    return {"ok": True}


@router.post("/menu/available")
def menu_available(request: Request, body: AvailIn):
    st = guard(request, body.csrf)
    if not st.menu_item(body.item_id):
        raise HTTPException(404, "no such item")
    st.set_available(body.item_id, body.available)
    return {"ok": True}


@router.post("/menu/delete")
def menu_delete(request: Request, body: ItemRef):
    st = guard(request, body.csrf)
    if not st.delete_menu_item(body.item_id):
        raise HTTPException(404, "no such item")
    st.audit("chef", "edit_menu", "menu_item", 0, f"{body.item_id} deleted")
    return {"ok": True}


@router.post("/rules")
def rules(request: Request, body: RulesIn):
    st = guard(request, body.csrf)
    update = {k: v for k, v in body.rules.items() if k in ALLOWED_RULES}
    if not update:
        raise HTTPException(400, "nothing to change")
    merged = {**st.all_rules(), **update}
    if "delivery.areas" in update:
        areas = update["delivery.areas"]
        if not isinstance(areas, dict):
            raise HTTPException(400, "delivery areas must be a map of area to fee")
        errs = wizard.validate_delivery(areas, str(merged.get("kitchen.hours") or "11:00-22:00"))
        if errs:
            raise HTTPException(400, "; ".join(errs))
        update["delivery.areas"] = wizard.clean_areas(areas)
    errors = wizard.validate_rules(merged)
    if errors:
        raise HTTPException(400, "; ".join(errors))
    for k, v in update.items():
        st.set_rule(k, v)
    st.audit("chef", "edit_rules", "rules", 0, ", ".join(update.keys())[:80])
    return {"ok": True}


@router.post("/profile")
def profile(request: Request, body: ProfileIn):
    st = guard(request, body.csrf)
    name = body.shop_name.strip()
    if not 2 <= len(name) <= 60:
        raise HTTPException(400, "shop name must be 2 to 60 characters")
    if not body.signature.strip() or not body.greeting.strip():
        raise HTTPException(400, "signature and greeting cannot be empty")
    if body.language not in wizard.LANGS:
        raise HTTPException(400, "language must be roman_urdu, english or mixed")
    if body.tone not in wizard.TONES:
        raise HTTPException(400, "tone must be warm, short or formal")
    for k, v in {"shop.name": name, "chat.signature": body.signature.strip(), "chat.greeting": body.greeting.strip(),
                 "chat.tone": body.tone, "chat.language": body.language,
                 "chat.templates": [t.strip() for t in body.templates if t.strip()][:12]}.items():
        st.set_rule(k, v)
    request.app.state.mstore.db.shops.update_one({"_id": ObjectId(request.state.shop["_id"])}, {"$set": {"name": name}})
    st.audit("chef", "edit_profile", "shop", 0, "profile and greeting")
    return {"ok": True}


# ---------- settings ----------
class ShopSettingsIn(BaseModel):
    name: str
    city: str = ""
    whatsapp_number: str = ""
    timezone: str = "Asia/Karachi"
    csrf: str | None = None


class SlugIn(BaseModel):
    slug: str
    csrf: str | None = None


@router.post("/settings/shop")
def settings_shop(request: Request, body: ShopSettingsIn):
    st = guard(request, body.csrf)
    auth.require_not_demo(request.state.shop)
    errors = wizard.validate_shop({"name": body.name, "timezone": body.timezone, "whatsapp_number": body.whatsapp_number})
    if errors:
        raise HTTPException(400, "; ".join(errors))
    name = body.name.strip()
    request.app.state.mstore.db.shops.update_one({"_id": ObjectId(request.state.shop["_id"])}, {"$set": {
        "name": name, "city": body.city.strip(), "whatsapp_number": body.whatsapp_number.strip(), "timezone": body.timezone}})
    st.set_rule("shop.name", name)
    st.audit("chef", "edit_profile", "shop", 0, "shop details")
    return {"ok": True}


class ProfileNameIn(BaseModel):
    name: str
    csrf: str | None = None


@router.post("/settings/profile")
def settings_profile(request: Request, body: ProfileNameIn):
    guard(request, body.csrf)
    auth.require_not_demo(request.state.shop)
    name = body.name.strip()
    if not 1 <= len(name) <= 60:
        raise HTTPException(400, "name must be 1 to 60 characters")
    request.app.state.mstore.db.users.update_one({"_id": ObjectId(request.state.user["_id"])}, {"$set": {"name": name}})
    return {"ok": True}


@router.post("/settings/slug")
def settings_slug(request: Request, body: SlugIn):
    guard(request, body.csrf)
    auth.require_not_demo(request.state.shop)
    slug = body.slug.strip()
    if not slug or shops.slugify(slug) != slug or len(slug) < 3:
        raise HTTPException(400, "use lowercase letters, numbers and dashes only, at least 3 characters")
    mstore = request.app.state.mstore
    taken = mstore.db.shops.find_one({"slug": slug}, {"_id": 1})
    if taken and str(taken["_id"]) != request.state.shop["_id"]:
        raise HTTPException(400, "that link is already taken")
    mstore.db.shops.update_one({"_id": ObjectId(request.state.shop["_id"])}, {"$set": {"slug": slug}})
    return {"ok": True, "slug": slug}


@router.post("/settings/clear-chats")
def settings_clear_chats(request: Request, body: Csrf | None = None):
    st = guard(request, body.csrf if body else None)
    st.clear_chats()
    st.audit("chef", "edit_profile", "shop", 0, "cleared all chats and orders")
    return {"ok": True}


@router.post("/settings/webhook-secret")
def settings_webhook_secret(request: Request, body: Csrf | None = None):
    st = guard(request, body.csrf if body else None)
    secret = shops.regenerate_webhook_secret(request.app.state.mstore, request.state.shop["_id"])
    st.audit("chef", "edit_profile", "shop", 0, "regenerated the WhatsApp webhook secret")
    return {"ok": True, "secret": secret}


@router.post("/settings/delete-shop")
def settings_delete_shop(request: Request, body: Csrf | None = None):
    guard(request, body.csrf if body else None)
    auth.require_not_demo(request.state.shop)
    shops.delete_shop(request.app.state.mstore, request.state.shop["_id"])
    return {"ok": True, "redirect": "/setup"}


@router.get("/csrf")
def csrf(request: Request):
    ctx(request)
    return {"csrf": auth.csrf_token(auth.session_token(request))}
