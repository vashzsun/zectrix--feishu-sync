from __future__ import annotations

from pathlib import Path

from src.utils.logger import setup_logger


def test_setup_logger_works_without_stderr(monkeypatch, tmp_path):
    monkeypatch.setattr("src.utils.logger.get_data_dir", lambda: Path(tmp_path))
    monkeypatch.setattr("sys.stderr", None)

    setup_logger()
