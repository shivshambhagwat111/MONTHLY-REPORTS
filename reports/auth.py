"""Users, passwords and the session secret. Stored in DATA_DIR.

Passwords are salted hashes (werkzeug). Two roles:  admin  (also manages users)
and  user  (upload files, download reports).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import threading
import time

from werkzeug.security import check_password_hash, generate_password_hash

from . import store

_lock = threading.Lock()
NAME_RE = re.compile(r"^[A-Za-z0-9._@-]{2,40}$")
MIN_PASSWORD = 8
ROLES = ("admin", "user")
_fails: dict[str, list[float]] = {}     # login throttle, per user name + per address


def load_users() -> dict:
    return store.load_json("users", {})


def _save(users: dict) -> None:
    store.save_json("users", users)


def secret_key() -> str:
    """SECRET_KEY from the environment, else one generated once and kept in the data folder."""
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    p = store.DATA_DIR / "secret.key"
    if not p.exists():
        store.DATA_DIR.mkdir(parents=True, exist_ok=True)
        p.write_text(secrets.token_hex(32))
    return p.read_text().strip()


def check_password_rules(pw: str) -> str | None:
    if len(pw) < MIN_PASSWORD:
        return f"Password must be at least {MIN_PASSWORD} characters."
    return None


def add_user(name: str, password: str, role: str = "user", must_change: bool = False) -> str | None:
    """Returns an error message, or None when the user was created."""
    name = name.strip()
    if not NAME_RE.match(name):
        return "User name: 2-40 letters, digits, dot, dash, underscore or @."
    if role not in ROLES:
        return "Unknown role."
    if (e := check_password_rules(password)):
        return e
    with _lock:
        users = load_users()
        if name.lower() in {u.lower() for u in users}:
            return "That user name already exists."
        users[name] = {"hash": generate_password_hash(password), "role": role}
        if must_change:
            users[name]["must_change"] = True
        _save(users)
    return None


def generate_password() -> str:
    """Easy to read out and type: 12 letters/digits in 3 groups, no look-alike characters (0/O, 1/l/I)."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3))


def create_user(name: str) -> tuple[str | None, str | None]:
    """New normal user with a site-made password they must change at first sign-in. Returns (error, password)."""
    pw = generate_password()
    err = add_user(name, pw, "user", must_change=True)
    return (err, None) if err else (None, pw)


def reset_password(name: str) -> tuple[str | None, str | None]:
    """Admin reset: the site makes a new password; the person must change it at next sign-in."""
    pw = generate_password()
    with _lock:
        users = load_users()
        if name not in users:
            return "No such user.", None
        users[name]["hash"] = generate_password_hash(pw)
        users[name]["must_change"] = True
        _save(users)
    return None, pw


def must_change(name: str) -> bool:
    return bool(load_users().get(name, {}).get("must_change"))


def change_own_password(name: str, current: str, new: str, again: str) -> str | None:
    users = load_users()
    if name not in users or not check_password_hash(users[name]["hash"], current):
        return "Your current password is not correct."
    if new != again:
        return "The two new passwords are different."
    if (e := check_password_rules(new)):
        return e
    if new == current:
        return "Please choose a password different from the current one."
    with _lock:
        users = load_users()
        users[name]["hash"] = generate_password_hash(new)
        users[name].pop("must_change", None)
        _save(users)
    return None


def too_many_failures(*keys: str) -> bool:
    now = time.time()
    for k in keys:
        _fails[k] = [t for t in _fails.get(k, []) if now - t < 900]
        if len(_fails[k]) >= 8:
            return True
    return False


def verify(name: str, password: str, addr: str) -> str | None:
    """Returns the exact user name on success. Failed tries are throttled (8 per 15 minutes)."""
    keys = (f"u:{name.lower()}", f"a:{addr}")
    if too_many_failures(*keys):
        return None
    users = load_users()
    exact = next((u for u in users if u.lower() == name.strip().lower()), None)
    # hash a dummy when the user is unknown so timing does not reveal which names exist
    ok = check_password_hash(users[exact]["hash"] if exact else generate_password_hash("x"), password)
    if exact and ok:
        for k in keys:
            _fails.pop(k, None)
        return exact
    for k in keys:
        _fails.setdefault(k, []).append(time.time())
    return None


def bootstrap_from_env() -> None:
    """Create the first admin from ADMIN_USER / ADMIN_PASSWORD when no users exist.

    Locked out? Set ADMIN_RESET=1 as well: the admin ADMIN_USER is then created, or given the ADMIN_PASSWORD, at
    startup. Only someone who can change the server's settings can do this. Remove ADMIN_RESET afterwards."""
    name = (os.environ.get("ADMIN_USER") or "admin").strip()
    pw = os.environ.get("ADMIN_PASSWORD") or ""
    users = load_users()
    if users and os.environ.get("ADMIN_RESET") == "1":
        err = check_password_rules(pw) if pw else "ADMIN_PASSWORD is not set"
        if not err and not NAME_RE.match(name):
            err = "ADMIN_USER is not a valid user name"
        if err:
            print(f"[startup] ADMIN_RESET: nothing changed - {err}", flush=True)
            return
        with _lock:
            users = load_users()
            key = next((u for u in users if u.lower() == name.lower()), name)
            users[key] = {"hash": generate_password_hash(pw), "role": "admin"}
            _save(users)
        print(f"[startup] ADMIN_RESET: '{key}' is now an admin with the ADMIN_PASSWORD. Remove ADMIN_RESET.", flush=True)
        return
    if users:
        print("[startup] users exist (" + ", ".join(sorted(users)) + "); ADMIN_USER / ADMIN_PASSWORD ignored.", flush=True)
        return
    if not pw:
        print("[startup] no users yet and ADMIN_PASSWORD is not set: nobody can sign in.", flush=True)
        return
    err = add_user(name, pw, "admin")
    print(f"[startup] first admin '{name}': " + (f"NOT created - {err}" if err else "created."), flush=True)
