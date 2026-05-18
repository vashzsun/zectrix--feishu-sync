from __future__ import annotations

import sqlite3
import pytest
from src.models.database import init_db, get_connection, close_db
from src.models.schema import ALL_TABLES


def test_init_db_creates_all_tables(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    table_names = [r[0] for r in rows]
    assert "device_mappings" in table_names
    assert "sync_mapping" in table_names
    assert "sync_log" in table_names
    assert "secrets" in table_names
    close_db()


def test_init_db_idempotent(temp_db_path):
    init_db(str(temp_db_path))
    init_db(str(temp_db_path))
    conn = get_connection()
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
    assert len(rows) == 5
    close_db()


def test_wal_mode(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()
    row = conn.execute("PRAGMA journal_mode").fetchone()
    assert row[0].upper() == "WAL"
    close_db()


def test_init_db_sets_schema_user_version(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()
    row = conn.execute("PRAGMA user_version").fetchone()
    assert row[0] == 1
    close_db()


def test_init_db_upgrades_legacy_database_without_user_version(temp_db_path):
    legacy_conn = sqlite3.connect(temp_db_path)
    legacy_conn.execute(
        "CREATE TABLE secrets (key TEXT PRIMARY KEY, encrypted_value TEXT NOT NULL, updated_at TEXT DEFAULT (datetime('now')))"
    )
    legacy_conn.execute(
        "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?)",
        ("feishu_app_id", "legacy_token"),
    )
    legacy_conn.commit()
    legacy_conn.close()

    init_db(str(temp_db_path))
    conn = get_connection()

    version = conn.execute("PRAGMA user_version").fetchone()
    assert version[0] == 1

    row = conn.execute("SELECT encrypted_value FROM secrets WHERE key=?", ("feishu_app_id",)).fetchone()
    assert row[0] == "legacy_token"

    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()
    table_names = {r[0] for r in rows}
    assert {"device_mappings", "sync_mapping", "sync_log", "secrets", "feishu_items"}.issubset(table_names)
    close_db()


def test_sync_mapping_unique_constraint(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()

    conn.execute(
        "INSERT INTO sync_mapping(feishu_ref_type, feishu_ref_id, device_id, content_hash) VALUES(?, ?, ?, ?)",
        ("task", "feishu_task_001", "AA:BB:CC", "hash1"),
    )
    conn.commit()

    try:
        conn.execute(
            "INSERT INTO sync_mapping(feishu_ref_type, feishu_ref_id, device_id, content_hash) VALUES(?, ?, ?, ?)",
            ("task", "feishu_task_001", "AA:BB:CC", "hash2"),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        pass

    row = conn.execute(
        "SELECT content_hash FROM sync_mapping WHERE feishu_ref_type=? AND feishu_ref_id=? AND device_id=?",
        ("task", "feishu_task_001", "AA:BB:CC"),
    ).fetchone()

    assert row[0] == "hash1"
    close_db()


def test_secrets_table_upsert(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()

    conn.execute(
        "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET encrypted_value=excluded.encrypted_value, updated_at=datetime('now')",
        ("feishu_app_id", "enc_v1"),
    )
    conn.commit()

    conn.execute(
        "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET encrypted_value=excluded.encrypted_value, updated_at=datetime('now')",
        ("feishu_app_id", "enc_v2"),
    )
    conn.commit()

    row = conn.execute("SELECT encrypted_value FROM secrets WHERE key=?", ("feishu_app_id",)).fetchone()
    assert row[0] == "enc_v2"
    close_db()


def test_get_connection_raises_before_init():
    import src.models.database as db
    db._db_conn = None
    with pytest.raises(RuntimeError, match="not initialized"):
        db.get_connection()


def test_close_db_clears_connection(temp_db_path):
    import src.models.database as db
    init_db(str(temp_db_path))
    assert db._db_conn is not None
    close_db()
    assert db._db_conn is None


def test_foreign_keys_enabled(temp_db_path):
    init_db(str(temp_db_path))
    conn = get_connection()
    row = conn.execute("PRAGMA foreign_keys").fetchone()
    assert row[0] == 1
    close_db()
