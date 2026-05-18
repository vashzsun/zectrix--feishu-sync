# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Desktop app (PySide6) that syncs Feishu calendar events and tasks to Zectrix e-ink display devices. Runs as a system tray application on Windows.

## Commands

```bash
pip install -e .                        # Install in dev mode (includes dev deps)
python -m src.main                      # Run the app
python -m pytest tests/ -v              # Run all tests (TDD phase gates require this)
python -m pytest tests/test_<name>.py -v  # Run a single test file
python -m py_compile src/<path>.py      # Syntax check a file
pyinstaller --onefile --windowed --name "极趣同步" src/main.py  # Build exe
```

**Important**: Use `python -m pytest` (not bare `pytest`). Tests require the project installed in dev mode (`pip install -e .`).

## Architecture

Three-layer design with threading constraints:

```
src/ui/          PySide6 widgets (main thread = Qt event loop)
src/services/    API clients + sync logic (APScheduler thread pool)
src/models/      SQLite data access (thread-safe via WAL + check_same_thread=False)
```

Qt Signals are the only bridge from background threads to the UI. Never manipulate widgets directly from a non-main thread.

**Startup wiring** ([src/main.py](src/main.py)): `main()` instantiates all singletons, connects signals, starts the scheduler, and runs `app.exec()`.

## Key singletons

- `SecureConfig.instance()` — Fernet-encrypted secrets backed by OS keyring + SQLite `secrets` table. All credentials (App ID/Secret, API keys, OAuth tokens) go through `get()`/`set()`/`delete()`.
- `FeishuClient.instance()` — Feishu SDK + httpx hybrid. Calendar/task APIs use raw HTTP with `_http_headers()`; OAuth uses local callback server on dynamic port.
- `ZectrixClient` — Wraps `https://cloud.zectrix.com/open/v1/` with `X-API-Key` header. All responses must have `code: 0`.
- `get_connection()` — Module-level SQLite connection. Must be initialized via `init_db()` before use.

## Database

Five tables defined in [src/models/schema.py](src/models/schema.py): `device_mappings`, `sync_mapping`, `sync_log`, `secrets`, `feishu_items`. `feishu_items` is a local cache of Feishu data before pushing to Zectrix. DDL uses `CREATE TABLE IF NOT EXISTS` — schema changes must add new statements to `ALL_TABLES`.

## Sync flow

Two-phase via `SyncEngine.run_full_sync()`:

1. **Fetch** ([src/services/sync_engine.py:50](src/services/sync_engine.py#L50)): Pull calendar events and incomplete tasks from Feishu → upsert into `feishu_items` table. Items no longer present in Feishu are marked `orphaned`.
2. **Push** ([src/services/sync_engine.py:121](src/services/sync_engine.py#L121)): For each device, push `new`/`updated` items via Zectrix todo API, then delete orphaned items from Zectrix.

`FeishuError` code `-2` means auth expired — invalidate tokens and prompt re-auth. `ZectrixError` code `-1` means configuration issue (missing API key, network).

## OAuth

FeishuClient starts a local HTTP callback server with port fallback ([src/services/feishu_client.py:343](src/services/feishu_client.py#L343)). The actual redirect URI is stored in `self._oauth_redirect_uri` after binding and used by `_exchange_code()`. Never hardcode the redirect URI — the callback port may change if 8888 is occupied.

## Encryption

`SecureConfig` uses a Fernet key stored in OS keyring (fallback: `~/.keystore` file with `0o600`). The `patch_cipher` and `patch_keyring` autouse fixtures in [tests/conftest.py](tests/conftest.py) mock these globally. `secrets` table values are the Fernet token strings; `SecureConfig.get()` decrypts them transparently.

## Design system

Light theme only. Warm orange accent (`#c2410c`), warm paper white background (`#faf9f8`). See [DESIGN.md](DESIGN.md) for full color/typography/spacing tokens. QSS stylesheet is embedded in `MainWindow.__init__()` using objectName selectors. Banned patterns: blue SaaS palette, card grids, hero metrics, glassmorphism, gradient text, side-stripe borders.

## Feishu API mode

This project calls most Feishu APIs via raw `httpx` requests (not the lark SDK) using user access tokens in `Authorization: Bearer` headers. The SDK (`lark-oapi`) is only used for `GetTask`. Calendar and task list/task listing all go through handcrafted HTTP calls.
