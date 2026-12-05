"""Outbound WhatsApp messages through the Twilio REST API.

Never raises into the caller: every failure comes back as
{"sent": False, "reason": "..."}.
"""
from __future__ import annotations

import logging
import os

from twilio.rest import Client

from agents import _load_dotenv

_load_dotenv()

log = logging.getLogger("dukaan.outbound")

_REQUIRED = ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM")


def configured() -> bool:
    """True when all three TWILIO_* env vars are present."""
    return all(os.environ.get(k) for k in _REQUIRED)


def _whatsapp(phone: str) -> str:
    phone = phone.strip()
    if phone.startswith("whatsapp:"):
        return phone
    if not phone.startswith("+"):
        phone = "+" + phone
    return "whatsapp:" + phone


def send(phone: str, text: str) -> dict:
    """Send `text` to `phone` over WhatsApp. Returns {"sent": bool, ...}."""
    if not configured():
        log.info("twilio not configured; outbound to ...%s skipped", phone[-4:])
        return {"sent": False, "reason": "twilio not configured"}
    try:
        client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])
        msg = client.messages.create(from_=os.environ["TWILIO_WHATSAPP_FROM"],
                                     to=_whatsapp(phone), body=text)
        log.info("outbound to ...%s sid=%s", phone[-4:], msg.sid)
        return {"sent": True, "sid": msg.sid, "status": getattr(msg, "status", None)}
    except Exception as exc:  # noqa: BLE001 - the caller must never see an exception
        log.warning("outbound to ...%s failed: %s", phone[-4:], exc)
        return {"sent": False, "reason": str(exc)}
