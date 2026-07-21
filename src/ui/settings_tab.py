from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class SettingsTab(QWidget):
    settings_changed = Signal(dict)

    def __init__(self):
        super().__init__()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(20)

        header = QLabel("同步设置")
        header.setObjectName("tabHeader")
        layout.addWidget(header)

        freq_row = QHBoxLayout()
        freq_row.setSpacing(8)
        freq_label = QLabel("自动同步间隔")
        freq_label.setObjectName("fieldLabel")
        self.interval_combo = QComboBox()
        self.interval_combo.addItem("1 分钟", 1)
        self.interval_combo.addItem("10 分钟", 10)
        self.interval_combo.addItem("1 小时", 60)
        self.interval_combo.addItem("不同步", 0)
        self.interval_combo.setCurrentIndex(1)
        self.interval_combo.setFixedWidth(110)
        freq_row.addWidget(freq_label)
        freq_row.addWidget(self.interval_combo)
        freq_row.addStretch()
        layout.addLayout(freq_row)

        days_row = QHBoxLayout()
        days_row.setSpacing(8)
        days_label = QLabel("拉取日历范围")
        days_label.setObjectName("fieldLabel")
        self.days_combo = QComboBox()
        self.days_combo.addItem("1 天", 1)
        self.days_combo.addItem("3 天", 3)
        self.days_combo.addItem("7 天", 7)
        self.days_combo.addItem("所有", 0)
        self.days_combo.setCurrentIndex(1)
        self.days_combo.setFixedWidth(110)
        days_row.addWidget(days_label)
        days_row.addWidget(self.days_combo)
        days_row.addStretch()
        layout.addLayout(days_row)

        cleanup_row = QHBoxLayout()
        cleanup_row.setSpacing(8)
        cleanup_label = QLabel("删除未关联极趣待办")
        cleanup_label.setObjectName("fieldLabel")
        self.delete_unlinked_todos_checkbox = QCheckBox()
        self.delete_unlinked_todos_checkbox.setChecked(True)
        cleanup_row.addWidget(cleanup_label)
        cleanup_row.addWidget(self.delete_unlinked_todos_checkbox)
        cleanup_row.addStretch()
        layout.addLayout(cleanup_row)

        startup_row = QHBoxLayout()
        startup_row.setSpacing(8)
        startup_label = QLabel("启动后自动同步到极趣设备")
        startup_label.setObjectName("fieldLabel")
        self.startup_auto_sync_checkbox = QCheckBox()
        self.startup_auto_sync_checkbox.setChecked(True)
        startup_row.addWidget(startup_label)
        startup_row.addWidget(self.startup_auto_sync_checkbox)
        startup_row.addStretch()
        layout.addLayout(startup_row)

        minimize_row = QHBoxLayout()
        minimize_row.setSpacing(8)
        minimize_label = QLabel("启动后隐藏到系统托盘")
        minimize_label.setObjectName("fieldLabel")
        self.startup_minimized_checkbox = QCheckBox()
        self.startup_minimized_checkbox.setChecked(False)
        minimize_row.addWidget(minimize_label)
        minimize_row.addWidget(self.startup_minimized_checkbox)
        minimize_row.addStretch()
        layout.addLayout(minimize_row)

        launch_row = QHBoxLayout()
        launch_row.setSpacing(8)
        launch_label = QLabel("开机自启动")
        launch_label.setObjectName("fieldLabel")
        self.launch_at_login_checkbox = QCheckBox()
        self.launch_at_login_checkbox.setChecked(False)
        launch_row.addWidget(launch_label)
        launch_row.addWidget(self.launch_at_login_checkbox)
        launch_row.addStretch()
        layout.addLayout(launch_row)

        layout.addStretch()

        btn_row = QHBoxLayout()
        self.reset_btn = QPushButton("重置默认")
        self.reset_btn.setObjectName("secondaryButton")
        self.reset_btn.clicked.connect(self._reset_defaults)
        self.save_btn = QPushButton("保存设置")
        self.save_btn.setObjectName("primaryButton")
        self.save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(self.reset_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

    def _reset_defaults(self):
        self.interval_combo.setCurrentIndex(1)
        self.days_combo.setCurrentIndex(1)
        self.delete_unlinked_todos_checkbox.setChecked(True)
        self.startup_auto_sync_checkbox.setChecked(True)
        self.startup_minimized_checkbox.setChecked(False)
        self.launch_at_login_checkbox.setChecked(False)

    def _save_settings(self):
        self.settings_changed.emit(self.get_settings())

    def get_settings(self) -> dict:
        return {
            "interval_minutes": self.interval_combo.currentData(),
            "sync_days": self.days_combo.currentData(),
            "delete_unlinked_todos": self.delete_unlinked_todos_checkbox.isChecked(),
            "startup_auto_sync": self.startup_auto_sync_checkbox.isChecked(),
            "startup_minimized": self.startup_minimized_checkbox.isChecked(),
            "launch_at_login": self.launch_at_login_checkbox.isChecked(),
        }

    def set_settings(self, settings: dict):
        if "interval_minutes" in settings:
            idx = self.interval_combo.findData(settings["interval_minutes"])
            if idx >= 0:
                self.interval_combo.setCurrentIndex(idx)
        if "sync_days" in settings:
            idx = self.days_combo.findData(settings["sync_days"])
            if idx >= 0:
                self.days_combo.setCurrentIndex(idx)
        if "delete_unlinked_todos" in settings:
            self.delete_unlinked_todos_checkbox.setChecked(
                settings["delete_unlinked_todos"]
            )
        if "startup_auto_sync" in settings:
            self.startup_auto_sync_checkbox.setChecked(settings["startup_auto_sync"])
        if "startup_minimized" in settings:
            self.startup_minimized_checkbox.setChecked(settings["startup_minimized"])
        if "launch_at_login" in settings:
            self.launch_at_login_checkbox.setChecked(settings["launch_at_login"])
