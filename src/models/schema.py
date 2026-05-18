DEVICE_MAPPINGS_TABLE = """
CREATE TABLE IF NOT EXISTS device_mappings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id       TEXT NOT NULL UNIQUE,
    device_alias    TEXT,
    board           TEXT,
    calendar_token  TEXT,
    task_list_id    TEXT,
    calendar_page_id TEXT DEFAULT '1',
    task_page_id    TEXT DEFAULT '2',
    enabled         INTEGER DEFAULT 1,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now'))
);
"""

SYNC_MAPPING_TABLE = """
CREATE TABLE IF NOT EXISTS sync_mapping (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    feishu_ref_type TEXT NOT NULL,
    feishu_ref_id   TEXT NOT NULL,
    device_id       TEXT NOT NULL,
    zectrix_todo_id INTEGER,
    last_title      TEXT,
    content_hash    TEXT NOT NULL,
    sync_status     TEXT DEFAULT 'synced',
    last_synced_at  TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now')),
    UNIQUE(feishu_ref_type, feishu_ref_id, device_id)
);
"""

SYNC_LOG_TABLE = """
CREATE TABLE IF NOT EXISTS sync_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id     TEXT,
    source_type   TEXT,
    action        TEXT,
    detail        TEXT,
    status        TEXT DEFAULT 'success',
    created_at    TEXT DEFAULT (datetime('now'))
);
"""

SECRETS_TABLE = """
CREATE TABLE IF NOT EXISTS secrets (
    key             TEXT PRIMARY KEY,
    encrypted_value TEXT NOT NULL,
    updated_at      TEXT DEFAULT (datetime('now'))
);
"""

FEISHU_ITEMS_TABLE = """
CREATE TABLE IF NOT EXISTS feishu_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    feishu_id       TEXT NOT NULL,
    source_type     TEXT NOT NULL,
    source_list_id  TEXT,
    feishu_app_id   TEXT NOT NULL,
    summary         TEXT NOT NULL,
    description     TEXT DEFAULT '',
    start_time      TEXT,
    end_time        TEXT,
    due_date        TEXT,
    location        TEXT,
    completed       INTEGER DEFAULT 0,
    completed_at    TEXT,
    content_hash    TEXT NOT NULL,
    zectrix_todo_id INTEGER,
    zectrix_api_key TEXT,
    sync_status     TEXT DEFAULT 'new',
    last_fetched_at TEXT,
    last_synced_at  TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    updated_at      TEXT DEFAULT (datetime('now')),
    UNIQUE(feishu_id, source_type, feishu_app_id)
);
"""

ALL_TABLES = [DEVICE_MAPPINGS_TABLE, SYNC_MAPPING_TABLE, SYNC_LOG_TABLE, SECRETS_TABLE, FEISHU_ITEMS_TABLE]
