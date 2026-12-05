"""Twilio WhatsApp sandbox webhook (FastAPI).

Run:  uvicorn webhook:app --port 8000 --reload
Then expose with ngrok and paste https://<ngrok>/twilio into the sandbox's
"When a message comes in" (POST). The Store is the same dukaan.sqlite the
Streamlit app uses, so inbound chats show up on the chef's board.
"""
from __future__ import annotations

import logging
import os
from xml.sax.saxutils import escape

from fastapi import FastAPI, Form, Request, Response

import agents
import customer_agent
import outbound
from store import Store

log = logging.getLogger("dukaan.webhook")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")

app = FastAPI(title="Dukaan Team WhatsApp webhook")
store = Store(os.environ.get("DUKAAN_DB", "dukaan.sqlite"))

FALLBACK_REPLY = "Thora issue aa gaya, 1 min mein reply karti hoon"


def _twiml(text: str, status_code: int = 200) -> Response:
    return Response(content=f"<Response><Message>{escape(text)}</Message></Response>",
                    media_type="application/xml", status_code=status_code)


def _signature_ok(request: Request, form: dict) -> bool:
    """Validate X-Twilio-Signature when an auth token and the header are present."""
    token = os.environ.get("TWILIO_AUTH_TOKEN")
    sig = request.headers.get("X-Twilio-Signature")
    if not token or not sig:
        return True
    from twilio.request_validator import RequestValidator

    url = str(request.url)
    proto = request.headers.get("x-forwarded-proto")
    if proto and url.startswith("http://") and proto == "https":
        url = "https://" + url[len("http://"):]
    return RequestValidator(token).validate(url, form, sig)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "llm": agents.llm_available(), "twilio": outbound.configured()}


@app.post("/twilio")
async def twilio_inbound(request: Request,
                         From: str = Form(""),
                         Body: str = Form(""),
                         ProfileName: str | None = Form(None)) -> Response:
    form = {k: v for k, v in (await request.form()).items()}
    if not _signature_ok(request, form):
        log.warning("rejected inbound with bad Twilio signature")
        return Response(content="invalid signature", status_code=403)
    phone = From.removeprefix("whatsapp:")
    try:
        result = customer_agent.handle_inbound(store, phone, ProfileName, Body, channel="whatsapp")
        log.info("inbound ...%s state=%s source=%s", phone[-4:], result.get("state"), result.get("source"))
        return _twiml(result["reply"])
    except Exception as exc:  # noqa: BLE001 - the customer must never see an error
        log.exception("inbound ...%s failed: %s", phone[-4:], exc)
        return _twiml(FALLBACK_REPLY)
