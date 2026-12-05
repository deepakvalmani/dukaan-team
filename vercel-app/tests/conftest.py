import sys
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

import mongomock  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import auth  # noqa: E402
import customer_agent  # noqa: E402
import shops  # noqa: E402
from mongo_store import MongoStore  # noqa: E402


@pytest.fixture
def mstore():
    s = MongoStore(mongomock.MongoClient(), "kaamcrew_test")
    s.ensure_indexes()
    return s


@pytest.fixture
def shop(mstore):
    sid = str(mstore.db.shops.insert_one({
        "name": "Test Kitchen", "slug": "test-kitchen",
        "rules": {"chat.language": "roman_urdu", "delivery.areas": {"Gulshan": 150},
                  "negotiation.style": "bundle_first",
                  "negotiation.allow_free_addon_as_sweetener": True, "chat.signature": "- Test"},
    }).inserted_id)
    st = mstore.for_shop(sid)
    st.load_menu(APP / "demo" / "menu.json")
    return st


NOW = datetime(2026, 12, 5, 17, 30)


@pytest.fixture
def frozen_now(monkeypatch):
    monkeypatch.setattr(customer_agent, "now_fn", lambda: NOW)
    monkeypatch.setattr(auth, "FROZEN_NOW", NOW)
    return NOW


@pytest.fixture
def no_llm(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("LLM failed after 3 attempts: RESOURCE_EXHAUSTED")
    monkeypatch.setattr(customer_agent.agents, "llm_json", boom)


@pytest.fixture
def client(mstore):
    from index import create_app
    return TestClient(create_app(mstore))


@pytest.fixture
def client_no_shop(client):
    return client


def login_as(client: TestClient, mstore: MongoStore, with_shop: bool = True, name: str = "Test Chef") -> str:
    """Create a user (and a finished shop), open a session, set the cookie; returns the session token."""
    n = mstore.db.users.count_documents({}) + 1
    uid = str(mstore.db.users.insert_one({"google_sub": f"test-{n}", "email": f"chef{n}@example.com",
                                          "name": name, "picture": None}).inserted_id)
    if with_shop:
        shop = shops.create_shop(mstore, uid, "Test Kitchen", city="Karachi")
        mstore.db.shops.update_one({"slug": shop["slug"]}, {"$set": {"setup_done": True}})
        mstore.for_shop(shop["_id"]).load_menu(APP / "tests" / "fixtures" / "menu_small.json")
    token = auth.create_session(mstore, uid, datetime.utcnow())
    client.cookies.set("kc_session", token)
    return token


def csrf_for(client: TestClient) -> str:
    return auth.csrf_token(client.cookies.get("kc_session"))


def current_shop_store(client: TestClient, mstore: MongoStore):
    """ShopStore of the shop the client's session belongs to."""
    user = auth.resolve_session(mstore, client.cookies.get("kc_session"), datetime.utcnow())
    return mstore.for_shop(user["shop_id"])
