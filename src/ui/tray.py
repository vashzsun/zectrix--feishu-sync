from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QSystemTrayIcon, QMenu
from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon, QAction


def _app_icon_path() -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return bundle_root / "src" / "ui" / "favicon.ico"


class TrayManager(QSystemTrayIcon):
    show_window = Signal()
    sync_now = Signal()
    pause_toggled = Signal(bool)
    quit_app = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self._paused = False
        self._oauth_blocked = False
        self._oauth_block_message = ""
        self._oauth_notified = False
        self.setIcon(QIcon(str(_app_icon_path())))
        self.setToolTip("极趣同步 · 运行中")
        self._setup_menu()
        self.activated.connect(self._on_activated)

    def _setup_menu(self):
        self._menu = QMenu()

        self._show_action = QAction("显示主窗口")
        self._show_action.triggered.connect(self.show_window.emit)
        self._menu.addAction(self._show_action)

        self._menu.addSeparator()

        self._sync_action = QAction("立即同步")
        self._sync_action.triggered.connect(self.sync_now.emit)
        self._menu.addAction(self._sync_action)

        self._pause_action = QAction("暂停同步")
        self._pause_action.setCheckable(True)
        self._pause_action.setChecked(False)
        self._pause_action.triggered.connect(self._on_pause_toggle)
        self._menu.addAction(self._pause_action)

        self._menu.addSeparator()

        self._quit_action = QAction("退出")
        self._quit_action.triggered.connect(self.quit_app.emit)
        self._menu.addAction(self._quit_action)

        self.setContextMenu(self._menu)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window.emit()

    def _on_pause_toggle(self, checked: bool):
        self._paused = checked
        self._pause_action.setText("恢复同步" if checked else "暂停同步")
        if not self._oauth_blocked:
            self.setToolTip("极趣同步 · 已暂停" if checked else "极趣同步 · 运行中")
        self.pause_toggled.emit(checked)

    def set_paused(self, paused: bool):
        self._paused = paused
        self._pause_action.setChecked(paused)
        self._pause_action.setText("恢复同步" if paused else "暂停同步")
        if not self._oauth_blocked:
            self.setToolTip("极趣同步 · 已暂停" if paused else "极趣同步 · 运行中")

    def set_running(self):
        self._oauth_blocked = False
        self._oauth_block_message = ""
        self._oauth_notified = False
        self.setToolTip("极趣同步 · 已暂停" if self._paused else "极趣同步 · 运行中")

    def set_oauth_blocked(self, message: str, notify: bool = False):
        self._oauth_blocked = True
        self._oauth_block_message = message
        self.setToolTip("极趣同步 · 飞书授权失效")
        if notify and not self._oauth_notified:
            self.notify("极趣同步", message)
            self._oauth_notified = True

    def clear_oauth_block(self):
        self.set_running()

    def notify(self, title: str, message: str):
        self.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 3000)
