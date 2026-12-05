from datetime import datetime, timedelta

import pytest
from bson import ObjectId

import auth


def test_session_roundtrip_and_expiry(mstore):
    uid = str(mstore.db.users.insert_one({"google_sub": "x", "email": "a@b.c"}).inserted_id)
    now = datetime(2026, 12, 5, 12, 0)
    tok = auth.create_session(mstore, uid, now)
    assert auth.resolve_session(mstore, tok, now)["_id"] == uid
    assert auth.resolve_session(mstore, tok, now + timedelta(days=31)) is None
    assert auth.resolve_session(mstore, "nope", now) is None
    auth.delete_session(mstore, tok)
    assert auth.resolve_session(mstore, tok, now) is None


def test_google_login_updates_profile_keeps_shop(mstore):
    u = auth.upsert_google_user(mstore, {"sub": "g1", "email": "c@d.e", "name": "Old", "picture": "p1"})
    mstore.db.users.update_one({"_id": ObjectId(u["_id"])}, {"$set": {"shop_id": "shop1"}})
    u2 = auth.upsert_google_user(mstore, {"sub": "g1", "email": "c@d.e", "name": "New", "picture": "p2"})
    assert u2["_id"] == u["_id"] and u2["name"] == "New" and u2["shop_id"] == "shop1"


def test_csrf(monkeypatch):
    monkeypatch.setattr(auth, "SESSION_SECRET", "s")
    t = auth.csrf_token("sess")
    assert auth.check_csrf("sess", t) and not auth.check_csrf("other", t)


@pytest.mark.skip(reason="client fixture arrives in Task 7")
def test_expired_session_redirects(client_no_shop):
    r = client_no_shop.get("/app", cookies={"kc_session": "stale"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
