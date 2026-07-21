from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from src.ui.settings_tab import SettingsTab


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_settings_tab_defaults_enable_unlinked_todo_cleanup(qapp):
    tab = SettingsTab()

    assert tab.get_settings()["delete_unlinked_todos"] is True


def test_settings_tab_set_settings_updates_unlinked_todo_cleanup(qapp):
    tab = SettingsTab()

    tab.set_settings({"delete_unlinked_todos": False})

    assert tab.get_settings()["delete_unlinked_todos"] is False


def test_settings_tab_defaults_enable_startup_auto_sync(qapp):
    tab = SettingsTab()

    settings = tab.get_settings()

    assert settings["interval_minutes"] == 10
    assert settings["sync_days"] == 3
    assert settings["startup_auto_sync"] is True


def test_settings_tab_set_settings_updates_startup_auto_sync(qapp):
    tab = SettingsTab()

    tab.set_settings({"startup_auto_sync": False})

    assert tab.get_settings()["startup_auto_sync"] is False


def test_settings_tab_set_settings_updates_combo_values(qapp):
    tab = SettingsTab()

    tab.set_settings({"interval_minutes": 0, "sync_days": 0})

    settings = tab.get_settings()

    assert settings["interval_minutes"] == 0
    assert settings["sync_days"] == 0


def test_settings_tab_defaults_disable_startup_minimized(qapp):
    tab = SettingsTab()

    settings = tab.get_settings()

    assert settings["startup_minimized"] is False


def test_settings_tab_set_settings_updates_startup_minimized(qapp):
    tab = SettingsTab()

    tab.set_settings({"startup_minimized": True})

    assert tab.get_settings()["startup_minimized"] is True


def test_settings_tab_defaults_disable_launch_at_login(qapp):
    tab = SettingsTab()

    settings = tab.get_settings()

    assert settings["launch_at_login"] is False


def test_settings_tab_set_settings_updates_launch_at_login(qapp):
    tab = SettingsTab()

    tab.set_settings({"launch_at_login": True})

    assert tab.get_settings()["launch_at_login"] is True
