from __future__ import annotations

import sqlite3
from pathlib import Path

from src.models.schema import ALL_TABLES


_db_conn: sqlite3.Connection | None = None
_db_path: str = ""
_SCHEMA_VERSION = 1


def init_db(db_path: str):
    global _db_conn, _db_path
    _db_path = db_path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    _db_conn = sqlite3.connect(db_path, check_same_thread=False)
    _db_conn.execute("PRAGMA journal_mode=WAL")
    _db_conn.execute("PRAGMA foreign_keys=ON")
    _migrate()


def _migrate():
    version = _db_conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        for ddl in ALL_TABLES:
            _db_conn.execute(ddl)
        _db_conn.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
        _db_conn.commit()
        return

    for ddl in ALL_TABLES:
        _db_conn.execute(ddl)
    _db_conn.commit()


def get_connection() -> sqlite3.Connection:
    if _db_conn is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _db_conn


def close_db():
    global _db_conn
    if _db_conn:
        _db_conn.close()
        _db_conn = None
