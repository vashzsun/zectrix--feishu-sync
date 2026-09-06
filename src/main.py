from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from src.config import SecureConfig, get_runtime_lock_path
from src.log_handler import init_log_bridge, init_secrets_masking
from src.models.database import close_db, get_connection, init_db
from src.services.autostart import AutoStartManager
from src.services.feishu_client import FeishuClient, FeishuError
from src.services.scheduler import SchedulerManager
from src.services.zectrix_client import ZectrixClient
from src.ui.main_window import MainWindow
from src.ui.tray import TrayManager
from src.utils.logger import get_logger, setup_logger


def _app_icon_path() -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return bundle_root / "src" / "ui" / "favicon.ico"


class FeishuAsyncWorker(QObject):
    connection_result = Signal(bool, int, str)
    error_occurred = Signal(str)
    start_connect = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.start_connect.connect(self.do_connect)

    def do_connect(self):
        try:
            feishu = FeishuClient.instance()
            ok, code, msg = feishu.check_connection()
            self.connection_result.emit(ok, code, msg)
        except Exception as e:
            self.error_occurred.emit(str(e))


class FeishuCacheWorker(QObject):
    refresh_result = Signal(bool, int, str)
    start_refresh = Signal(int)

    def __init__(self, scheduler, parent=None):
        super().__init__(parent)
        self._scheduler = scheduler
        self.start_refresh.connect(self.do_refresh)

    @Slot(int)
    def do_refresh(self, sync_days: int):
        try:
            self._scheduler._engine._fetch_from_feishu(sync_days=sync_days)
            self.refresh_result.emit(True, 0, "")
        except FeishuError as e:
            self.refresh_result.emit(False, e.code, e.message)
        except Exception as e:
            self.refresh_result.emit(False, -1, str(e))


def should_clear_oauth_block_after_cache_refresh(ok: bool, code: int) -> bool:
    return ok or code != -2


class MainThreadEventBridge(QObject):
    def __init__(
        self,
        on_connection_result,
        on_connection_error,
        on_cache_refresh_result,
        parent=None,
    ):
        super().__init__(parent)
        self._on_connection_result = on_connection_result
        self._on_connection_error = on_connection_error
        self._on_cache_refresh_result = on_cache_refresh_result
        self._on_log_message = None
        self._on_scheduler_status_changed = None

    @Slot(bool, int, str)
    def on_connection_result(self, ok, code, msg):
        self._on_connection_result(ok, code, msg)

    @Slot(str)
    def on_connection_error(self, error_msg):
        self._on_connection_error(error_msg)

    @Slot(bool, int, str)
    def on_cache_refresh_result(self, ok, code, msg):
        self._on_cache_refresh_result(ok, code, msg)

    @Slot(str)
    def on_log_message(self, message):
        if self._on_log_message is not None:
            self._on_log_message(message)

    @Slot(bool, str)
    def on_scheduler_status_changed(self, running, detail):
        if self._on_scheduler_status_changed is not None:
            self._on_scheduler_status_changed(running, detail)

    def connect_workers(self, worker, cache_worker):
        worker.connection_result.connect(
            self.on_connection_result,
            Qt.ConnectionType.QueuedConnection,
        )
        worker.error_occurred.connect(
            self.on_connection_error,
            Qt.ConnectionType.QueuedConnection,
        )
        cache_worker.refresh_result.connect(
            self.on_cache_refresh_result,
            Qt.ConnectionType.QueuedConnection,
        )

    def connect_log_emitter(self, log_emitter, on_log_message):
        self._on_log_message = on_log_message
        log_emitter.message_received.connect(
            self.on_log_message,
            Qt.ConnectionType.QueuedConnection,
        )

    def connect_scheduler(self, scheduler, on_status_changed):
        self._on_scheduler_status_changed = on_status_changed
        scheduler.status_changed.connect(
            self.on_scheduler_status_changed,
            Qt.ConnectionType.QueuedConnection,
        )


class SyncUiBridge(QObject):
    def __init__(
        self,
        window,
        scheduler,
        refresh_feishu_lists,
        refresh_sync_task_list,
        parent=None,
    ):
        super().__init__(parent)
        self._window = window
        self._scheduler = scheduler
        self._refresh_feishu_lists = refresh_feishu_lists
        self._refresh_sync_task_list = refresh_sync_task_list

    def _restore_status(self):
        if self._scheduler.is_oauth_blocked:
            self._window.set_sync_status(False, "飞书授权失效")
        elif not self._scheduler.is_running:
            self._window.set_sync_status(False, "已停止")
        elif self._scheduler.is_paused:
            self._window.set_sync_status(True, "已暂停")
        else:
            self._window.set_sync_status(True, "运行中")

    def _set_sync_busy(self, busy: bool):
        self._window.device_tab.set_sync_busy(busy)
        self._window.feishu_tab.set_sync_busy(busy)

    @Slot(bool, str)
    def on_status_changed(self, running: bool, detail: str = ""):
        self._window.set_sync_status(running, detail)

    @Slot()
    def on_sync_started(self):
        self._set_sync_busy(True)
        self._window.set_sync_status(True, "同步中...")

    @Slot(dict)
    def on_sync_completed(self, result: dict):
        self._window.set_device_count(result.get("devices", 0))
        self._refresh_feishu_lists()
        self._refresh_sync_task_list()
        self._set_sync_busy(False)
        self._restore_status()

    @Slot(str)
    def on_sync_error(self, error_msg: str):
        self._set_sync_busy(False)
        self._restore_status()
        if self._scheduler.is_oauth_blocked:
            self._window.feishu_tab.set_auth_invalid(
                "飞书授权已失效，自动同步已停止，请点击“重新授权”恢复同步"
            )
            if self._window.isVisible():
                QMessageBox.critical(self._window, "飞书授权失效", error_msg)
            return
        QMessageBox.critical(self._window, "同步失败", error_msg)


def _single_instance_check(_config: SecureConfig) -> QLockFile | None:
    lock_path = get_runtime_lock_path()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(lock_path))
    if not lock.lock():
        QMessageBox.critical(None, "已运行", "极趣同步已在运行中，请检查系统托盘。")
        return None
    return lock


def confirm_and_start_sync(parent, scheduler):
    result = QMessageBox.question(
        parent,
        "立即同步",
        "将同步所有已启用设备，并先从飞书拉取最新日历与任务，是否继续？",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
        QMessageBox.StandardButton.Cancel,
    )
    if result == QMessageBox.StandardButton.Yes:
        return scheduler.sync_now()
    return False


def main():
    setup_logger()
    logger = get_logger()
    oauth_block_message = "飞书授权已失效，自动同步已停止，请先重新授权"

    def _log_saved_secret_state():
        try:
            conn = sqlite3.connect(str(config.db_path))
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

    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(_app_icon_path())))
    app.setApplicationName("极趣同步")
    app.setOrganizationName("zectrix-feishu-sync")
    app.setQuitOnLastWindowClosed(False)

    config = SecureConfig.instance()
    init_db(str(config.db_path))
    logger.info(f"数据目录: {config.db_path.parent}")
    logger.info(f"数据库路径: {config.db_path}")

    lock = _single_instance_check(config)
    if lock is None:
        sys.exit(0)

    log_emitter = init_log_bridge()
    init_secrets_masking()
    scheduler = SchedulerManager()
    autostart = AutoStartManager()
    zectrix = ZectrixClient()
    feishu = FeishuClient.instance()

    worker = FeishuAsyncWorker()
    thread = QThread()
    worker.moveToThread(thread)
    thread.start()

    cache_worker = FeishuCacheWorker(scheduler)
    cache_thread = QThread()
    cache_worker.moveToThread(cache_thread)
    cache_thread.start()

    window = MainWindow()
    tray = TrayManager()
    tray.show()

    window.log_tab.filter_all.clicked.connect(lambda: window.log_tab.set_filter("all"))
    window.log_tab.filter_calendar.clicked.connect(
        lambda: window.log_tab.set_filter("calendar")
    )
    window.log_tab.filter_task.clicked.connect(
        lambda: window.log_tab.set_filter("task")
    )
    window.log_tab.filter_error.clicked.connect(
        lambda: window.log_tab.set_filter("error")
    )

    startup_sync_state = {"enabled": True, "pending": True}
    startup_window_state = {"minimized": False}

    def _apply_oauth_block(message: str, notify: bool):
        scheduler.block_oauth(oauth_block_message)
        window.feishu_tab.set_auth_invalid(
            "飞书授权已失效，自动同步已停止，请点击“重新授权”恢复同步"
        )
        tray.set_oauth_blocked(message, notify=notify)

    def _clear_oauth_block():
        scheduler.clear_oauth_block()
        tray.clear_oauth_block()

    def _load_saved_config():
        _log_saved_secret_state()
        try:
            api_key = config.get("zectrix_api_key")
            logger.info(f"加载已保存极趣 API Key: {'存在' if api_key else '缺失'}")
            if api_key:
                window.device_tab.set_api_key(api_key)

            app_id = config.get("feishu_app_id")
            logger.info(f"加载已保存飞书 App ID: {'存在' if app_id else '缺失'}")
            app_secret = config.get("feishu_app_secret")
            logger.info(
                f"加载已保存飞书 App Secret: {'存在' if app_secret else '缺失'}"
            )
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
        except Exception:
            logger.exception("加载已保存配置失败")

    def _load_devices():
        api_key = window.device_tab.get_api_key()
        if not api_key:
            return
        try:
            devices = zectrix.list_devices()
            conn = get_connection()
            for d in devices:
                existing = conn.execute(
                    "SELECT id FROM device_mappings WHERE device_id=?", (d["deviceId"],)
                ).fetchone()
                if not existing:
                    conn.execute(
                        "INSERT INTO device_mappings(device_id, device_alias, board) VALUES(?, ?, ?)",
                        (d["deviceId"], d.get("alias", ""), d.get("board", "")),
                    )
            conn.commit()
            logger.info(f"获取到 {len(devices)} 台设备")
            window.set_device_count(len(devices))
        except Exception as e:
            logger.error(f"获取设备列表失败: {e}")

    def _refresh_feishu_lists():
        try:
            from src.models.feishu_items import FeishuItemStore

            store = FeishuItemStore()
            configured_key = config.get("zectrix_api_key")
            key = configured_key or "default"
            logger.info(
                f"刷新飞书列表使用的 zectrix_api_key: {'存在' if configured_key else '缺失'}"
            )
            items = store.get_items_for_sync(key)
            events = [it for it in items if it["source_type"] == "calendar_event"]
            tasks = [it for it in items if it["source_type"] == "task"]
            window.feishu_tab.set_calendar_list(events)
            window.feishu_tab.set_task_list(tasks)
            logger.info(f"刷新飞书列表结果: events={len(events)}, tasks={len(tasks)}")
            logger.debug(
                f"feishu lists refreshed: {len(events)} events, {len(tasks)} tasks"
            )
        except Exception as e:
            logger.warning(f"refresh feishu lists failed: {e}")
            import traceback

            logger.warning(traceback.format_exc())

    def _refresh_sync_task_list():
        try:
            from src.models.feishu_items import FeishuItemStore

            store = FeishuItemStore()
            configured_key = config.get("zectrix_api_key")
            key = configured_key or "default"
            logger.info(
                f"刷新同步任务列表使用的 zectrix_api_key: {'存在' if configured_key else '缺失'}"
            )
            rows = store.list_active_items_for_ui(key)
            window.device_tab.update_task_table(rows)
            logger.info(f"刷新同步任务列表结果: rows={len(rows)}")
            logger.debug(f"sync task list refreshed: {len(rows)} rows")
        except Exception as e:
            logger.warning(f"refresh sync task list failed: {e}")

    oauth_poll_timer = QTimer(window)
    oauth_poll_timer.setInterval(2000)

    def _refresh_feishu_cache_async(message: str):
        window.feishu_tab.set_oauth_busy(True, message)
        cache_worker.start_refresh.emit(scheduler._sync_days)

    def _on_connect_result(ok: bool, code: int, msg: str):
        window.feishu_tab.set_connection_busy(False)
        logger.debug(f"飞书连接结果: ok={ok}, code={code}, msg={msg}")
        if ok:
            window.feishu_tab.set_connected(msg)
            logger.debug("飞书连接成功，开始刷新列表...")
            if feishu.is_authenticated():
                _refresh_feishu_cache_async("已连接，正在加载日历和任务...")
            else:
                window.feishu_tab.show_auth_banner()
                _refresh_feishu_lists()
                tray.notify("极趣同步", "请前往飞书配置页面完成授权登录")
                logger.info("飞书连接成功（未授权），请在飞书配置页面完成授权登录")
        else:
            if code == -2:
                _apply_oauth_block(oauth_block_message, notify=not window.isVisible())
                logger.warning(f"飞书授权失效: [{code}] {msg}")
            else:
                window.feishu_tab.set_error(code, msg)
                logger.warning(f"飞书连接失败: [{code}] {msg}")

    def _on_connect_error(error_msg: str):
        window.feishu_tab.set_connection_busy(False)
        window.feishu_tab.set_error(-1, str(error_msg))
        logger.error(f"飞书连接异常: {error_msg}")

    def _on_cache_refresh_result(ok: bool, code: int, msg: str):
        window.feishu_tab.set_oauth_busy(False)
        if should_clear_oauth_block_after_cache_refresh(ok, code):
            _clear_oauth_block()
        if ok:
            window.feishu_tab.set_oauth_authenticated()
            window.feishu_tab.hide_auth_banner()
            _refresh_feishu_lists()
            _refresh_sync_task_list()
            if startup_sync_state["enabled"] and startup_sync_state["pending"]:
                startup_sync_state["pending"] = False
                scheduler.sync_now()
                logger.info("启动后自动同步到极趣设备")
            logger.info("飞书日历与任务加载完成")
            return

        if code == -2:
            _apply_oauth_block(oauth_block_message, notify=not window.isVisible())
            logger.warning(f"飞书授权失效: [{code}] {msg}")
            return

        window.feishu_tab.set_oauth_authenticated()
        logger.warning(f"飞书缓存刷新失败: [{code}] {msg}")

    def _on_scheduler_status_changed(running: bool, detail: str):
        if detail == "飞书授权失效":
            tray.set_oauth_blocked(oauth_block_message, notify=False)
        elif running and detail == "已暂停":
            tray.set_paused(True)
        else:
            tray.set_running()

    ui_event_bridge = MainThreadEventBridge(
        _on_connect_result,
        _on_connect_error,
        _on_cache_refresh_result,
        parent=window,
    )
    ui_event_bridge.connect_workers(worker, cache_worker)
    ui_event_bridge.connect_log_emitter(log_emitter, window.log_tab.append_log)
    ui_event_bridge.connect_scheduler(scheduler, _on_scheduler_status_changed)

    def _do_async_connect():
        window.feishu_tab.set_connection_busy(True)
        worker.start_connect.emit()

    def _confirm_and_start_sync():
        if confirm_and_start_sync(window, scheduler):
            window.device_tab.set_sync_busy(True)
            window.feishu_tab.set_sync_busy(True)
            window.set_sync_status(True, "同步中...")

    window.device_tab.device_list_requested.connect(_load_devices)
    window.device_tab.sync_now_requested.connect(_confirm_and_start_sync)
    window.feishu_tab.connection_requested.connect(_do_async_connect)

    def _check_oauth_status():
        try:
            if feishu.is_authenticated():
                oauth_poll_timer.stop()
                _refresh_feishu_cache_async("已授权，正在加载日历和任务...")
                logger.info("飞书 OAuth 授权成功，开始刷新缓存")
        except Exception:
            logger.exception("检查飞书 OAuth 状态失败")

    oauth_poll_timer.timeout.connect(_check_oauth_status)

    def _start_oauth():
        try:
            window.feishu_tab.set_oauth_busy(True, "请在浏览器中完成飞书授权...")
            if feishu.is_authenticated():
                feishu.invalidate_token()
            feishu.start_oauth()
            logger.info("请在弹出的浏览器中完成飞书授权")
            oauth_poll_timer.start()
        except Exception as e:
            oauth_poll_timer.stop()
            window.feishu_tab.set_oauth_busy(False)
            window.feishu_tab.set_error(-1, str(e))
            logger.error(f"飞书 OAuth 授权失败: {e}")

    window.feishu_tab.oauth_requested.connect(_start_oauth)

    window.settings_tab.settings_changed.connect(lambda s: _apply_settings(s))
    sync_ui_bridge = SyncUiBridge(
        window, scheduler, _refresh_feishu_lists, _refresh_sync_task_list, parent=window
    )

    def _apply_settings(settings: dict):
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
        logger.info("同步设置已保存")

    scheduler.status_changed.connect(sync_ui_bridge.on_status_changed)
    scheduler.sync_started.connect(sync_ui_bridge.on_sync_started)
    scheduler.sync_completed.connect(sync_ui_bridge.on_sync_completed)
    scheduler.sync_error.connect(sync_ui_bridge.on_sync_error)

    tray.show_window.connect(window.show)
    tray.show_window.connect(lambda: window.activateWindow())
    tray.sync_now.connect(scheduler.sync_now)
    tray.pause_toggled.connect(
        lambda paused: scheduler.pause() if paused else scheduler.resume()
    )

    tray.quit_app.connect(scheduler.stop)
    tray.quit_app.connect(app.quit)

    window.window_hidden.connect(lambda: None)
    window.log_tab.export_requested.connect(lambda: _export_logs())

    def _export_logs():
        path, _ = QFileDialog.getSaveFileName(
            window,
            "导出日志",
            f"sync_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            "文本文件 (*.txt)",
        )
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(window.log_tab.log_view.toPlainText())
            logger.info(f"日志已导出到 {path}")

    app.aboutToQuit.connect(scheduler.stop)
    app.aboutToQuit.connect(close_db)
    app.aboutToQuit.connect(thread.quit)
    app.aboutToQuit.connect(cache_thread.quit)
    app.aboutToQuit.connect(lambda: lock.unlock() if lock else None)

    _load_saved_config()
    _apply_settings(window.settings_tab.get_settings())
    startup_sync_state["pending"] = startup_sync_state["enabled"]
    _refresh_sync_task_list()
    scheduler.start()

    if startup_window_state["minimized"]:
        window.hide()
        logger.info("已按设置启动后自动最小化到托盘")
    else:
        window.show()

    logger.info("极趣同步启动完成")
    QTimer.singleShot(500, _do_async_connect)
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        setup_logger()
        get_logger().exception("应用启动失败")
        raise
