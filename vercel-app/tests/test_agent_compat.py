"""Re-runs the root guard and flow tests against ShopStore (MongoStore on mongomock).

The root fixtures (frozen_now, no_llm) are redefined here instead of importing the root
conftest: pytest already registers vercel-app/tests/conftest.py under the name `conftest`.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import mongomock
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import customer_agent  # noqa: E402
from mongo_store import MongoStore  # noqa: E402

NOW = datetime(2026, 12, 5, 17, 30)


@pytest.fixture
def store():
    s = MongoStore(mongomock.MongoClient(), "compat")
    s.ensure_indexes()
    rules = json.loads((ROOT / "demo" / "menu.json").read_text(encoding="utf-8"))["rules"]
    sid = str(s.db.shops.insert_one({"name": "T", "slug": "t", "rules": rules}).inserted_id)
    st = s.for_shop(sid)
    st.load_menu(ROOT / "tests" / "fixtures" / "menu_small.json")
    return st


@pytest.fixture
def frozen_now(monkeypatch):
    monkeypatch.setattr(customer_agent, "now_fn", lambda: NOW)
    return NOW


@pytest.fixture
def no_llm(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("LLM failed after 3 attempts: RESOURCE_EXHAUSTED")
    monkeypatch.setattr(customer_agent.agents, "llm_json", boom)


from test_guards import *  # noqa: E402,F401,F403
from test_flow import *  # noqa: E402,F401,F403
