from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import hashlib
import base64
import platform
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv

try:
    import keyring
    KEYRING_AVAILABLE = True
except ImportError:
    KEYRING_AVAILABLE = False

SERVICE_NAME = "com.zectrix.feishu-sync"
KEY_NAME = "master_key"

SECRET_KEYS = {
    "feishu_app_id": "飞书 App ID",
    "feishu_app_secret": "飞书 App Secret",
    "zectrix_api_key": "极趣 API Key",
}

_env_file = Path(__file__).resolve().parent.parent / ".env"
if _env_file.exists():
    load_dotenv(_env_file, override=False)


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _runtime_root() -> Path:
    custom = os.environ.get("DATA_DIR", "")
    if custom:
        return Path(custom)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _project_root()


def get_data_dir() -> Path:
    return _runtime_root() / "data"


def get_runtime_lock_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_RUNTIME_DIR", Path.home() / ".cache"))
    return base / "zectrix-feishu-sync" / "runtime" / "app.lock"


def _legacy_db_candidates() -> list[Path]:
    candidates = [_project_root() / "db" / "data.db"]
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "db" / "data.db")
    return candidates


def _ensure_portable_db(target_path: Path) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        return target_path
    for legacy_path in _legacy_db_candidates():
        if legacy_path.exists() and legacy_path != target_path:
            shutil.copy2(legacy_path, target_path)
            break
    return target_path


def _get_db_path() -> Path:
    return _ensure_portable_db(get_data_dir() / "data.db")


def _gen_fallback_key() -> bytes:
    seed = f"{uuid.getnode()}{platform.node()}{SERVICE_NAME}".encode()
    return base64.urlsafe_b64encode(hashlib.sha256(seed).digest())


class SecureConfig:
    _instance: SecureConfig | None = None

    def __init__(self):
        self._db_path = _get_db_path()
        self._cipher = self._load_or_create_cipher()
        self._cache: dict[str, str] = {}
        self._invalid_keys: set[str] = set()

    @staticmethod
    def instance() -> SecureConfig:
        if SecureConfig._instance is None:
            SecureConfig._instance = SecureConfig()
        return SecureConfig._instance

    def _load_or_create_cipher(self) -> Fernet:
        if KEYRING_AVAILABLE:
            try:
                key = keyring.get_password(SERVICE_NAME, KEY_NAME)
                if key:
                    return Fernet(key.encode())
                new_key = Fernet.generate_key()
                keyring.set_password(SERVICE_NAME, KEY_NAME, new_key.decode())
                return Fernet(new_key)
            except Exception:
                pass
        fallback_path = get_data_dir() / ".keystore"
        if fallback_path.exists():
            return Fernet(fallback_path.read_bytes())
        legacy_path = _project_root() / ".keystore"
        fallback_path.parent.mkdir(parents=True, exist_ok=True)
        if legacy_path.exists() and legacy_path != fallback_path:
            shutil.copy2(legacy_path, fallback_path)
            return Fernet(fallback_path.read_bytes())
        key = _gen_fallback_key()
        fallback_path.write_bytes(key)
        os.chmod(fallback_path, 0o600)
        return Fernet(key)

    @property
    def db_path(self) -> Path:
        return self._db_path

    def encrypt(self, value: str) -> str:
        return self._cipher.encrypt(value.encode()).decode()

    def decrypt(self, token: str) -> str:
        return self._cipher.decrypt(token.encode()).decode()

    def get(self, key: str) -> str | None:
        if key in self._cache:
            return self._cache[key]
        from src.models.database import get_connection
        conn = get_connection()
        try:
            row = conn.execute("SELECT encrypted_value FROM secrets WHERE key = ?", (key,)).fetchone()
            if row:
                try:
                    val = self.decrypt(row[0])
                except InvalidToken:
                    conn.execute("DELETE FROM secrets WHERE key = ?", (key,))
                    conn.commit()
                    self._cache.pop(key, None)
                    self._invalid_keys.add(key)
                    return None
                self._cache[key] = val
                return val
        except (sqlite3.OperationalError, RuntimeError):
            pass
        return None

    def consume_invalid_key(self, key: str) -> bool:
        if key in self._invalid_keys:
            self._invalid_keys.remove(key)
            return True
        return False

    def set(self, key: str, value: str):
        from src.models.database import get_connection
        token = self.encrypt(value)
        conn = get_connection()
        conn.execute(
            "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET encrypted_value=excluded.encrypted_value, updated_at=datetime('now')",
            (key, token),
        )
        conn.commit()
        self._cache[key] = value

    def delete(self, key: str):
        from src.models.database import get_connection
        conn = get_connection()
        conn.execute("DELETE FROM secrets WHERE key = ?", (key,))
        conn.commit()
        self._cache.pop(key, None)
