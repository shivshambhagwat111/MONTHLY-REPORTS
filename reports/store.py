"""Where the site keeps its own small records: logins and the activity log.

Two places, chosen by settings:
  * DATABASE_URL set (e.g. a free Postgres)  -> stored there. Needed on hosts whose disk is wiped on restart.
  * otherwise                                -> small files in the data folder (LONGTAIL_DATA_DIR).

No report data is stored. Raw files are read while a report is being made and are not kept.
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(os.environ.get("LONGTAIL_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
_lock = threading.Lock()


DATABASE_URL = os.environ.get("DATABASE_URL", "")


def _connect():
    import psycopg                       # only needed when DATABASE_URL is used
    con = psycopg.connect(DATABASE_URL, autocommit=True, connect_timeout=15)
    con.execute("CREATE TABLE IF NOT EXISTS kv (name TEXT PRIMARY KEY, value TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS events (id BIGSERIAL PRIMARY KEY, at TEXT, usr TEXT, action TEXT, detail TEXT)")
    return con


def load_json(name: str, default):
    """Small JSON record by name ('users'...)."""
    if DATABASE_URL:
        with _connect() as con:
            row = con.execute("SELECT value FROM kv WHERE name = %s", (name,)).fetchone()
        return json.loads(row[0]) if row else default
    p = DATA_DIR / f"{name}.json"
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save_json(name: str, obj) -> None:
    if DATABASE_URL:
        with _connect() as con:
            con.execute("INSERT INTO kv (name, value) VALUES (%s, %s) "
                        "ON CONFLICT (name) DO UPDATE SET value = EXCLUDED.value", (name, json.dumps(obj, sort_keys=True)))
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    p = DATA_DIR / f"{name}.json"
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
    os.replace(tmp, p)


def log_event(user: str, action: str, detail: str = "") -> None:
    at = datetime.now().isoformat(timespec="seconds")
    if DATABASE_URL:
        try:
            with _connect() as con:
                con.execute("INSERT INTO events (at, usr, action, detail) VALUES (%s, %s, %s, %s)",
                            (at, user, action, detail[:300]))
        except Exception:        # a log problem must never stop a report
            pass
        return
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rec = {"at": at, "user": user, "action": action, "detail": detail[:300]}
    with _lock, open(DATA_DIR / "audit.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_events(limit: int = 100) -> list[dict]:
    if DATABASE_URL:
        with _connect() as con:
            rows = con.execute("SELECT at, usr, action, detail FROM events ORDER BY id DESC LIMIT %s", (limit,)).fetchall()
        return [{"at": a, "user": u, "action": ac, "detail": d} for a, u, ac, d in rows]
    p = DATA_DIR / "audit.jsonl"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        lines = f.readlines()[-limit:]
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    return out[::-1]
