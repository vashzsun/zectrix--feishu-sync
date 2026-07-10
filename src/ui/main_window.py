from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QMainWindow, QTabWidget, QStatusBar, QLabel, QWidget, QVBoxLayout
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QFont

from src.ui.device_tab import DeviceTab
from src.ui.feishu_tab import FeishuTab
from src.ui.settings_tab import SettingsTab
from src.ui.log_tab import LogTab


_STYLESHEET = """
/* Global */
QMainWindow {
    background: #faf9f8;
}

/* Tab Header */
QLabel#tabHeader {
    font-size: 20px;
    font-weight: 600;
    color: #1b1a19;
    padding: 0;
    margin: 0;
}

/* Section Label */
QLabel#sectionLabel {
    font-size: 15px;
    font-weight: 600;
    color: #1b1a19;
}

/* Field Label */
QLabel#fieldLabel {
    font-size: 13px;
    color: #1b1a19;
}

/* Caption Label */
QLabel#captionLabel {
    font-size: 11px;
    color: #a8a29e;
}

/* Status Label */
QLabel#statusLabel {
    font-size: 13px;
}

/* Tab Bar */
QTabBar::tab {
    padding: 10px 24px;
    border: none;
    border-bottom: 2px solid transparent;
    color: #706b67;
    font-size: 13px;
    font-weight: 400;
    background: transparent;
}
QTabBar::tab:selected {
    color: #1b1a19;
    font-weight: 600;
    border-bottom: 2px solid #c2410c;
}
QTabBar::tab:hover:!selected {
    color: #1b1a19;
}
QTabWidget::pane {
    border: none;
    background: #ffffff;
    border-radius: 8px;
}

/* Primary Button */
QPushButton#primaryButton {
    background: #c2410c;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 8px 18px;
    font-size: 13px;
    font-weight: 500;
}
QPushButton#primaryButton:hover {
    background: #9a3412;
}
QPushButton#primaryButton:pressed {
    background: #7c2d12;
}
QPushButton#primaryButton:disabled {
    background: #e7e5e4;
    color: #a8a29e;
}

/* Secondary Button */
QPushButton#secondaryButton {
    background: #ffffff;
    color: #1b1a19;
    border: 1px solid #e7e5e4;
    border-radius: 6px;
    padding: 8px 18px;
    font-size: 13px;
    font-weight: 400;
}
QPushButton#secondaryButton:hover {
    background: #faf9f8;
}
QPushButton#secondaryButton:pressed {
    background: #f5f5f4;
}

/* Secondary Button Small */
QPushButton#secondaryButtonSmall {
    background: #ffffff;
    color: #706b67;
    border: 1px solid #e7e5e4;
    border-radius: 5px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 400;
}
QPushButton#secondaryButtonSmall:hover {
    background: #faf9f8;
    color: #1b1a19;
}

/* Icon Button */
QPushButton#iconButton {
    background: transparent;
    color: #706b67;
    border: 1px solid #e7e5e4;
    border-radius: 6px;
    padding: 4px;
    font-size: 14px;
}
QPushButton#iconButton:hover {
    background: #faf9f8;
    color: #1b1a19;
}

/* Filter Buttons */
QPushButton#filterButton {
    background: transparent;
    color: #706b67;
    border: 1px solid #e7e5e4;
    border-radius: 5px;
    padding: 4px 14px;
    font-size: 12px;
    font-weight: 400;
}
QPushButton#filterButton:hover {
    color: #1b1a19;
    border-color: #b8b4b0;
}
QPushButton#filterButton:checked {
    background: #fff7ed;
    color: #c2410c;
    border-color: #c2410c;
    font-weight: 500;
}

/* Input Fields */
QLineEdit, QSpinBox {
    border: 1px solid #e7e5e4;
    border-radius: 6px;
    padding: 8px 12px;
    background: #ffffff;
    color: #1b1a19;
    font-size: 13px;
}
QLineEdit:focus, QSpinBox:focus {
    border-color: #c2410c;
}
QLineEdit:disabled, QSpinBox:disabled {
    background: #f5f5f4;
    color: #a8a29e;
}
QLineEdit#apiKeyInput {
    font-family: "Consolas", monospace;
}

/* Template Editor */
QPlainTextEdit#templateEditor {
    border: 1px solid #e7e5e4;
    border-radius: 6px;
    padding: 12px;
    background: #faf9f8;
    color: #1b1a19;
    font-size: 13px;
    font-family: "Consolas", monospace;
}
QPlainTextEdit#templateEditor:focus {
    border-color: #c2410c;
}

/* Table */
QTableWidget#deviceTable {
    border: 1px solid #e7e5e4;
    border-radius: 8px;
    background: #ffffff;
    gridline-color: #f5f5f4;
    font-size: 13px;
}
QTableWidget#deviceTable::item {
    padding: 8px 12px;
}
QTableWidget#deviceTable::item:selected {
    background: #fff7ed;
    color: #1b1a19;
}
QHeaderView::section {
    background: transparent;
    border: none;
    border-bottom: 1px solid #e7e5e4;
    padding: 10px 12px;
    color: #706b67;
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
}

/* Log View */
QPlainTextEdit#logView {
    border: 1px solid #e7e5e4;
    border-radius: 8px;
    padding: 12px;
    background: #ffffff;
    color: #1b1a19;
    font-size: 12px;
    font-family: "Consolas", "SF Mono", monospace;
    line-height: 1.4;
}

/* Source List */
QListWidget#sourceList {
    border: 1px solid #e7e5e4;
    border-radius: 6px;
    background: #ffffff;
    font-size: 13px;
    padding: 4px;
}
QListWidget#sourceList::item {
    padding: 6px 8px;
    border-radius: 4px;
}
QListWidget#sourceList::item:hover {
    background: #faf9f8;
}
QListWidget#sourceList::item:selected {
    background: #fff7ed;
    color: #1b1a19;
}

/* Checkbox for select all */
QCheckBox#selectAllCheckbox {
    font-size: 12px;
    color: #706b67;
    spacing: 6px;
}

/* Status Bar */
QStatusBar {
    background: #ffffff;
    border-top: 1px solid #e7e5e4;
    padding: 4px 12px;
    font-size: 12px;
    color: #706b67;
}

/* Scrollbar */
QScrollBar:vertical {
    width: 8px;
    background: transparent;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #d6d3d1;
    border-radius: 4px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover {
    background: #b8b4b0;
}
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    height: 8px;
    background: transparent;
}
QScrollBar::handle:horizontal {
    background: #d6d3d1;
    border-radius: 4px;
    min-width: 30px;
}
QScrollBar::handle:horizontal:hover {
    background: #b8b4b0;
}
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    width: 0;
}
"""


def _app_icon_path() -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent.parent))
    return bundle_root / "src" / "ui" / "favicon.ico"


class MainWindow(QMainWindow):
    window_hidden = Signal()
    window_shown = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("极趣同步")
        self.setWindowIcon(QIcon(str(_app_icon_path())))
        self.resize(860, 680)
        self.setMinimumSize(760, 560)
        self.setStyleSheet(_STYLESHEET)

        font = self.font()
        font.setFamilies(["Segoe UI", "SF Pro Text", "Noto Sans SC", "sans-serif"])
        self.setFont(font)

        self._setup_tabs()
        self._setup_statusbar()

    def _setup_tabs(self):
        self.tab_widget = QTabWidget()
        self.setCentralWidget(self.tab_widget)

        self.device_tab = DeviceTab()
        self.feishu_tab = FeishuTab()
        self.settings_tab = SettingsTab()
        self.log_tab = LogTab()

        self.tab_widget.addTab(self.device_tab, "设备管理")
        self.tab_widget.addTab(self.feishu_tab, "飞书配置")
        self.tab_widget.addTab(self.settings_tab, "同步设置")
        self.tab_widget.addTab(self.log_tab, "日志")

    def _setup_statusbar(self):
        self.statusbar = QStatusBar()
        self.setStatusBar(self.statusbar)
        self.status_label = QLabel("● 等待配置")
        self.statusbar.addWidget(self.status_label)
        self.sync_count_label = QLabel("")
        self.statusbar.addPermanentWidget(self.sync_count_label)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.window_hidden.emit()

    def showEvent(self, event):
        super().showEvent(event)
        self.window_shown.emit()

    def set_sync_status(self, running: bool, detail: str = ""):
        if detail == "飞书授权失效":
            self.status_label.setText("🔴 同步已阻断 · 飞书授权失效")
        elif running:
            self.status_label.setText(f"🟢 同步运行中{' · ' + detail if detail else ''}")
        else:
            self.status_label.setText(f"🟡 同步已暂停{' · ' + detail if detail else ''}")

    def set_device_count(self, count: int):
        if count > 0:
            self.sync_count_label.setText(f"{count} 台设备")
