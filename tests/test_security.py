def test_pages_need_login(client):
    r = client.c.get("/")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.c.post("/api/report/plan/generate").status_code in (400, 401)
    assert client.c.get("/healthz").data == b"ok"


def test_login_wrong_and_right(client):
    assert b"Wrong user name" in client.login(pw="nope").data
    assert client.login().status_code == 302
    assert client.c.get("/").status_code == 200


def test_login_is_throttled(client):
    for _ in range(9):
        client.login(pw="bad")
    assert b"Too many" in client.login(pw="bad").data
    assert client.login().status_code == 200       # even the right password is refused for a while


def test_post_without_csrf_token_is_refused(admin):
    assert admin.c.post("/admin/users/add", data={"user": "zed", "password": "longenough1"}).status_code == 400
    ok = admin.c.post("/admin/users/add", data={"user": "zed", "password": "longenough1", "csrf": admin.csrf()})
    assert ok.status_code == 200


def test_foreign_origin_is_refused(admin):
    r = admin.c.post("/admin/users/add", data={}, headers={"X-CSRF-Token": admin.csrf(), "Origin": "https://evil.example"})
    assert r.status_code == 403


def test_user_role_cannot_admin(app, admin):
    h = {"X-CSRF-Token": admin.csrf()}
    assert app.auth.add_user("ann", "longenough1", "user") is None
    from conftest import Client
    ann = Client(app)
    assert ann.login("ann", "longenough1").status_code == 302
    assert ann.c.get("/admin").status_code == 403
    assert ann.c.get("/").status_code == 200
    assert not hasattr(app.auth, "set_role") and not hasattr(app.auth, "delete_user")


def test_open_redirect_blocked(client):
    t = client.token()
    r = client.c.post("/login?next=//evil.example", data={"user": "boss", "password": "correct-horse", "csrf": t})
    assert r.headers["Location"] == "/"


def _pw_from(html):
    import re
    return re.search(r'id="credpw">([^<]+)<', html.decode()).group(1)


def test_new_user_gets_generated_password_and_must_change_it(app, admin):
    from conftest import Client
    r = admin.c.post("/admin/users/add", data={"user": "ravi@example.com", "csrf": admin.csrf()})
    assert r.status_code == 200
    temp = _pw_from(r.data)
    assert len(temp) == 14 and temp.count("-") == 2
    assert app.auth.load_users()["ravi@example.com"]["role"] == "user"
    assert temp.encode() not in (app.store.DATA_DIR / "users.json").read_bytes()      # only a hash is stored

    ravi = Client(app)
    assert ravi.login("ravi@example.com", temp).status_code == 302
    # until the password is changed, nothing else opens
    assert ravi.c.get("/").headers["Location"].endswith("/account")
    assert ravi.c.get("/report/longtail").headers["Location"].endswith("/account")
    assert ravi.c.get("/api/report/longtail/state").status_code == 403
    t = ravi.csrf()
    bad = ravi.c.post("/account", data={"current": "wrong", "new": "my-own-pass1", "again": "my-own-pass1", "csrf": t})
    assert b"not correct" in bad.data
    same = ravi.c.post("/account", data={"current": temp, "new": temp, "again": temp, "csrf": t})
    assert b"different from the current" in same.data
    ok = ravi.c.post("/account", data={"current": temp, "new": "my-own-pass1", "again": "my-own-pass1", "csrf": t})
    assert ok.status_code == 302 and ok.headers["Location"] == "/"
    assert ravi.c.get("/").status_code == 200
    # the temporary password no longer works; the new one does
    assert Client(app).login("ravi@example.com", temp).status_code == 200
    assert Client(app).login("ravi@example.com", "my-own-pass1").status_code == 302


def test_reset_makes_new_temporary_password(app, admin):
    from conftest import Client
    app.auth.add_user("ann", "longenough1", "user")
    r = admin.c.post("/admin/users/ann/password", data={"csrf": admin.csrf()})
    temp = _pw_from(r.data)
    assert Client(app).login("ann", "longenough1").status_code == 200       # old password is dead
    ann = Client(app)
    assert ann.login("ann", temp).status_code == 302
    assert ann.c.get("/").headers["Location"].endswith("/account")


def test_user_can_change_own_password_any_time(app, admin):
    from conftest import Client
    app.auth.add_user("ann", "longenough1", "user")
    ann = Client(app)
    ann.login("ann", "longenough1")
    assert ann.c.get("/").status_code == 200
    r = ann.c.post("/account", data={"current": "longenough1", "new": "another-pass-2", "again": "another-pass-2", "csrf": ann.csrf()})
    assert b"was changed" in r.data
