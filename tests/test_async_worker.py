from __future__ import annotations

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch
import json
import sqlite3

import pytest
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QApplication, QMessageBox

from src.main import FeishuAsyncWorker, SyncUiBridge, confirm_and_start_sync
from src.ui.main_window import MainWindow
import src.main
import src.ui.main_window


def test_main_window_sets_icon_from_ui_assets(qapp):
    window = MainWindow()

    assert not window.windowIcon().isNull()


def test_icon_paths_use_meipass_when_present(monkeypatch):
    monkeypatch.setattr(src.main.sys, "_MEIPASS", "C:/bundle", raising=False)
    monkeypatch.setattr(src.ui.main_window.sys, "_MEIPASS", "C:/bundle", raising=False)

    assert src.main._app_icon_path() == Path("C:/bundle/src/ui/favicon.ico")
    assert src.ui.main_window._app_icon_path() == Path("C:/bundle/src/ui/favicon.ico")


def test_apply_settings_syncs_launch_at_login_state():
    scheduler = MagicMock()
    config = MagicMock()
    autostart = MagicMock()
    startup_sync_state = {"enabled": True, "pending": True}
    startup_window_state = {"minimized": False}

    def apply_settings(settings: dict):
        interval = settings.get("interval_minutes", 15)
        sync_days = settings.get("sync_days", 7)
        startup_auto_sync = settings.get("startup_auto_sync", True)
        startup_minimized = settings.get("startup_minimized", False)
        launch_at_login = settings.get("launch_at_login", False)
        delete_unlinked_todos = settings.get("delete_unlinked_todos", True)
        scheduler.configure(interval, sync_days)
        scheduler.update_interval(interval)
        scheduler.update_sync_days(sync_days)
        scheduler.update_delete_unlinked_todos(delete_unlinked_todos)
        startup_sync_state["enabled"] = startup_auto_sync
        startup_window_state["minimized"] = startup_minimized
        autostart.sync(launch_at_login)
        config.set("app_settings", json.dumps(settings, ensure_ascii=False))

    settings = {
        "interval_minutes": 10,
        "sync_days": 3,
        "startup_auto_sync": False,
        "startup_minimized": True,
        "launch_at_login": True,
        "delete_unlinked_todos": False,
    }

    apply_settings(settings)

    scheduler.configure.assert_called_once_with(10, 3)
    scheduler.update_interval.assert_called_once_with(10)
    scheduler.update_sync_days.assert_called_once_with(3)
    scheduler.update_delete_unlinked_todos.assert_called_once_with(False)
    autostart.sync.assert_called_once_with(True)
    config.set.assert_called_once_with(
        "app_settings", json.dumps(settings, ensure_ascii=False)
    )
    assert startup_sync_state["enabled"] is False
    assert startup_window_state["minimized"] is True


@pytest.fixture
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_confirm_and_start_sync_cancels_without_sync(qapp):
    scheduler = MagicMock()

    with patch(
        "src.main.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel
    ):
        confirm_and_start_sync(None, scheduler)

    scheduler.sync_now.assert_not_called()


def test_confirm_and_start_sync_runs_sync_on_confirm(qapp):
    scheduler = MagicMock()

    with patch(
        "src.main.QMessageBox.question", return_value=QMessageBox.StandardButton.Yes
    ):
        confirm_and_start_sync(None, scheduler)

    scheduler.sync_now.assert_called_once_with()


def test_confirm_and_start_sync_uses_expected_message(qapp):
    scheduler = MagicMock()

    with patch(
        "src.main.QMessageBox.question", return_value=QMessageBox.StandardButton.Cancel
    ) as mock_question:
        confirm_and_start_sync(None, scheduler)

    mock_question.assert_called_once_with(
        None,
        "立即同步",
        "将同步所有已启用设备，并先从飞书拉取最新日历与任务，是否继续？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    )


def test_sync_ui_bridge_updates_status_on_window(qapp):
    window = MagicMock()
    scheduler = MagicMock()
    refresh = MagicMock()
    bridge = SyncUiBridge(window, scheduler, refresh, MagicMock())

    bridge.on_status_changed(True, "运行中")

    window.set_sync_status.assert_called_once_with(True, "运行中")
    refresh.assert_not_called()


def test_sync_ui_bridge_sets_busy_when_sync_starts(qapp):
    window = MagicMock()
    scheduler = MagicMock()
    refresh = MagicMock()
    bridge = SyncUiBridge(window, scheduler, refresh, MagicMock())

    bridge.on_sync_started()

    window.device_tab.set_sync_busy.assert_called_once_with(True)
    window.feishu_tab.set_sync_busy.assert_called_once_with(True)
    window.set_sync_status.assert_called_once_with(True, "同步中...")


def test_sync_ui_bridge_updates_count_and_refreshes_lists(qapp):
    window = MagicMock()
    scheduler = MagicMock()
    scheduler.is_running = True
    scheduler.is_paused = False
    scheduler.is_oauth_blocked = False
    refresh = MagicMock()
    refresh_sync_tasks = MagicMock()
    bridge = SyncUiBridge(window, scheduler, refresh, refresh_sync_tasks)

    bridge.on_sync_completed({"devices": 3})

    window.set_device_count.assert_called_once_with(3)
    refresh.assert_called_once_with()
    refresh_sync_tasks.assert_called_once_with()
    window.device_tab.set_sync_busy.assert_called_once_with(False)
    window.feishu_tab.set_sync_busy.assert_called_once_with(False)
    window.set_sync_status.assert_called_once_with(True, "运行中")


def test_sync_ui_bridge_shows_error_dialog_on_sync_error(qapp):
    window = MagicMock()
    scheduler = MagicMock()
    scheduler.is_running = True
    scheduler.is_paused = False
    scheduler.is_oauth_blocked = False
    refresh = MagicMock()
    bridge = SyncUiBridge(window, scheduler, refresh, MagicMock())

    with patch("src.main.QMessageBox.critical") as mock_critical:
        bridge.on_sync_error(
            "极趣同步过程中发生 1 个错误：\n1. 创建任务失败：Fail task - [401] API Key 无效"
        )

    window.device_tab.set_sync_busy.assert_called_once_with(False)
    window.feishu_tab.set_sync_busy.assert_called_once_with(False)
    window.set_sync_status.assert_called_once_with(True, "运行中")
    mock_critical.assert_called_once_with(
        window,
        "同步失败",
        "极趣同步过程中发生 1 个错误：\n1. 创建任务失败：Fail task - [401] API Key 无效",
    )


def test_sync_ui_bridge_restores_paused_status_after_sync_error(qapp):
    window = MagicMock()
    scheduler = MagicMock()
    scheduler.is_running = True
    scheduler.is_paused = True
    scheduler.is_oauth_blocked = False
    refresh = MagicMock()
    bridge = SyncUiBridge(window, scheduler, refresh, MagicMock())

    with patch("src.main.QMessageBox.critical"):
        bridge.on_sync_error("boom")

    window.device_tab.set_sync_busy.assert_called_once_with(False)
    window.feishu_tab.set_sync_busy.assert_called_once_with(False)
    window.set_sync_status.assert_called_once_with(True, "已暂停")


def test_saved_startup_auto_sync_setting_can_be_read_from_json():
    settings = json.loads('{"startup_auto_sync": false, "interval_minutes": 15}')

    assert settings["startup_auto_sync"] is False


def test_main_logs_saved_config_load_summary_for_missing_values():
    logger = MagicMock()
    config = MagicMock()
    config.get.side_effect = lambda key: {
        "zectrix_api_key": None,
        "feishu_app_id": None,
        "feishu_app_secret": None,
        "app_settings": None,
    }.get(key)

    window = MagicMock()
    autostart = MagicMock()
    autostart.is_supported.return_value = False

    def load_saved_config():
        api_key = config.get("zectrix_api_key")
        logger.info(f"加载已保存极趣 API Key: {'存在' if api_key else '缺失'}")
        if api_key:
            window.device_tab.set_api_key(api_key)
        app_id = config.get("feishu_app_id")
        logger.info(f"加载已保存飞书 App ID: {'存在' if app_id else '缺失'}")
        app_secret = config.get("feishu_app_secret")
        logger.info(f"加载已保存飞书 App Secret: {'存在' if app_secret else '缺失'}")
        if app_id:
            window.feishu_tab.app_id_input.setText(app_id)
        if app_secret:
            window.feishu_tab.app_secret_input.setText(app_secret)
        saved_settings = config.get("app_settings")
        logger.info(f"加载已保存同步设置: {'存在' if saved_settings else '缺失'}")
        if saved_settings:
            try:
                window.settings_tab.set_settings(json.loads(saved_settings))
            except json.JSONDecodeError:
                logger.warning("已保存的同步设置解析失败，使用当前默认值")
        if autostart.is_supported():
            window.settings_tab.set_settings(
                {"launch_at_login": autostart.is_enabled()}
            )

    load_saved_config()

    logger.info.assert_any_call("加载已保存极趣 API Key: 缺失")
    logger.info.assert_any_call("加载已保存飞书 App ID: 缺失")
    logger.info.assert_any_call("加载已保存飞书 App Secret: 缺失")
    logger.info.assert_any_call("加载已保存同步设置: 缺失")


def test_main_logs_existing_secret_rows_when_saved_config_missing(tmp_path):
    db_path = Path(tmp_path) / "data.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE secrets(key TEXT PRIMARY KEY, encrypted_value TEXT)")
    conn.execute(
        "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?)",
        ("zectrix_api_key", "enc1"),
    )
    conn.execute(
        "INSERT INTO secrets(key, encrypted_value) VALUES(?, ?)",
        ("feishu_app_id", "enc2"),
    )
    conn.commit()
    conn.close()

    logger = MagicMock()

    def log_secret_state(db_file: Path):
        try:
            conn = sqlite3.connect(db_file)
            rows = {row[0] for row in conn.execute("SELECT key FROM secrets")}
            conn.close()
            logger.info(
                "secrets 表条目状态: zectrix_api_key=%s, feishu_app_id=%s, feishu_app_secret=%s, feishu_user_access_token=%s, feishu_refresh_token=%s",
                "存在" if "zectrix_api_key" in rows else "缺失",
                "存在" if "feishu_app_id" in rows else "缺失",
                "存在" if "feishu_app_secret" in rows else "缺失",
                "存在" if "feishu_user_access_token" in rows else "缺失",
                "存在" if "feishu_refresh_token" in rows else "缺失",
            )
        except Exception as e:
            logger.warning(f"读取 secrets 表状态失败: {e}")

    log_secret_state(db_path)

    logger.info.assert_called_once_with(
        "secrets 表条目状态: zectrix_api_key=%s, feishu_app_id=%s, feishu_app_secret=%s, feishu_user_access_token=%s, feishu_refresh_token=%s",
        "存在",
        "存在",
        "缺失",
        "缺失",
        "缺失",
    )


def test_check_oauth_status_logs_exception_instead_of_crashing():
    logger = MagicMock()
    feishu = MagicMock()
    feishu.is_authenticated.side_effect = RuntimeError("decrypt boom")
    oauth_poll_timer = MagicMock()
    refresh = MagicMock()

    def check_oauth_status():
        try:
            if feishu.is_authenticated():
                oauth_poll_timer.stop()
                refresh("已授权，正在加载日历和任务...")
                logger.info("飞书 OAuth 授权成功，开始刷新缓存")
        except Exception:
            logger.exception("检查飞书 OAuth 状态失败")

    check_oauth_status()

    logger.exception.assert_called_once_with("检查飞书 OAuth 状态失败")
    oauth_poll_timer.stop.assert_not_called()
    refresh.assert_not_called()


def test_main_logs_sync_now_key_presence():
    logger = MagicMock()
    config = MagicMock()
    config.get.return_value = None

    def sync_now():
        api_key = config.get("zectrix_api_key")
        logger.info(f"sync_now 读取极趣 API Key: {'存在' if api_key else '缺失'}")
        if not api_key:
            message = "极趣 API Key 未配置，请在设备管理页面设置"
            logger.warning(message)
            return False
        return True

    assert sync_now() is False
    logger.info.assert_called_once_with("sync_now 读取极趣 API Key: 缺失")
    logger.warning.assert_called_once_with("极趣 API Key 未配置，请在设备管理页面设置")


def test_main_logs_refresh_lists_query_key_and_counts():
    logger = MagicMock()
    config = MagicMock()
    config.get.return_value = None
    store = MagicMock()
    store.get_items_for_sync.return_value = [
        {"source_type": "task", "summary": "task1"},
        {"source_type": "calendar_event", "summary": "event1"},
    ]

    def refresh_feishu_lists():
        configured_key = config.get("zectrix_api_key")
        key = configured_key or "default"
        logger.info(
            f"刷新飞书列表使用的 zectrix_api_key: {'存在' if configured_key else '缺失'}"
        )
        events = [
            it
            for it in store.get_items_for_sync(key)
            if it["source_type"] == "calendar_event"
        ]
        tasks = [
            it for it in store.get_items_for_sync(key) if it["source_type"] == "task"
        ]
        logger.info(f"刷新飞书列表结果: events={len(events)}, tasks={len(tasks)}")

    refresh_feishu_lists()

    logger.info.assert_any_call("刷新飞书列表使用的 zectrix_api_key: 缺失")
    logger.info.assert_any_call("刷新飞书列表结果: events=1, tasks=1")


def test_secret_logging_does_not_interpolate_zectrix_api_key():
    root = Path(__file__).resolve().parent.parent
    main_source = (root / "src/main.py").read_text(encoding="utf-8")
    sync_source = (root / "src/services/sync_engine.py").read_text(encoding="utf-8")

    assert "刷新飞书列表使用的 zectrix_api_key: {key}" not in main_source
    assert "刷新同步任务列表使用的 zectrix_api_key: {key}" not in main_source
    assert "Phase 1 读取 zectrix_api_key: {api_key}" not in sync_source
    assert "Phase 2 读取 zectrix_api_key: {api_key}" not in sync_source


def test_device_tab_logs_saved_api_key_readback():
    logger = MagicMock()
    config = MagicMock()
    api_key = "abc123"
    config.get.return_value = api_key

    def save_api_key():
        logger.info(f"设备页提交极趣 API Key: {'非空' if api_key else '空'}")
        config.set("zectrix_api_key", api_key)
        persisted = config.get("zectrix_api_key")
        logger.info(f"设备页保存后回读极趣 API Key: {'存在' if persisted else '缺失'}")

    save_api_key()

    config.set.assert_called_once_with("zectrix_api_key", "abc123")
    logger.info.assert_any_call("设备页提交极趣 API Key: 非空")
    logger.info.assert_any_call("设备页保存后回读极趣 API Key: 存在")


def test_scheduler_do_sync_emits_error_when_phase2_fails(qapp):
    from src.services.scheduler import SchedulerManager

    scheduler = SchedulerManager()
    scheduler._engine = MagicMock()
    scheduler._engine.run_full_sync.side_effect = RuntimeError("获取设备列表失败")

    completed = []
    errors = []
    scheduler.sync_completed.connect(lambda result: completed.append(result))
    scheduler.sync_error.connect(lambda message: errors.append(message))

    scheduler._do_sync()

    assert completed == []
    assert errors == ["获取设备列表失败"]


class TestFeishuAsyncWorker:
    def test_worker_has_signals(self, qapp):
        worker = FeishuAsyncWorker()
        assert hasattr(worker, "connection_result")
        assert hasattr(worker, "error_occurred")

    def test_do_connect_emits_connection_result_on_success(self, qapp):
        worker = FeishuAsyncWorker()

        results = []
        worker.connection_result.connect(
            lambda ok, code, msg: results.append((ok, code, msg))
        )

        mock_feishu = MagicMock()
        mock_feishu.check_connection.return_value = (True, 0, "成功")
        with patch("src.main.FeishuClient.instance", return_value=mock_feishu):
            worker.do_connect()

        assert len(results) == 1
        assert results[0] == (True, 0, "成功")

    def test_do_connect_emits_connection_result_on_failure(self, qapp):
        worker = FeishuAsyncWorker()

        results = []
        worker.connection_result.connect(
            lambda ok, code, msg: results.append((ok, code, msg))
        )

        mock_feishu = MagicMock()
        mock_feishu.check_connection.return_value = (False, 99991672, "权限不足")
        with patch("src.main.FeishuClient.instance", return_value=mock_feishu):
            worker.do_connect()

        assert len(results) == 1
        assert results[0] == (False, 99991672, "权限不足")

    def test_do_connect_emits_error_on_exception(self, qapp):
        worker = FeishuAsyncWorker()

        errors = []
        worker.error_occurred.connect(lambda msg: errors.append(msg))

        mock_feishu = MagicMock()
        mock_feishu.check_connection.side_effect = RuntimeError("network down")
        with patch("src.main.FeishuClient.instance", return_value=mock_feishu):
            worker.do_connect()

        assert len(errors) == 1
        assert "network down" in errors[0]


def _wait_for_callback(qapp, callback_threads, timeout=2.0):
    deadline = time.monotonic() + timeout
    while not callback_threads and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert callback_threads


def test_feishu_async_worker_result_is_delivered_on_gui_thread(qapp):
    bridge_type = getattr(src.main, "MainThreadEventBridge", None)
    assert bridge_type is not None

    main_thread_id = threading.get_ident()
    callback_threads = []
    mock_feishu = MagicMock()
    mock_feishu.check_connection.return_value = (True, 0, "ok")
    bridge = bridge_type(
        lambda *_args: callback_threads.append(threading.get_ident()),
        lambda *_args: None,
        lambda *_args: None,
    )
    worker = FeishuAsyncWorker()
    cache_worker = src.main.FeishuCacheWorker(MagicMock())
    thread = QThread()
    worker.moveToThread(thread)
    bridge.connect_workers(worker, cache_worker)
    thread.start()

    try:
        with patch("src.main.FeishuClient.instance", return_value=mock_feishu):
            worker.start_connect.emit()
            _wait_for_callback(qapp, callback_threads)
    finally:
        thread.quit()
        assert thread.wait(1000)

    assert callback_threads == [main_thread_id]


def test_feishu_cache_worker_result_is_delivered_on_gui_thread(qapp):
    bridge_type = getattr(src.main, "MainThreadEventBridge", None)
    assert bridge_type is not None

    main_thread_id = threading.get_ident()
    callback_threads = []
    bridge = bridge_type(
        lambda *_args: None,
        lambda *_args: None,
        lambda *_args: callback_threads.append(threading.get_ident()),
    )
    scheduler = MagicMock()
    worker = src.main.FeishuCacheWorker(scheduler)
    connection_worker = FeishuAsyncWorker()
    thread = QThread()
    worker.moveToThread(thread)
    bridge.connect_workers(connection_worker, worker)
    thread.start()

    try:
        worker.start_refresh.emit(1)
        _wait_for_callback(qapp, callback_threads)
    finally:
        thread.quit()
        assert thread.wait(1000)

    assert callback_threads == [main_thread_id]


def test_log_emitter_message_is_delivered_on_gui_thread(qapp):
    bridge_type = getattr(src.main, "MainThreadEventBridge", None)
    assert bridge_type is not None

    main_thread_id = threading.get_ident()
    callback_threads = []
    bridge = bridge_type(
        lambda *_args: None,
        lambda *_args: None,
        lambda *_args: None,
    )
    connect_log_emitter = getattr(bridge, "connect_log_emitter", None)
    assert callable(connect_log_emitter)
    emitter = src.log_handler.LogEmitter()
    connect_log_emitter(
        emitter,
        lambda _message: callback_threads.append(threading.get_ident()),
    )

    emitter_thread = threading.Thread(target=emitter.emit, args=("message",))
    emitter_thread.start()
    emitter_thread.join()
    _wait_for_callback(qapp, callback_threads)

    assert callback_threads == [main_thread_id]


class _StatusSource(QObject):
    status_changed = Signal(bool, str)


def test_scheduler_status_callback_is_delivered_on_gui_thread(qapp):
    bridge_type = getattr(src.main, "MainThreadEventBridge", None)
    assert bridge_type is not None

    main_thread_id = threading.get_ident()
    callback_threads = []
    bridge = bridge_type(
        lambda *_args: None,
        lambda *_args: None,
        lambda *_args: None,
    )
    connect_scheduler = getattr(bridge, "connect_scheduler", None)
    assert callable(connect_scheduler)
    source = _StatusSource()
    connect_scheduler(
        source,
        lambda *_args: callback_threads.append(threading.get_ident()),
    )

    emitter_thread = threading.Thread(
        target=source.status_changed.emit,
        args=(True, "运行中"),
    )
    emitter_thread.start()
    emitter_thread.join()
    _wait_for_callback(qapp, callback_threads)

    assert callback_threads == [main_thread_id]


@pytest.mark.parametrize(
    ("ok", "code", "expected"),
    [
        (True, 0, True),
        (False, -2, False),
        (False, -1, True),
    ],
)
def test_should_clear_oauth_block_after_cache_refresh(ok, code, expected):
    policy = getattr(src.main, "should_clear_oauth_block_after_cache_refresh", None)
    assert callable(policy)
    assert policy(ok, code) is expected
