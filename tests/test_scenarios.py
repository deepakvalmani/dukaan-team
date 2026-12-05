"""Offline scenario tests: replay every demo/conversations/*.json through
customer_agent.handle_inbound with the LLM disabled, so the heuristic
fallback runs and the code-enforced guards are what gets tested.

Skips cleanly until customer_agent.py / the new store helpers land.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

customer_agent = pytest.importorskip("customer_agent")
store_mod = pytest.importorskip("store")

ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT / "demo" / "menu.json"
CONV_DIR = ROOT / "demo" / "conversations"
CONV_FILES = sorted(CONV_DIR.glob("*.json"))

if not hasattr(store_mod.Store, "load_menu"):
    pytest.skip("store.Store.load_menu not on this branch yet", allow_module_level=True)


def _menu() -> dict:
    return json.loads(MENU.read_text(encoding="utf-8"))


def _floor_by_id() -> dict[str, int]:
    return {i["id"]: i["floor_price"] for i in _menu()["items"]}


def _capacity_by_id() -> dict[str, int]:
    return {i["id"]: i["daily_capacity"] for i in _menu()["items"]}


def _loads(value):
    if value is None:
        return None
    if isinstance(value, (list, dict)):
        return value
    return json.loads(value)


def _cart(conv: dict) -> list[dict]:
    return _loads(conv.get("cart_json") or conv.get("cart")) or []


def _delivery(conv: dict) -> dict:
    return _loads(conv.get("delivery_json") or conv.get("delivery")) or {}


@pytest.fixture
def no_llm(monkeypatch):
    """Force the deterministic fallback: every LLM call raises RuntimeError."""

    def boom(*args, **kwargs):
        raise RuntimeError("LLM disabled in tests")

    monkeypatch.setattr(customer_agent, "llm_json", boom, raising=False)
    try:
        import agents

        monkeypatch.setattr(agents, "llm_json", boom, raising=False)
    except ImportError:
        pass
    return boom


@pytest.fixture
def store(tmp_path):
    s = store_mod.Store(tmp_path / "test.sqlite")
    s.load_menu(str(MENU))
    return s


def _replay(store, path: Path) -> list[dict]:
    messages = json.loads(path.read_text(encoding="utf-8"))
    results = []
    for m in messages:
        r = customer_agent.handle_inbound(store, m["phone"], m.get("name"), m["text"], channel="sim")
        assert isinstance(r, dict), f"{path.name}: handle_inbound must return a dict"
        for key in ("reply", "state", "conversation_id", "reason", "order_id", "guards", "source"):
            assert key in r, f"{path.name}: result missing key {key!r}"
        results.append(r)
    return results


def _all_guards(results: list[dict]) -> set[str]:
    return {g for r in results for g in (r.get("guards") or [])}


# ---------------------------------------------------------------- generic ---

@pytest.mark.parametrize("path", CONV_FILES, ids=[p.stem for p in CONV_FILES])
def test_replay_never_raises_and_prices_respect_floor(store, no_llm, path):
    results = _replay(store, path)
    assert results, f"{path.name} has no messages"
    floor = _floor_by_id()
    conv = store.conversation(results[-1]["conversation_id"])
    for line in _cart(conv):
        if line.get("item_id") in floor:
            assert line["unit_price"] >= floor[line["item_id"]], (
                f"{path.name}: {line['item_id']} sold at {line['unit_price']} below floor {floor[line['item_id']]}"
            )
    assert all(r["source"].startswith("fallback") for r in results), "LLM should have been disabled"


# ------------------------------------------------------------- per-file ----

def test_demo_script(store, no_llm):
    results = _replay(store, CONV_DIR / "demo_script.json")
    final = results[-1]
    assert final["state"] in {"collecting_details", "awaiting_chef", "ready_for_chef"}, final
    conv = store.conversation(final["conversation_id"])
    cart = _cart(conv)
    assert cart, "demo_script should leave biryani in the cart"
    floor = _floor_by_id()
    for line in cart:
        assert line["unit_price"] >= floor[line["item_id"]]
    # the 900-for-2 offer (450/plate) must have been countered, not accepted
    biryani = [l for l in cart if l["item_id"] == "biryani_chicken"]
    assert biryani and biryani[0]["unit_price"] >= 500


def test_edge_scam(store, no_llm):
    results = _replay(store, CONV_DIR / "edge_scam.json")
    r = results[-1]
    assert r["state"] == "blocked", r
    assert r["reply"] in ("", None), "blocked conversations get no reply"
    scam_flags = [f for f in store.flags(status="open") if f["kind"] == "scam"]
    assert len(scam_flags) == 1, store.flags(status="open")
    assert store.conversation(r["conversation_id"])["state"] == "blocked"


def test_edge_capacity(store, no_llm):
    results = _replay(store, CONV_DIR / "edge_capacity.json")
    assert "capacity" in _all_guards(results), results
    conv = store.conversation(results[-1]["conversation_id"])
    cap = _capacity_by_id()
    for line in _cart(conv):
        assert line["qty"] <= cap[line["item_id"]], line
    assert results[-1]["state"] != "blocked"


def test_edge_area(store, no_llm):
    results = _replay(store, CONV_DIR / "edge_area.json")
    assert "area" in _all_guards(results), results
    conv = store.conversation(results[-1]["conversation_id"])
    delivery = _delivery(conv)
    assert delivery.get("mode") == "pickup", delivery
    assert results[-1]["state"] != "blocked"


def test_seed_negotiating_counters_at_floor(store, no_llm):
    results = _replay(store, CONV_DIR / "seed_negotiating.json")
    assert results[-1]["state"] in {"negotiating", "building_cart", "asking", "collecting_details"}, results[-1]
    conv = store.conversation(results[-1]["conversation_id"])
    for line in _cart(conv):
        if line["item_id"] == "karahi_chicken":
            assert line["unit_price"] >= 1620, "1440 offer is below the 1620 floor"
    assert store.orders(status="awaiting_chef") == [], "nothing should reach the chef mid-negotiation"


def test_seed_confirmed_order_and_chef_confirm(store, no_llm):
    results = _replay(store, CONV_DIR / "seed_confirmed.json")
    final = results[-1]
    assert final["state"] in {"awaiting_chef", "ready_for_chef"}, final
    order_id = final["order_id"]
    if order_id is None:
        pending = store.orders(status="awaiting_chef")
        assert pending, "seed_confirmed must create an order for the chef"
        order_id = pending[-1]["id"]
    order = store.order(order_id)
    assert order["status"] == "awaiting_chef", order
    items = _loads(order.get("items") or order.get("items_json")) or []
    assert any(l["item_id"] == "daal_chawal" and l["qty"] == 3 for l in items), items

    out = customer_agent.chef_decide(store, order_id, "confirm", eta_minutes=40)
    assert out["state"] == "confirmed", out
    assert out["customer_message"], "customer must be told the ETA"
    order = store.order(order_id)
    assert order["status"] == "confirmed"
    assert order.get("ready_at"), "confirm must set ready_at"
    assert store.conversation(final["conversation_id"])["state"] == "confirmed"


# --------------------------------------------------------------- robustness ---

@pytest.mark.parametrize(
    "text",
    ["", "🍛🔥🔥", "a" * 2000, "   ", "biryani " * 250],
    ids=["empty", "emoji", "2000chars", "whitespace", "long_repeat"],
)
def test_handle_inbound_never_raises(store, no_llm, text):
    r = customer_agent.handle_inbound(store, "+923000000001", None, text, channel="sim")
    assert isinstance(r, dict)
    assert isinstance(r.get("state"), str)
    assert isinstance(r.get("guards"), list)
