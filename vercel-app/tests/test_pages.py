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


def test_customers_page_lists_spend(client, mstore):
    from conftest import current_shop_store
    login_as(client, mstore)
    st = current_shop_store(client, mstore)
    c = st.get_or_create_conversation("0300-7", "Hira")
    oid = st.create_order(c["id"], c["customer_id"], [], 700)
    st.update_order(oid, status="confirmed")
    body = client.get("/app/customers").text
    assert "Hira" in body and "700" in body
    assert client.get("/api/customers").json()[0]["total_spent"] == 700


def test_activity_page_humanises_log(client, mstore):
    from conftest import current_shop_store
    login_as(client, mstore)
    st = current_shop_store(client, mstore)
    st.audit("customer_agent", "handoff", "order", "1", "total 1150 (floor 1150); hand off to chef")
    body = client.get("/app/activity").text
    assert "sent order to you" in body and "hand off to chef" not in body
