from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from src.ui.tray import TrayManager, _app_icon_path


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_tray_manager_uses_app_icon_path_on_init(qapp):
    tray = TrayManager()

    assert _app_icon_path() == Path(__file__).resolve().parents[1] / "src" / "ui" / "favicon.ico"
    assert tray.icon().isNull() is False
    assert tray.toolTip() == "极趣同步 · 运行中"
    assert tray._pause_action.text() == "暂停同步"


def test_tray_manager_updates_pause_text_and_tooltip(qapp):
    tray = TrayManager()

    tray.set_paused(True)

    assert tray.toolTip() == "极趣同步 · 已暂停"
    assert tray._pause_action.text() == "恢复同步"
    assert tray._pause_action.isChecked() is True

    tray.set_paused(False)

    assert tray.toolTip() == "极趣同步 · 运行中"
    assert tray._pause_action.text() == "暂停同步"
    assert tray._pause_action.isChecked() is False
