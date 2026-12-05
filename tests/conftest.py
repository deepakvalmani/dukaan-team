import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from store import Store  # noqa: E402
import customer_agent  # noqa: E402

FIXTURE_MENU = ROOT / "tests" / "fixtures" / "menu_small.json"
NOW = datetime(2026, 12, 5, 17, 30)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "t.sqlite")
    s.load_menu(FIXTURE_MENU)
    return s


@pytest.fixture
def frozen_now(monkeypatch):
    monkeypatch.setattr(customer_agent, "now_fn", lambda: NOW)
    return NOW


@pytest.fixture
def no_llm(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("LLM failed after 3 attempts: RESOURCE_EXHAUSTED")
    monkeypatch.setattr(customer_agent.agents, "llm_json", boom)
