from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest


@pytest.fixture
def temp_db_path():
    d = tempfile.mkdtemp(prefix="test_zectrix_")
    yield Path(d) / "test.db"
    import shutil
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def patch_cipher():
    with patch("src.config.Fernet") as mock_fernet:
        instance = MagicMock()
        instance.encrypt.return_value = b"encrypted_val"
        instance.decrypt.return_value = b"decrypted_val"
        mock_fernet.return_value = instance
        mock_fernet.generate_key.return_value = b"test_key_32_bytes_long_12345!"
        yield mock_fernet


@pytest.fixture(autouse=True)
def patch_keyring():
    with patch("src.config.keyring") as mock_kr:
        mock_kr.get_password.return_value = None
        mock_kr.set_password.return_value = None
        yield mock_kr


@pytest.fixture(autouse=True)
def patch_config_singleton():
    import src.config
    src.config.SecureConfig._instance = None
    yield
    src.config.SecureConfig._instance = None


@pytest.fixture(autouse=True)
def patch_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    yield tmp_path


@pytest.fixture(autouse=True)
def reset_db_module():
    import src.models.database as db
    db._db_conn = None
    db._db_path = ""
    yield
    db._db_conn = None
    db._db_path = ""
