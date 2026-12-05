"""Shops: neutral per-shop defaults, slugs, creation, and throwaway demo shops from a snapshot."""
from __future__ import annotations

import json
import re
import secrets
import unicodedata
from datetime import datetime, timedelta
from datetime import timezone as _utc_tz
from pathlib import Path
from typing import Any

from bson import ObjectId

from mongo_store import MongoStore

APP = Path(__file__).resolve().parent
SNAPSHOT = APP / "demo" / "snapshot.json"
DEMO_TTL_HOURS = 24

BLOCK_PATTERNS = ["otp", "account block", "verify", "click", "link", "advance payment", "pin"]


def default_rules(shop_name: str, language: str = "roman_urdu") -> dict:
    english = language == "english"
    greeting = (f"Welcome to {shop_name}! What would you like to order today?" if english
                else f"Assalam o alaikum! {shop_name} mein khush aamdeed. Aaj kya khana pasand karenge?")
    outside = ("The kitchen opens at 11, I will note your order for then." if english
               else "Kitchen 11 baje khulti hai, order note kar leti hoon.")
    templates = ([f"Today's special at {shop_name} is ready to order 🍛",
                  f"{shop_name} is closed today, see you tomorrow! 🙏",
                  "Your order is ready, with you in 10 minutes 🛵"] if english else
                 [f"Aaj ka special {shop_name} par tayyar hai 🍛",
                  f"Aaj {shop_name} band hai, kal zaroor! 🙏",
                  "Order ready hai, 10 min mein pohanch jayega 🛵"])
    return {
        "shop.name": shop_name,
        "chat.signature": f"- {shop_name}",
        "chat.greeting": greeting,
        "chat.language": language,
        "chat.tone": "warm",
        "chat.templates": templates,
        "chat.outside_hours_message": outside,
        "delivery.areas": {},
        "delivery.pickup_allowed": True,
        "kitchen.hours": "11:00-22:00",
        "kitchen.buffer_minutes": 15,
        "kitchen.max_parallel_orders": 4,
        "negotiation.style": "bundle_first",
        "negotiation.max_discount_pct": 10,
        "negotiation.max_rounds": 3,
        "negotiation.allow_free_addon_as_sweetener": True,
        "safety.block_patterns": list(BLOCK_PATTERNS),
    }


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii").lower()
    s = s.replace("'", "")  # Amna's -> amnas, not amna-s
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40].strip("-")
    return s or "shop"


def unique_slug(mstore: MongoStore, base: str) -> str:
    slug, n = base, 1
    while mstore.db.shops.find_one({"slug": slug}, {"_id": 1}):
        n += 1
        slug = f"{base}-{n}"
    return slug


def _shop_out(doc: dict) -> dict:
    doc = dict(doc)
    doc["_id"] = str(doc["_id"])
    return doc


def new_webhook_secret() -> str:
    return secrets.token_urlsafe(24)


def create_shop(mstore: MongoStore, owner_user_id: str, name: str, city: str = "", whatsapp_number: str = "",
                timezone: str = "Asia/Karachi", language: str = "roman_urdu") -> dict:
    name = (name or "").strip() or "My Kitchen"
    doc = {
        "name": name, "slug": unique_slug(mstore, slugify(name)), "city": city, "whatsapp_number": whatsapp_number,
        "timezone": timezone or "Asia/Karachi", "owner_user_id": str(owner_user_id),
        "rules": default_rules(name, language), "setup_done": False, "setup_step": "menu",
        "webhook_secret": new_webhook_secret(), "demo": False, "created_at": datetime.now(_utc_tz.utc).replace(tzinfo=None, microsecond=0),
    }
    res = mstore.db.shops.insert_one(doc)
    doc["_id"] = res.inserted_id
    mstore.db.users.update_one({"_id": ObjectId(str(owner_user_id))}, {"$set": {"shop_id": str(res.inserted_id)}})
    return _shop_out(doc)


def regenerate_webhook_secret(mstore: MongoStore, shop_id: str) -> str:
    secret = new_webhook_secret()
    mstore.db.shops.update_one({"_id": ObjectId(str(shop_id))}, {"$set": {"webhook_secret": secret}})
    return secret


def create_demo_shop(mstore: MongoStore, now: datetime, local_now: datetime | None = None) -> tuple[dict, dict]:
    """A throwaway copy of Amna's Kitchen with live-looking chats; expires 24h after `now` (UTC).

    Chat and order timestamps are written in `local_now` (the shop's Karachi clock) like every other
    timestamp the app stores."""
    local_now = local_now or now
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    rules: dict[str, Any] = dict(snap["shop"])
    name = rules.get("shop.name") or "Amna's Kitchen"
    slug = unique_slug(mstore, f"{slugify(name)}-{secrets.token_hex(2)}")

    user_doc = {"google_sub": f"demo:{slug}", "name": "Demo chef", "email": "", "picture": None,
                "created_at": now, "last_login_at": now, "demo": True}
    uid = mstore.db.users.insert_one(user_doc).inserted_id
    shop_doc = {
        "name": name, "slug": slug, "city": "Karachi", "whatsapp_number": "", "timezone": "Asia/Karachi",
        "owner_user_id": str(uid), "rules": rules, "setup_done": True, "webhook_secret": new_webhook_secret(),
        "demo": True, "expires_at": now + timedelta(hours=DEMO_TTL_HOURS), "created_at": now,
    }
    sid = mstore.db.shops.insert_one(shop_doc).inserted_id
    mstore.db.users.update_one({"_id": uid}, {"$set": {"shop_id": str(sid)}})
    shop_id = str(sid)
    st = mstore.for_shop(shop_id)

    def at(offset_min: Any) -> str:
        return (local_now - timedelta(minutes=int(offset_min or 0))).replace(microsecond=0).isoformat()

    # Everything below is bulk: ids are minted locally, counters reserved in one call per sequence,
    # one insert_many per collection. The deployed function sits far from the cluster, so round trips rule.
    st.insert_menu(snap["menu"])

    cust_ids = {c["key"]: ObjectId() for c in snap["customers"]}
    mstore.db.customers.insert_many([{
        "_id": cust_ids[c["key"]], "shop_id": shop_id, "phone": c["phone"], "name": c.get("name") or c["phone"],
        "orders_count": int(c.get("orders_count") or 0), "notes": "",
        "first_seen_at": at(60 * 24), "last_seen_at": at(5)} for c in snap["customers"]])

    conv_ids = {c["key"]: ObjectId() for c in snap["conversations"]}
    seq0 = mstore.reserve_seq(shop_id, "conv_seq", len(snap["conversations"]))
    mstore.db.conversations.insert_many([{
        "_id": conv_ids[c["key"]], "shop_id": shop_id, "seq": seq0 + i, "customer_id": str(cust_ids[c["customer"]]),
        "channel": c.get("channel") or "sim", "state": c["state"], "cart": c.get("cart") or [],
        "agreed_total": c.get("agreed_total") or 0, "floor_total": c.get("floor_total") or 0,
        "delivery": c.get("delivery") or {}, "requested_time": c.get("requested_time"),
        "rounds": c.get("rounds") or 0, "last_offer": c.get("last_offer"),
        "agent_paused": c.get("agent_paused") or 0, "chef_note": c.get("chef_note") or "",
        "created_at": at(c.get("ts_offset_min")), "updated_at": at(max(0, int(c.get("ts_offset_min") or 0) - 20))}
        for i, c in enumerate(snap["conversations"])])

    seq0 = mstore.reserve_seq(shop_id, "msg_seq", len(snap["messages"]))
    if snap["messages"]:
        mstore.db.messages.insert_many([{
            "shop_id": shop_id, "conversation_id": str(conv_ids[m["conv"]]), "seq": seq0 + i,
            "ts": at(m.get("ts_offset_min")), "direction": m["direction"], "text": m["text"],
            "state_after": m.get("state_after"), "reason": m.get("reason"), "source": m.get("source")}
            for i, m in enumerate(snap["messages"])])

    seq0 = mstore.reserve_seq(shop_id, "order_seq", len(snap["orders"]))
    if snap["orders"]:
        mstore.db.chef_orders.insert_many([{
            "shop_id": shop_id, "seq": seq0 + i, "conversation_id": str(conv_ids[o["conv"]]),
            "customer_id": str(cust_ids[o["customer"]]), "items": o.get("items") or [], "total": int(o.get("total") or 0),
            "floor_total": int(o.get("floor_total") or 0), "status": o["status"], "eta_minutes": o.get("eta_minutes"),
            "ready_at": o.get("ready_at"), "created_at": at(o.get("ts_offset_min")),
            "decided_at": at(o["decided_offset_min"]) if o.get("decided_offset_min") is not None else None,
            "decision_note": o.get("decision_note") or ""} for i, o in enumerate(snap["orders"])])

    seq0 = mstore.reserve_seq(shop_id, "audit_seq", len(snap["audit"]))
    if snap["audit"]:
        mstore.db.audit.insert_many([{
            "shop_id": shop_id, "seq": seq0 + i, "ts": at(a.get("ts_offset_min")),
            "agent": a["agent"], "action": a["action"], "target_type": a.get("target_type"),
            "target_id": a.get("target_id"), "reason": a.get("reason")} for i, a in enumerate(snap["audit"])])

    user_doc["_id"] = uid
    shop_doc["_id"] = sid
    return _shop_out(user_doc), _shop_out(shop_doc)


def delete_shop(mstore: MongoStore, shop_id: str, delete_owner: bool = False) -> None:
    """Remove a shop and every document it owns; the owner keeps their account unless delete_owner."""
    sid = str(shop_id)
    shop = mstore.db.shops.find_one({"_id": ObjectId(sid)})
    if not shop:
        return
    mstore.for_shop(sid).clear_chats()
    mstore.db.menu_items.delete_many({"shop_id": sid})
    mstore.db.rate_limits.delete_many({"key": {"$regex": f"^{sid}:"}})
    owner = shop.get("owner_user_id")
    if owner:
        if delete_owner:
            mstore.db.sessions.delete_many({"user_id": owner})
            mstore.db.users.delete_one({"_id": ObjectId(owner)})
        else:
            mstore.db.users.update_one({"_id": ObjectId(owner)}, {"$unset": {"shop_id": ""}})
    mstore.db.users.update_many({"shop_id": sid}, {"$unset": {"shop_id": ""}})
    mstore.db.shops.delete_one({"_id": shop["_id"]})


def purge_expired_demos(mstore: MongoStore, now: datetime) -> int:
    """Delete demo shops past expires_at with everything they own. Returns the number removed."""
    n = 0
    for shop in list(mstore.db.shops.find({"demo": True, "expires_at": {"$lte": now}})):
        delete_shop(mstore, str(shop["_id"]), delete_owner=True)
        n += 1
    return n
