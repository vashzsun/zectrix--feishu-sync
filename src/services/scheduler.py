from __future__ import annotations

import threading
from contextlib import suppress

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from PySide6.QtCore import QObject, Signal

from src.config import SecureConfig
from src.services.feishu_client import FeishuError
from src.services.sync_engine import SyncEngine
from src.utils.logger import get_logger


class SchedulerManager(QObject):
    sync_started = Signal()
    sync_completed = Signal(dict)
    sync_error = Signal(str)
    status_changed = Signal(bool, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scheduler = BackgroundScheduler()
        self._engine = SyncEngine()
        self._logger = get_logger()
        self._running = False
        self._paused = False
        self._interval = 15
        self._sync_days = 3
        self._sync_lock = threading.Lock()
        self._oauth_blocked = False
        self._oauth_block_message = ""

    def block_oauth(self, message: str):
        self._oauth_blocked = True
        self._oauth_block_message = message
        self._logger.warning(message)
        self.status_changed.emit(False, "飞书授权失效")

    def clear_oauth_block(self):
        self._oauth_blocked = False
        self._oauth_block_message = ""
        if not self._running or self._interval <= 0:
            self.status_changed.emit(False, "已停止")
        elif self._paused:
            self.status_changed.emit(True, "已暂停")
        else:
            self.status_changed.emit(True, "运行中")

    def configure(self, interval_minutes: int, sync_days: int):
        self._interval = interval_minutes
        self._sync_days = sync_days

    def start(self):
        if self._running:
            return
        if self._interval > 0:
            self._scheduler.add_job(
                self._do_sync,
                IntervalTrigger(minutes=self._interval),
                id="sync_job",
                name="sync_job",
                replace_existing=True,
            )
        self._scheduler.start()
        self._running = True
        self._paused = False
        if self._interval > 0:
            self._logger.info(f"调度器已启动，间隔 {self._interval} 分钟")
            self.status_changed.emit(True, "运行中")
        else:
            self._logger.info("调度器已启动，自动同步已关闭")
            self.status_changed.emit(False, "已停止")

    def stop(self):
        with suppress(Exception):
            self._scheduler.shutdown(wait=False)
        self._running = False
        self._paused = False
        self._logger.info("调度器已停止")
        self.status_changed.emit(False, "已停止")

    def pause(self):
        if not self._running or self._paused:
            return
        self._scheduler.pause_job("sync_job")
        self._paused = True
        self._logger.info("调度器已暂停")
        self.status_changed.emit(True, "已暂停")

    def resume(self):
        if not self._running or not self._paused:
            return
        self._scheduler.resume_job("sync_job")
        self._paused = False
        self._logger.info("调度器已恢复")
        self.status_changed.emit(True, "运行中")

    def sync_now(self):
        if self._oauth_blocked:
            message = (
                self._oauth_block_message
                or "飞书授权已失效，自动同步已停止，请先重新授权"
            )
            self._logger.warning(message)
            self.sync_error.emit(message)
            return False
        api_key = SecureConfig.instance().get("zectrix_api_key")
        self._logger.info(f"sync_now 读取极趣 API Key: {'存在' if api_key else '缺失'}")
        if not api_key:
            message = "极趣 API Key 未配置，请在设备管理页面设置"
            self._logger.warning(message)
            self.sync_error.emit(message)
            return False

        self._logger.info("手动触发同步")
        if self._running:
            self._scheduler.add_job(
                self._do_sync,
                trigger="date",
                id="manual_sync_job",
                replace_existing=True,
            )
            return True

        threading.Thread(target=self._do_sync, daemon=True).start()
        return True

    def update_interval(self, minutes: int):
        self._interval = minutes
        if not self._running:
            return
        if minutes > 0:
            self._scheduler.add_job(
                self._do_sync,
                IntervalTrigger(minutes=minutes),
                id="sync_job",
                name="sync_job",
                replace_existing=True,
            )
            self._paused = False
            self._logger.info(f"同步间隔已更新为 {minutes} 分钟")
            self.status_changed.emit(True, "运行中")
            return
        with suppress(Exception):
            self._scheduler.remove_job("sync_job")
        self._paused = False
        self._logger.info("自动同步已关闭")
        self.status_changed.emit(False, "已停止")

    def update_sync_days(self, days: int):
        self._sync_days = days

    def update_delete_unlinked_todos(self, enabled: bool):
        self._engine.set_delete_unlinked_todos(enabled)

    def _do_sync(self):
        if not self._sync_lock.acquire(blocking=False):
            self._logger.info("已有同步任务在执行，忽略本次请求")
            return

        try:
            if self._oauth_blocked:
                self._logger.info("飞书 OAuth 已阻断，跳过本次同步")
                return
            self.sync_started.emit()
            result = self._engine.run_full_sync(
                sync_days=self._sync_days,
            )
            self.sync_completed.emit(result)
        except FeishuError as e:
            if e.code == -2:
                message = "飞书授权已失效，自动同步已停止，请先重新授权"
                self.block_oauth(message)
                self.sync_error.emit(message)
            else:
                self._logger.error(f"同步异常: {e}")
                self.sync_error.emit(str(e))
        except Exception as e:
            self._logger.error(f"同步异常: {e}")
            self.sync_error.emit(str(e))
        finally:
            self._sync_lock.release()

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def is_paused(self) -> bool:
        return self._paused

    @property
    def is_oauth_blocked(self) -> bool:
        return self._oauth_blocked

    @property
    def oauth_block_message(self) -> str:
        return self._oauth_block_message
