"""Where the site keeps its own small files: the folder for logins and the activity log.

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


def log_event(user: str, action: str, detail: str = "") -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rec = {"at": datetime.now().isoformat(timespec="seconds"), "user": user, "action": action, "detail": detail[:300]}
    with _lock, open(DATA_DIR / "audit.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_events(limit: int = 100) -> list[dict]:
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
