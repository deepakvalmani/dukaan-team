"""Round trips to Mongo are what make the deployed app slow (function and cluster are far apart),
so the hot paths must issue a bounded number of queries, not one per row."""
from collections import Counter
from datetime import datetime

import mongomock.collection as mc
import pytest

import shops
from conftest import login_as

METHODS = ["find", "find_one", "insert_one", "insert_many", "find_one_and_update", "replace_one",
           "update_one", "update_many", "count_documents", "aggregate", "delete_many", "delete_one"]


@pytest.fixture
def qcount(monkeypatch):
    counts: Counter = Counter()
    depth = {"n": 0}  # mongomock's find_one calls find internally; count only the outermost call

    def wrap(name):
        real = getattr(mc.Collection, name)

        def inner(self, *a, **k):
            if depth["n"] == 0:
                counts[(self.name, name)] += 1
            depth["n"] += 1
            try:
                return real(self, *a, **k)
            finally:
                depth["n"] -= 1
        return inner

    for m in METHODS:
        monkeypatch.setattr(mc.Collection, m, wrap(m))
    return counts


def _seed(client, mstore, n_orders=6):
    login_as(client, mstore)
    sid = str(mstore.db.shops.find_one({})["_id"])
    st = mstore.for_shop(sid)
    for i in range(n_orders):
        conv = st.get_or_create_conversation(f"0300-{i % 3}", f"C{i % 3}")
        oid = st.create_order(conv["id"], conv["customer_id"], [{"item_id": "x", "name": "x", "qty": 1, "price": 100}], 100)
        st.update_order(oid, status="confirmed")
    return st


def test_orders_and_conversations_do_not_look_up_customers_per_row(client, mstore, qcount):
    st = _seed(client, mstore)
    qcount.clear()
    rows = st.orders()
    assert len(rows) == 6 and all(r["phone"] for r in rows)
    assert qcount[("customers", "find_one")] == 0 and sum(qcount.values()) <= 2
    qcount.clear()
    convs = st.conversations()
    assert len(convs) == 3 and all(c["name"] for c in convs)
    assert qcount[("customers", "find_one")] == 0 and sum(qcount.values()) <= 2


def test_customers_list_is_two_queries(client, mstore, qcount):
    st = _seed(client, mstore)
    qcount.clear()
    rows = st.customers()
    assert len(rows) == 3 and rows[0]["total_spent"] == 200
    assert sum(qcount.values()) <= 2


def test_state_endpoint_is_bounded(client, mstore, qcount):
    _seed(client, mstore)
    qcount.clear()
    r = client.get("/api/state", headers={"Accept": "application/json"})
    assert r.status_code == 200 and len(r.json()["orders"]) == 6
    assert sum(qcount.values()) <= 25, dict(qcount)


def test_demo_shop_creation_is_batched(mstore, qcount):
    qcount.clear()
    shops.create_demo_shop(mstore, datetime(2026, 12, 5, 12))
    assert qcount[("shops", "find_one_and_update")] <= 6  # one counter reservation per sequence, not per row
    assert sum(qcount.values()) <= 30, dict(qcount)
    assert mstore.db.messages.count_documents({}) > 10
