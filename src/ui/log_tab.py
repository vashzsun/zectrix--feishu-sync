from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QButtonGroup, QTextEdit
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QColor, QTextCursor, QFont
from datetime import datetime


class LogTab(QWidget):
    clear_requested = Signal()
    export_requested = Signal()

    def __init__(self):
        super().__init__()
        self._filter = "all"
        self._all_lines: list[str] = []
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(12)

        header = QLabel("同步日志")
        header.setObjectName("tabHeader")
        layout.addWidget(header)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(4)

        self.filter_all = QPushButton("全部")
        self.filter_all.setObjectName("filterButton")
        self.filter_all.setCheckable(True)
        self.filter_all.setChecked(True)

        self.filter_calendar = QPushButton("日历")
        self.filter_calendar.setObjectName("filterButton")
        self.filter_calendar.setCheckable(True)

        self.filter_task = QPushButton("任务")
        self.filter_task.setObjectName("filterButton")
        self.filter_task.setCheckable(True)

        self.filter_error = QPushButton("错误")
        self.filter_error.setObjectName("filterButton")
        self.filter_error.setCheckable(True)

        filter_row.addWidget(self.filter_all)
        filter_row.addWidget(self.filter_calendar)
        filter_row.addWidget(self.filter_task)
        filter_row.addWidget(self.filter_error)
        filter_row.addStretch()

        self.clear_btn = QPushButton("清空")
        self.clear_btn.setObjectName("secondaryButtonSmall")
        self.clear_btn.clicked.connect(self._on_clear)
        self.export_btn = QPushButton("导出")
        self.export_btn.setObjectName("secondaryButtonSmall")
        self.export_btn.clicked.connect(self.export_requested.emit)

        filter_row.addWidget(self.clear_btn)
        filter_row.addWidget(self.export_btn)
        layout.addLayout(filter_row)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setObjectName("logView")
        font = QFont("Consolas", 12)
        font.setStyleHint(QFont.StyleHint.Monospace)
        self.log_view.setFont(font)
        self.log_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.log_view)

    def _on_clear(self):
        self._all_lines.clear()
        self.log_view.clear()
        self.clear_requested.emit()

    def append_log(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        level = " · "
        if "| ERROR" in message:
            level = " ✗ "
        elif "| WARNING" in message:
            level = " ⚠ "
        elif "| SUCCESS" in message or "成功" in message:
            level = " ✓ "

        line = f"{timestamp} {level} {message}"
        self._all_lines.append(line)
        if self._should_show(message):
            self.log_view.appendPlainText(line)
            cursor = self.log_view.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.log_view.setTextCursor(cursor)

    def _should_show(self, message: str) -> bool:
        msg_lower = message.lower()
        if self._filter == "all":
            return True
        if self._filter == "calendar":
            return "日历" in message or "calendar" in msg_lower or "event" in msg_lower
        if self._filter == "task":
            return "任务" in message or "task" in msg_lower or "待办" in message
        if self._filter == "error":
            return "error" in msg_lower or "错误" in message or "失败" in message or "✗" in message
        return True

    def set_filter(self, filter_name: str):
        self._filter = filter_name
        self._refresh_view()

    def _refresh_view(self):
        self.log_view.clear()
        for line in self._all_lines:
            if self._should_show(line):
                self.log_view.appendPlainText(line)
