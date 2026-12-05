import html

from conftest import login_as


def test_landing_and_login_render(client):
    assert "Sign in with Google" in client.get("/").text and client.get("/login").status_code == 200


def test_app_requires_session(client):
    r = client.get("/app", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_app_without_shop_goes_to_setup(client, mstore):
    login_as(client, mstore, with_shop=False)
    r = client.get("/app", follow_redirects=False)
    assert r.headers["location"] == "/setup"


def test_demo_login_creates_throwaway_shop(client, mstore):
    r = client.post("/auth/demo", follow_redirects=False)
    assert r.headers["location"] == "/app" and "kc_session" in r.cookies
    assert mstore.db.shops.count_documents({"demo": True}) == 1
    assert "Amna's Kitchen" in html.unescape(client.get("/app").text)


def test_logout_clears_session(client, mstore):
    login_as(client, mstore)
    client.post("/logout", follow_redirects=False)
    assert client.get("/app", follow_redirects=False).status_code == 303
