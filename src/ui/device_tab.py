from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QHeaderView, QCheckBox, QComboBox
from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QPainter, QFont

from src.config import SecureConfig
from src.utils.logger import get_logger


class ToggleSwitch(QCheckBox):
    toggled_explicit = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stateChanged.connect(self.toggled_explicit.emit)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        r = h // 2

        if self.isChecked():
            p.setBrush(QColor("#15803d"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(0, 0, w, h, r, r)
            knob_x = w - h + 2
        else:
            p.setBrush(QColor("#e7e5e4"))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(0, 0, w, h, r, r)
            knob_x = 2

        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(knob_x, 2, h - 4, h - 4)
        p.end()


class DeviceTab(QWidget):
    device_list_requested = Signal()
    add_device_requested = Signal()
    sync_now_requested = Signal()

    def __init__(self):
        super().__init__()
        self._sync_busy = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        header = QLabel("同步任务")
        header.setObjectName("tabHeader")
        layout.addWidget(header)

        api_row = QHBoxLayout()
        api_row.setSpacing(8)
        api_label = QLabel("API Key")
        api_label.setObjectName("fieldLabel")
        self.api_key_input = QLineEdit()
        self.api_key_input.setPlaceholderText("输入极趣 API Key")
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setObjectName("apiKeyInput")
        self.toggle_key_btn = QPushButton("👁")
        self.toggle_key_btn.setFixedWidth(36)
        self.toggle_key_btn.setObjectName("iconButton")
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        self.fetch_devices_btn = QPushButton("获取设备")
        self.fetch_devices_btn.setObjectName("primaryButton")
        self.fetch_devices_btn.clicked.connect(self._on_fetch_devices)

        api_row.addWidget(api_label)
        api_row.addWidget(self.api_key_input)
        api_row.addWidget(self.toggle_key_btn)
        api_row.addWidget(self.fetch_devices_btn)
        api_row.addStretch()
        layout.addLayout(api_row)

        task_header = QHBoxLayout()
        task_label = QLabel("同步任务")
        task_label.setObjectName("sectionLabel")
        self.task_count_label = QLabel("")
        self.task_count_label.setObjectName("captionLabel")
        task_header.addWidget(task_label)
        task_header.addStretch()
        task_header.addWidget(self.task_count_label)
        layout.addLayout(task_header)

        self.task_table = QTableWidget()
        self.task_table.setColumnCount(6)
        self.task_table.setHorizontalHeaderLabels(["状态", "标题", "类型", "时间", "上次同步", "同步说明"])
        self.task_table.setObjectName("deviceTable")
        self.task_table.horizontalHeader().setStretchLastSection(True)
        self.task_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.task_table.verticalHeader().setVisible(False)
        self.task_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.task_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.task_table.setAlternatingRowColors(True)
        layout.addWidget(self.task_table)

        bottom_row = QHBoxLayout()
        self.sync_now_btn = QPushButton("立即同步")
        self.sync_now_btn.setObjectName("primaryButton")
        self.sync_now_btn.clicked.connect(self.sync_now_requested.emit)
        bottom_row.addWidget(self.sync_now_btn)
        bottom_row.addStretch()
        layout.addLayout(bottom_row)

    def _toggle_key_visibility(self):
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_key_btn.setText("🙈")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_key_btn.setText("👁")

    def _on_fetch_devices(self):
        api_key = self.api_key_input.text().strip()
        if not api_key:
            return
        logger = get_logger()
        logger.info(f"设备页提交极趣 API Key: {'非空' if api_key else '空'}")
        config = SecureConfig.instance()
        config.set("zectrix_api_key", api_key)
        persisted = config.get("zectrix_api_key")
        logger.info(f"设备页保存后回读极趣 API Key: {'存在' if persisted else '缺失'}")
        self.device_list_requested.emit()

    def set_api_key(self, key: str):
        self.api_key_input.setText(key)

    @staticmethod
    def _format_last_synced(value: str) -> str:
        if not value:
            return "未同步"
        if len(value) >= 19 and value[4] == "-":
            return value[5:19]
        return value

    def update_task_table(self, rows: list[dict]):
        self.task_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            status_item = QTableWidgetItem(row["status_text"])
            status_item.setForeground(QColor(row["status_color"]))
            self.task_table.setItem(i, 0, status_item)
            self.task_table.setItem(i, 1, QTableWidgetItem(row["summary"]))
            self.task_table.setItem(i, 2, QTableWidgetItem(row["source_type_text"]))
            self.task_table.setItem(i, 3, QTableWidgetItem(row["time_text"]))
            self.task_table.setItem(i, 4, QTableWidgetItem(self._format_last_synced(row.get("last_synced_at", ""))))
            self.task_table.setItem(i, 5, QTableWidgetItem(row["note_text"]))

        self.task_count_label.setText(f"共 {len(rows)} 条任务" if rows else "当前没有待同步任务")

    def get_api_key(self) -> str:
        return self.api_key_input.text().strip()

    def set_sync_busy(self, busy: bool):
        self._sync_busy = busy
        self.sync_now_btn.setEnabled(not busy)
        self.fetch_devices_btn.setEnabled(not busy)
        self.sync_now_btn.setText("同步中..." if busy else "立即同步")
