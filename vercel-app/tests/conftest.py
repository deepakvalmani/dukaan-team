import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

import mongomock  # noqa: E402
import pytest  # noqa: E402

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
