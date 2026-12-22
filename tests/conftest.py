import importlib
import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """A fresh app with its own empty data folder (never touches the real data/)."""
    monkeypatch.setenv("LONGTAIL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_USER", "boss")
    monkeypatch.setenv("ADMIN_PASSWORD", "correct-horse")
    for m in [m for m in sys.modules if m == "app" or m.startswith("reports")]:
        del sys.modules[m]
    mod = importlib.import_module("app")
    mod.app.config["TESTING"] = True
    return mod


class Client:
    def __init__(self, app):
        self.c = app.app.test_client()

    def token(self):
        self.c.get("/login")
        with self.c.session_transaction() as s:
            return s["csrf"]

    def login(self, user="boss", pw="correct-horse"):
        t = self.token()
        return self.c.post("/login", data={"user": user, "password": pw, "csrf": t})

    def csrf(self):
        self.c.get("/account")        # a rendered page is what hands out the token
        with self.c.session_transaction() as s:
            return s["csrf"]


@pytest.fixture()
def client(app):
    return Client(app)


@pytest.fixture()
def admin(client):
    client.login()
    return client
