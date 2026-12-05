"""Tests for the Twilio WhatsApp webhook (webhook.py) and outbound.py.

customer_agent.handle_inbound is monkeypatched to a canned dict so these
tests never call the model. If customer_agent.py is absent on this branch a
fake module is injected into sys.modules before webhook is imported.
"""
from __future__ import annotations

import importlib
import sys
import types

import pytest
from fastapi.testclient import TestClient


def _canned(reply: str, **extra) -> dict:
    base = {"reply": reply, "state": "negotiating", "conversation_id": 1,
            "reason": "test", "order_id": None, "guards": [], "source": "fallback (test)"}
    base.update(extra)
    return base


@pytest.fixture()
def webhook_mod(monkeypatch, tmp_path):
    """Import webhook with a throwaway SQLite file and a fake customer_agent."""
    if "customer_agent" not in sys.modules:
        try:
            importlib.import_module("customer_agent")
        except ImportError:
            fake = types.ModuleType("customer_agent")
            fake.handle_inbound = lambda *a, **k: _canned("placeholder")
            monkeypatch.setitem(sys.modules, "customer_agent", fake)
    monkeypatch.setenv("DUKAAN_DB", str(tmp_path / "test.sqlite"))
    monkeypatch.delenv("TWILIO_AUTH_TOKEN", raising=False)
    sys.modules.pop("webhook", None)
    mod = importlib.import_module("webhook")
    yield mod
    sys.modules.pop("webhook", None)


@pytest.fixture()
def client(webhook_mod):
    return TestClient(webhook_mod.app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert set(body) == {"ok", "llm", "twilio"}
    assert isinstance(body["twilio"], bool)


def test_twilio_inbound_returns_twiml(client, webhook_mod, monkeypatch):
    seen = {}

    def fake_handle(store, phone, name, text, channel="sim"):
        seen.update(phone=phone, name=name, text=text, channel=channel)
        return _canned("Biryani 550 ki plate hai & raita free")

    monkeypatch.setattr(webhook_mod.customer_agent, "handle_inbound", fake_handle)
    r = client.post("/twilio", data={"From": "whatsapp:+923001234567", "Body": "biryani kitne ki?",
                                     "ProfileName": "Judge"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<Response><Message>" in r.text
    assert "Biryani 550 ki plate hai &amp; raita free" in r.text
    assert seen == {"phone": "+923001234567", "name": "Judge", "text": "biryani kitne ki?",
                    "channel": "whatsapp"}


def test_twilio_inbound_agent_error_gives_friendly_reply(client, webhook_mod, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")

    monkeypatch.setattr(webhook_mod.customer_agent, "handle_inbound", boom)
    r = client.post("/twilio", data={"From": "whatsapp:+923001234567", "Body": "hi"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "Thora issue aa gaya" in r.text


def test_twilio_signature_rejected_when_invalid(client, webhook_mod, monkeypatch):
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "secret")
    r = client.post("/twilio", data={"From": "whatsapp:+923001234567", "Body": "hi"},
                    headers={"X-Twilio-Signature": "bad"})
    assert r.status_code == 403


def test_outbound_not_configured(monkeypatch):
    for k in ("TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM"):
        monkeypatch.delenv(k, raising=False)
    import outbound
    assert outbound.configured() is False
    assert outbound.send("+923001234567", "hello") == {"sent": False, "reason": "twilio not configured"}


def test_outbound_never_raises(monkeypatch):
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "tok")
    monkeypatch.setenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")
    import outbound

    class Boom:
        def __init__(self, *a, **k):
            raise ValueError("bad creds")

    monkeypatch.setattr(outbound, "Client", Boom)
    assert outbound.configured() is True
    res = outbound.send("923001234567", "hello")
    assert res["sent"] is False and "bad creds" in res["reason"]
