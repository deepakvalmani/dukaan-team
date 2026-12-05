"""The five-step setup wizard (/setup/*). Works before the user has a shop (step 1 creates it)."""
from __future__ import annotations

from pathlib import Path

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

import auth
import config
import shops
import wizard
from wizard import STEPS

HERE = Path(__file__).resolve().parent
router = APIRouter()


def _shop_of(request: Request, user: dict) -> dict | None:
    sid = user.get("shop_id")
    if not sid:
        return None
    shop = request.app.state.mstore.db.shops.find_one({"_id": ObjectId(sid)})
    if shop:
        shop["_id"] = str(shop["_id"])
    return shop


def _render(request: Request, user: dict, shop: dict | None, step: str, errors: list[str] | None = None,
            values: dict | None = None):
    mstore = request.app.state.mstore
    rules = dict(shop.get("rules") or {}) if shop else {}
    st = mstore.for_shop(shop["_id"]) if shop else None
    v = {
        "name": shop["name"] if shop else "", "city": (shop or {}).get("city", ""),
        "whatsapp_number": (shop or {}).get("whatsapp_number", ""), "timezone": (shop or {}).get("timezone", "Asia/Karachi"),
        "language": rules.get("chat.language", "roman_urdu"), "signature": rules.get("chat.signature", ""),
        "greeting": rules.get("chat.greeting", ""), "slug": (shop or {}).get("slug", ""),
        "hours": rules.get("kitchen.hours", "11:00-22:00"), "pickup": rules.get("delivery.pickup_allowed", True),
        "style": rules.get("negotiation.style", "bundle_first"), "max_discount": rules.get("negotiation.max_discount_pct", 10),
        "max_rounds": rules.get("negotiation.max_rounds", 3), "tone": rules.get("chat.tone", "warm"),
        "sweetener": rules.get("negotiation.allow_free_addon_as_sweetener", True),
    }
    v.update(values or {})
    ctx = {
        "step": step, "steps": STEPS, "errors": errors or [], "v": v, "shop": shop, "user": user,
        "csrf": auth.csrf_token(auth.session_token(request)), "base_url": config.BASE_URL, "timezones": wizard.TIMEZONES,
        "items": (values or {}).get("items") or (st.menu_items() if st else []),
        "areas": (values or {}).get("areas") or rules.get("delivery.areas") or {},
        "public_link": f"{config.BASE_URL}/c/{shop['slug']}" if shop else "",
    }
    return request.app.state.templates.TemplateResponse(request, "setup.html", ctx)


async def _form(request: Request):
    form = await request.form()
    auth.require_csrf(request, form.get("csrf"))
    return form


def _advance(request: Request, shop: dict, step: str) -> RedirectResponse:
    nxt = wizard.next_step(step)
    request.app.state.mstore.db.shops.update_one({"_id": ObjectId(shop["_id"])}, {"$set": {"setup_step": nxt}})
    return RedirectResponse(f"/setup/{nxt}", status_code=303)


@router.get("/setup")
def setup_root(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    step = (shop or {}).get("setup_step") or "shop"
    return RedirectResponse(f"/setup/{step if step in STEPS else 'shop'}", status_code=303)


@router.get("/setup/{step}")
def setup_step(request: Request, step: str):
    if step not in STEPS:
        raise HTTPException(404)
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None and step != "shop":
        return RedirectResponse("/setup/shop", status_code=303)
    return _render(request, user, shop, step)


@router.post("/setup/shop")
async def setup_shop(request: Request):
    user = auth.current_user(request)
    form = await _form(request)
    data = {k: form.get(k, "") for k in ("name", "city", "whatsapp_number", "timezone", "language", "signature", "greeting")}
    errors = wizard.validate_shop(data)
    shop = _shop_of(request, user)
    if errors:
        return _render(request, user, shop, "shop", errors, data)
    mstore = request.app.state.mstore
    name = data["name"].strip()
    if shop is None:
        shop = shops.create_shop(mstore, user["_id"], name, city=data["city"].strip(),
                                 whatsapp_number=data["whatsapp_number"].strip(), timezone=data["timezone"],
                                 language=data["language"] or "roman_urdu")
    else:
        mstore.db.shops.update_one({"_id": ObjectId(shop["_id"])}, {"$set": {
            "name": name, "city": data["city"].strip(), "whatsapp_number": data["whatsapp_number"].strip(),
            "timezone": data["timezone"]}})
    st = mstore.for_shop(shop["_id"])
    if data["language"]:
        if data["language"] != st.rule("chat.language"):
            fresh = shops.default_rules(name, data["language"])
            for k in ("chat.greeting", "chat.outside_hours_message", "chat.templates"):
                st.set_rule(k, fresh[k])
        st.set_rule("chat.language", data["language"])
    st.set_rule("shop.name", name)
    st.set_rule("chat.signature", data["signature"].strip() or f"- {name}")
    if data["greeting"].strip():
        st.set_rule("chat.greeting", data["greeting"].strip())
    return _advance(request, shop, "shop")


@router.post("/setup/menu")
async def setup_menu(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    form = await _form(request)
    rows = wizard.items_from_form(form)
    errors = wizard.validate_items(rows)
    if errors:
        return _render(request, user, shop, "menu", errors, {"items": rows})
    st = request.app.state.mstore.for_shop(shop["_id"])
    for r in rows:
        existing = st.menu_item(wizard.slug(r["name"]))
        item = dict(existing or {})
        item.update({"id": wizard.slug(r["name"]), "name": r["name"], "price": int(r["price"]), "floor_price": int(r["floor_price"]),
                     "prep_minutes": int(r["prep_minutes"]), "daily_capacity": int(r["daily_capacity"]),
                     "description": r["description"]})
        st.upsert_menu_item(item)
    st.audit("chef", "edit_menu", "menu", 0, f"setup: {len(rows)} items saved")
    return _advance(request, shop, "menu")


@router.post("/setup/sample-menu")
async def setup_sample_menu(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    await _form(request)
    st = request.app.state.mstore.for_shop(shop["_id"])
    import json
    data = json.loads((HERE / "demo" / "menu.json").read_text(encoding="utf-8"))
    for item in data.get("items", []):
        st.upsert_menu_item(item)
    st.audit("chef", "edit_menu", "menu", 0, "setup: sample menu loaded")
    return RedirectResponse("/setup/menu", status_code=303)


@router.post("/setup/delivery")
async def setup_delivery(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    form = await _form(request)
    areas = wizard.areas_from_form(form)
    hours = str(form.get("hours") or "").strip()
    errors = wizard.validate_delivery(areas, hours)
    if errors:
        return _render(request, user, shop, "delivery", errors, {"areas": areas, "hours": hours, "pickup": bool(form.get("pickup"))})
    st = request.app.state.mstore.for_shop(shop["_id"])
    st.set_rule("delivery.areas", wizard.clean_areas(areas))
    st.set_rule("delivery.pickup_allowed", bool(form.get("pickup")))
    st.set_rule("kitchen.hours", hours)
    st.audit("chef", "edit_rules", "rules", 0, "setup: delivery areas, pickup, hours")
    return _advance(request, shop, "delivery")


@router.post("/setup/style")
async def setup_style(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    form = await _form(request)
    data = {k: form.get(k, "") for k in ("negotiation.style", "negotiation.max_discount_pct", "negotiation.max_rounds",
                                          "chat.tone", "chat.language")}
    errors = wizard.validate_rules(data)
    if errors:
        vals = {"style": data["negotiation.style"], "max_discount": data["negotiation.max_discount_pct"],
                "max_rounds": data["negotiation.max_rounds"], "tone": data["chat.tone"], "language": data["chat.language"],
                "sweetener": bool(form.get("sweetener"))}
        return _render(request, user, shop, "style", errors, vals)
    st = request.app.state.mstore.for_shop(shop["_id"])
    st.set_rule("negotiation.style", data["negotiation.style"])
    st.set_rule("negotiation.max_discount_pct", int(data["negotiation.max_discount_pct"]))
    st.set_rule("negotiation.max_rounds", int(data["negotiation.max_rounds"]))
    st.set_rule("negotiation.allow_free_addon_as_sweetener", bool(form.get("sweetener")))
    if data["chat.tone"]:
        st.set_rule("chat.tone", data["chat.tone"])
    if data["chat.language"]:
        st.set_rule("chat.language", data["chat.language"])
    st.audit("chef", "edit_rules", "rules", 0, "setup: selling style")
    return _advance(request, shop, "style")


@router.post("/setup/skip/{step}")
async def setup_skip(request: Request, step: str):
    if step not in STEPS:
        raise HTTPException(404)
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    await _form(request)
    return _advance(request, shop, step)


@router.post("/setup/done")
async def setup_done(request: Request):
    user = auth.current_user(request)
    shop = _shop_of(request, user)
    if shop is None:
        return RedirectResponse("/setup/shop", status_code=303)
    await _form(request)
    request.app.state.mstore.db.shops.update_one({"_id": ObjectId(shop["_id"])},
                                                 {"$set": {"setup_done": True, "setup_step": "done"}})
    return RedirectResponse("/app", status_code=303)
