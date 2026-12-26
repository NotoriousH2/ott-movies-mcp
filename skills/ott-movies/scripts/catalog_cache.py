"""Bounded local cache of public catalog data. No account profiles or raw requests."""
from contextlib import closing, contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from threading import Lock
from time import time
from typing import Any, Literal

TTL = 600
CAPACITY = 80
_LOCKS = [Lock() for _ in range(64)]
STORAGE_ERRORS = (OSError, sqlite3.Error, ValueError)


def directory():
    return Path(os.environ.get("OTT_MOVIES_HOME") or Path.home() / ".ott-movies")


def private_mode():
    return os.environ.get("OTT_MOVIES_PRIVATE") == "1"


def private_notice():
    return dict(status="private_mode", message="공용 PC 모드에서는 프로필과 캐시, 추천 파일을 사용하지 않습니다.")


def enabled():
    return not private_mode() and os.environ.get("OTT_MOVIES_CACHE", "1") != "0"


@contextmanager
def database():
    folder = directory()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(sqlite3.connect(folder / "catalog.sqlite3", timeout=1)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS catalog (key TEXT PRIMARY KEY, saved REAL, data TEXT)")
        now = time()
        db.execute("DELETE FROM catalog WHERE saved <= ? OR saved > ?", (now - TTL, now))
        yield db


def cached(request, load):
    if not enabled():
        return load()
    token = sha256(request).hexdigest()
    # The network request must not hold a database write lock.
    with _LOCKS[int(token[:2], 16) % len(_LOCKS)]:
        try:
            with database() as db:
                row = db.execute("SELECT data FROM catalog WHERE key = ?", (token,)).fetchone()
            if row:
                rows = json.loads(row[0])
                if isinstance(rows, list) and all(isinstance(r, dict) for r in rows):
                    return rows
        except STORAGE_ERRORS:
            pass
        rows = load()
        if not rows:
            return rows
        try:
            payload = json.dumps(rows, ensure_ascii=False)
            if len(payload.encode()) <= 1_000_000:
                with database() as db:
                    db.execute("INSERT OR REPLACE INTO catalog VALUES (?, ?, ?)", (token, time(), payload))
                    db.execute("DELETE FROM catalog WHERE key IN (SELECT key FROM catalog "
                               "ORDER BY saved DESC, rowid DESC LIMIT -1 OFFSET ?)", (CAPACITY,))
        except STORAGE_ERRORS:
            pass
        return rows


def movie_cache(action: Literal["status", "clear"] = "status") -> dict[str, Any]:
    """영화 조회 캐시 상태를 확인합니다. 삭제를 요청한 경우에만 clear를 사용합니다. 취향 기록은 유지합니다."""
    if action not in ("status", "clear"):
        return dict(status="invalid_filter")
    if private_mode():
        return private_notice()
    count = 0
    if (directory() / "catalog.sqlite3").is_file():
        try:
            with database() as db:
                if action == "clear":
                    db.execute("DELETE FROM catalog")
                count = db.execute("SELECT COUNT(*) FROM catalog").fetchone()[0]
        except STORAGE_ERRORS:
            return dict(status="cache_error")
    return dict(status="cleared" if action == "clear" else "ok", enabled=enabled(),
                entries=count, ttl_seconds=TTL, capacity=CAPACITY)
