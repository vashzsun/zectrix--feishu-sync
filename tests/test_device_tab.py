from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication, QPushButton

from src.ui.device_tab import DeviceTab


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_device_tab_has_sync_now_button(qapp):
    tab = DeviceTab()

    assert hasattr(tab, "sync_now_btn")
    assert isinstance(tab.sync_now_btn, QPushButton)
    assert tab.sync_now_btn.text() == "立即同步"


def test_clicking_sync_now_emits_signal(qapp):
    tab = DeviceTab()
    events = []

    tab.sync_now_requested.connect(lambda: events.append(True))
    tab.sync_now_btn.click()

    assert events == [True]


def test_set_sync_busy_updates_button_state(qapp):
    tab = DeviceTab()

    tab.set_sync_busy(True)

    assert tab.sync_now_btn.isEnabled() is False
    assert tab.fetch_devices_btn.isEnabled() is False
    assert tab.sync_now_btn.text() == "同步中..."

    tab.set_sync_busy(False)

    assert tab.sync_now_btn.isEnabled() is True
    assert tab.fetch_devices_btn.isEnabled() is True
    assert tab.sync_now_btn.text() == "立即同步"


def test_update_task_table_renders_sync_rows(qapp):
    tab = DeviceTab()

    tab.update_task_table([
        {
            "status_text": "待同步",
            "summary": "Write code",
            "source_type_text": "任务",
            "time_text": "05-20 00:00",
            "last_synced_at": "2026-05-14 10:00:00",
            "note_text": "新建待推送",
            "status_color": "#c2410c",
        }
    ])

    assert tab.task_table.rowCount() == 1
    assert tab.task_table.item(0, 0).text() == "待同步"
    assert tab.task_table.item(0, 1).text() == "Write code"
    assert tab.task_table.item(0, 2).text() == "任务"
    assert tab.task_table.item(0, 4).text() == "05-14 10:00:00"
    assert tab.task_count_label.text() == "共 1 条任务"


def test_update_task_table_shows_empty_state(qapp):
    tab = DeviceTab()

    tab.update_task_table([])

    assert tab.task_table.rowCount() == 0
    assert tab.task_count_label.text() == "当前没有待同步任务"
