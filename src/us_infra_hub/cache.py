from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

_DEFAULT_TTL = 300.0


class Cache:
    def __init__(self, path: str | None = None) -> None:
        if path is None:
            root = os.environ.get(
                "US_INFRA_HUB_CACHE", str(Path.home() / ".cache" / "us-infra-hub")
            )
            path = str(Path(root) / "cache.db")
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        with self._lock:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS cache ("
                "key TEXT PRIMARY KEY, expires REAL, payload TEXT)"
            )
            self._db.commit()

    def get(self, key: str) -> tuple[object | None, bool]:
        with self._lock:
            row = self._db.execute(
                "SELECT expires, payload FROM cache WHERE key = ?", (key,)
            ).fetchone()
        if row is None:
            return None, False
        expires, payload = row
        if expires < time.time():
            return None, False
        return json.loads(payload), True

    def put(self, key: str, value: object, ttl: float = _DEFAULT_TTL) -> None:
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO cache (key, expires, payload) VALUES (?, ?, ?)",
                (key, time.time() + ttl, json.dumps(value)),
            )
            self._db.commit()
            self._db.execute("DELETE FROM cache WHERE expires < ?", (time.time(),))
            self._db.commit()


def make_key(parts: list[object]) -> str:
    joined = "\x1f".join(str(part) for part in parts)
    return hashlib.sha256(joined.encode()).hexdigest()
