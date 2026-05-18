from __future__ import annotations

import os
import sqlite3
import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from src.config import SecureConfig


def test_config_singleton():
    c1 = SecureConfig.instance()
    c2 = SecureConfig.instance()
    assert c1 is c2


def test_encrypt_decrypt_roundtrip(temp_db_path):
    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        key = Fernet.generate_key()
        cipher = Fernet(key)

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        encrypted = config.encrypt("my_secret_value")
        decrypted = config.decrypt(encrypted)
        assert decrypted == "my_secret_value"


def test_get_returns_none_for_missing_key(temp_db_path):
    from src.models.database import init_db, close_db
    init_db(str(temp_db_path))
    config = SecureConfig.instance()
    result = config.get("feishu_app_id")
    assert result is None
    close_db()


def test_set_and_get_persists_value(temp_db_path):
    from src.models.database import init_db, get_connection, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        config.set("feishu_app_id", "app_12345")
        result = config.get("feishu_app_id")
        assert result == "app_12345"

    close_db()


def test_delete_removes_from_cache_and_db(temp_db_path):
    from src.models.database import init_db, get_connection, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        config.set("feishu_app_id", "app_12345")
        assert config.get("feishu_app_id") == "app_12345"
        config.delete("feishu_app_id")
        assert config.get("feishu_app_id") is None

    close_db()


def test_cache_prevents_duplicate_decrypt(temp_db_path):
    from src.models.database import init_db, get_connection, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        config.set("feishu_app_id", "cached_value")
        config._cache.clear()

        decrypt_count = 0
        original_decrypt = config.decrypt

        def counting_decrypt(token):
            nonlocal decrypt_count
            decrypt_count += 1
            return original_decrypt(token)

        config.decrypt = counting_decrypt

        config.get("feishu_app_id")
        config.get("feishu_app_id")
        assert decrypt_count == 1

    close_db()


def test_get_db_path_uses_portable_data_dir_for_source_mode(monkeypatch):
    from src.config import _get_db_path, _project_root
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    expected = _project_root() / "data" / "data.db"
    assert _get_db_path() == expected


def test_get_db_path_uses_executable_dir_for_frozen_mode(monkeypatch, tmp_path):
    from src.config import _get_db_path
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "极趣同步.exe"), raising=False)
    expected = tmp_path / "data" / "data.db"
    assert _get_db_path() == expected


def test_get_runtime_lock_path_is_independent_from_data_dir_on_windows(monkeypatch, tmp_path):
    from src.config import get_runtime_lock_path
    monkeypatch.setattr(sys, "platform", "win32", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "PortableDataRoot"))

    path = get_runtime_lock_path()

    assert path == tmp_path / "LocalAppData" / "zectrix-feishu-sync" / "runtime" / "app.lock"


def test_get_db_path_migrates_legacy_db_on_first_access(monkeypatch, tmp_path):
    from src.config import _get_db_path, _project_root
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "portable-root"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)

    legacy_dir = _project_root() / "db"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    legacy_db = legacy_dir / "data.db"

    try:
        conn = sqlite3.connect(legacy_db)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS secrets (key TEXT PRIMARY KEY, encrypted_value TEXT NOT NULL, updated_at TEXT DEFAULT (datetime('now')))"
        )
        conn.execute(
            "INSERT OR REPLACE INTO secrets(key, encrypted_value) VALUES(?, ?)",
            ("feishu_app_id", "legacy_token"),
        )
        conn.commit()
        conn.close()

        new_db = _get_db_path()
        copied = sqlite3.connect(new_db)
        row = copied.execute("SELECT encrypted_value FROM secrets WHERE key=?", ("feishu_app_id",)).fetchone()
        copied.close()

        assert row[0] == "legacy_token"
    finally:
        if legacy_db.exists():
            legacy_db.unlink()


def test_load_or_create_cipher_migrates_legacy_keystore(monkeypatch, tmp_path):
    from src.config import SecureConfig, _project_root, _gen_fallback_key, get_data_dir
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    monkeypatch.setattr("src.config.KEYRING_AVAILABLE", False)

    legacy_keystore = _project_root() / ".keystore"
    legacy_keystore.write_bytes(_gen_fallback_key())

    try:
        config = SecureConfig()
        new_keystore = get_data_dir() / ".keystore"
        assert new_keystore.exists()
        assert new_keystore.read_bytes() == legacy_keystore.read_bytes()
    finally:
        if legacy_keystore.exists():
            legacy_keystore.unlink()


def test_get_propagates_unexpected_errors(temp_db_path):
    from src.models.database import init_db, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        import src.config as cfg_mod
        SecureConfig._instance = None
        config = SecureConfig()
        config.set("test_key", "test_val")
        config._cache.clear()

        with patch.object(config, "decrypt", side_effect=ValueError("unexpected")):
            with pytest.raises(ValueError, match="unexpected"):
                config.get("test_key")

    close_db()


def test_gen_fallback_key_deterministic(monkeypatch, tmp_path):
    import platform
    import uuid
    monkeypatch.setattr(uuid, "getnode", lambda: 12345)
    monkeypatch.setattr(platform, "node", lambda: "test-host")
    from src.config import _gen_fallback_key
    k1 = _gen_fallback_key()
    k2 = _gen_fallback_key()
    assert k1 == k2


def test_keyring_success_path(monkeypatch, tmp_path):
    monkeypatch.setattr("src.config.KEYRING_AVAILABLE", True)
    with patch("src.config.keyring") as mock_kr:
        from cryptography.fernet import Fernet
        real_key = Fernet.generate_key()
        Fernet_instance = Fernet(real_key)
        mock_kr.get_password.return_value = real_key.decode()
        with patch("src.config.Fernet") as mock_fernet:
            mock_fernet.generate_key.return_value = real_key
            mock_fernet.return_value = Fernet_instance
            config = SecureConfig()
            encrypted = config.encrypt("hello")
            decrypted = config.decrypt(encrypted)
            assert decrypted == "hello"


def test_non_ascii_encrypt_decrypt(temp_db_path):
    from src.models.database import init_db, close_db
    init_db(str(temp_db_path))
    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        plain = "飞书App Secret 密钥 🔑"
        encrypted = config.encrypt(plain)
        decrypted = config.decrypt(encrypted)
        assert decrypted == plain
    close_db()


def test_get_invalid_token_clears_secret_and_marks_invalid(temp_db_path):
    from src.models.database import init_db, get_connection, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        good_cipher = Fernet(Fernet.generate_key())
        bad_cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return good_cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        encrypted = bad_cipher.encrypt(b"broken").decode()
        conn = get_connection()
        conn.execute(
            "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?)",
            ("feishu_user_access_token", encrypted),
        )
        conn.commit()

        result = config.get("feishu_user_access_token")
        assert result is None
        assert config.consume_invalid_key("feishu_user_access_token") is True
        remaining = conn.execute(
            "SELECT encrypted_value FROM secrets WHERE key=?",
            ("feishu_user_access_token",),
        ).fetchone()
        assert remaining is None

    close_db()


def test_get_propagates_unexpected_errors(temp_db_path):
    from src.models.database import init_db, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        import src.config as cfg_mod
        SecureConfig._instance = None
        config = SecureConfig()
        config.set("test_key", "test_val")
        config._cache.clear()

        with patch.object(config, "decrypt", side_effect=ValueError("unexpected")):
            with pytest.raises(ValueError, match="unexpected"):
                config.get("test_key")

    close_db()


def test_gen_fallback_key_deterministic(monkeypatch, tmp_path):
    import platform
    import uuid
    monkeypatch.setattr(uuid, "getnode", lambda: 12345)
    monkeypatch.setattr(platform, "node", lambda: "test-host")
    from src.config import _gen_fallback_key
    k1 = _gen_fallback_key()
    k2 = _gen_fallback_key()
    assert k1 == k2


def test_keyring_success_path(monkeypatch, tmp_path):
    monkeypatch.setattr("src.config.KEYRING_AVAILABLE", True)
    with patch("src.config.keyring") as mock_kr:
        from cryptography.fernet import Fernet
        real_key = Fernet.generate_key()
        Fernet_instance = Fernet(real_key)
        mock_kr.get_password.return_value = real_key.decode()
        with patch("src.config.Fernet") as mock_fernet:
            mock_fernet.generate_key.return_value = real_key
            mock_fernet.return_value = Fernet_instance
            config = SecureConfig()
            encrypted = config.encrypt("hello")
            decrypted = config.decrypt(encrypted)
            assert decrypted == "hello"


def test_non_ascii_encrypt_decrypt(temp_db_path):
    from src.models.database import init_db, close_db
    init_db(str(temp_db_path))
    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        plain = "飞书App Secret 密钥 🔑"
        encrypted = config.encrypt(plain)
        decrypted = config.decrypt(encrypted)
        assert decrypted == plain
    close_db()


def test_get_invalid_token_clears_secret_and_marks_invalid(temp_db_path):
    from src.models.database import init_db, get_connection, close_db
    init_db(str(temp_db_path))

    with patch.object(SecureConfig, "_load_or_create_cipher") as mock_load:
        from cryptography.fernet import Fernet
        good_cipher = Fernet(Fernet.generate_key())
        bad_cipher = Fernet(Fernet.generate_key())

        def _fake_load():
            return good_cipher

        mock_load.side_effect = _fake_load

        config = SecureConfig()
        encrypted = bad_cipher.encrypt(b"broken").decode()
        conn = get_connection()
        conn.execute(
            "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?)",
            ("feishu_user_access_token", encrypted),
        )
        conn.commit()

        result = config.get("feishu_user_access_token")
        assert result is None
        assert config.consume_invalid_key("feishu_user_access_token") is True
        remaining = conn.execute(
            "SELECT encrypted_value FROM secrets WHERE key=?",
            ("feishu_user_access_token",),
        ).fetchone()
        assert remaining is None

    close_db()
