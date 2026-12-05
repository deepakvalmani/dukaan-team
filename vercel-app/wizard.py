"""Setup wizard: step order, form parsing and validation (same rules as the Streamlit menu editor)."""
from __future__ import annotations

import re
from typing import Any
from zoneinfo import ZoneInfo

STEPS = ["shop", "menu", "delivery", "style", "done"]
STYLES = ("bundle_first", "flexible", "firm")
TONES = ("warm", "short", "formal")
LANGS = ("roman_urdu", "english", "mixed")
TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Riyadh", "Asia/Kolkata", "Asia/Dhaka", "Europe/London",
             "Europe/Berlin", "America/New_York", "America/Chicago", "America/Los_Angeles", "America/Toronto",
             "Australia/Sydney"]
HOURS_RE = re.compile(r"(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})")


def next_step(step: str) -> str:
    i = STEPS.index(step) if step in STEPS else -1
    return STEPS[min(i + 1, len(STEPS) - 1)]


def _int(v: Any) -> int | None:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")


def validate_shop(form: dict) -> list[str]:
    errs: list[str] = []
    name = str(form.get("name") or "").strip()
    if not 2 <= len(name) <= 60:
        errs.append("shop name must be 2 to 60 characters")
    tz = str(form.get("timezone") or "").strip()
    try:
        ZoneInfo(tz)
    except Exception:  # noqa: BLE001 - any failure means not a timezone
        errs.append("timezone must be a valid name like Asia/Karachi")
    wa = str(form.get("whatsapp_number") or "").strip()
    if wa and not re.fullmatch(r"[+\d][\d\- ]{5,19}", wa):
        errs.append("WhatsApp number may only contain digits, + and -")
    if form.get("language") not in (None, "", *LANGS):
        errs.append("language must be roman_urdu, english or mixed")
    return errs


def validate_items(rows: list[dict]) -> list[str]:
    errs: list[str] = []
    seen: set[str] = set()
    for i, r in enumerate(rows, start=1):
        name = str(r.get("name") or "").strip()
        label = name or f"row {i}"
        if not name:
            errs.append(f"row {i}: name is required")
        key = slug(name)
        if name and key in seen:
            errs.append(f"{label}: duplicate item")
        seen.add(key)
        price, floor = _int(r.get("price")), _int(r.get("floor_price"))
        prep, cap = _int(r.get("prep_minutes")), _int(r.get("daily_capacity"))
        if price is None or price <= 0:
            errs.append(f"{label}: price must be a positive number")
        if floor is None or floor <= 0:
            errs.append(f"{label}: floor price must be a positive number")
        elif price is not None and floor > price:
            errs.append(f"{label}: floor Rs {floor} is above price Rs {price}")
        if prep is None or prep <= 0:
            errs.append(f"{label}: prep minutes must be above 0")
        if cap is None or cap < 0:
            errs.append(f"{label}: daily capacity cannot be negative")
    return errs


def validate_hours(hours: str) -> str | None:
    m = HOURS_RE.fullmatch((hours or "").strip())
    if not m or not (0 <= int(m.group(1)) < 24 and 0 <= int(m.group(3)) <= 24) or int(m.group(1)) >= int(m.group(3)):
        return "kitchen hours must look like 11:00-22:00 with opening before closing"
    return None


def validate_delivery(areas: dict, hours: str) -> list[str]:
    errs: list[str] = []
    for k, v in areas.items():
        if not str(k).strip():
            errs.append("every delivery area needs a name")
        if _int(v) is None or _int(v) < 0:
            errs.append(f"{k}: fee must be 0 or more")
    h = validate_hours(hours)
    if h:
        errs.append(h)
    return errs


def validate_rules(form: dict) -> list[str]:
    errs: list[str] = []
    if form.get("negotiation.style") not in STYLES:
        errs.append("negotiation style must be bundle_first, flexible or firm")
    pct = _int(form.get("negotiation.max_discount_pct"))
    if pct is None or not 0 <= pct <= 50:
        errs.append("max discount must be between 0 and 50 percent")
    rounds = _int(form.get("negotiation.max_rounds"))
    if rounds is None or not 1 <= rounds <= 10:
        errs.append("max rounds must be between 1 and 10")
    if "kitchen.buffer_minutes" in form:
        buf = _int(form.get("kitchen.buffer_minutes"))
        if buf is None or not 0 <= buf <= 180:
            errs.append("buffer minutes must be between 0 and 180")
    if "kitchen.max_parallel_orders" in form:
        par = _int(form.get("kitchen.max_parallel_orders"))
        if par is None or par < 1:
            errs.append("max parallel orders must be at least 1")
    if "kitchen.hours" in form:
        h = validate_hours(str(form.get("kitchen.hours") or ""))
        if h:
            errs.append(h)
    if form.get("chat.tone") not in (None, "", *TONES):
        errs.append("tone must be warm, short or formal")
    if form.get("chat.language") not in (None, "", *LANGS):
        errs.append("language must be roman_urdu, english or mixed")
    if "chat.signature" in form and not str(form.get("chat.signature") or "").strip():
        errs.append("signature cannot be empty")
    return errs


# ---------- form parsing ----------
def _lists(form, *names: str) -> list[list[str]]:
    return [list(form.getlist(n)) for n in names]


def items_from_form(form) -> list[dict]:
    names, prices, floors, preps, caps, descs = _lists(form, "name[]", "price[]", "floor[]", "prep[]", "cap[]", "desc[]")
    rows = []
    for i, name in enumerate(names):
        def at(lst: list[str], default: str = "") -> str:
            return lst[i] if i < len(lst) else default
        if not name.strip() and not at(prices).strip():
            continue  # an empty spare row
        rows.append({"name": name.strip(), "price": at(prices), "floor_price": at(floors) or at(prices),
                     "prep_minutes": at(preps, "30") or "30", "daily_capacity": at(caps, "20") or "20",
                     "description": at(descs).strip()})
    return rows


def areas_from_form(form) -> dict:
    names, fees = _lists(form, "area[]", "fee[]")
    areas: dict[str, Any] = {}
    for i, name in enumerate(names):
        name = name.strip()
        if not name:
            continue
        areas[name] = fees[i].strip() if i < len(fees) else "0"
    return areas


def clean_areas(areas: dict) -> dict:
    return {k: int(v) for k, v in areas.items()}
