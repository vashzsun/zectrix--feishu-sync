from __future__ import annotations

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QCheckBox, QListWidget, QListWidgetItem
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor

from src.config import SecureConfig


class FeishuTab(QWidget):
    connection_requested = Signal()
    oauth_requested = Signal()

    def __init__(self):
        super().__init__()
        self._connected = False
        self._oauth_authenticated = False
        self._connection_busy = False
        self._oauth_busy = False
        self._sync_busy = False
        self._oauth_requires_reauth = False
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(16)

        header = QLabel("飞书配置")
        header.setObjectName("tabHeader")
        layout.addWidget(header)

        creds_group = QWidget()
        creds_group.setObjectName("formGroup")
        creds_layout = QVBoxLayout(creds_group)
        creds_layout.setContentsMargins(0, 0, 0, 0)
        creds_layout.setSpacing(10)

        creds_label = QLabel("飞书应用凭证")
        creds_label.setObjectName("sectionLabel")
        creds_layout.addWidget(creds_label)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        app_id_label = QLabel("App ID")
        app_id_label.setObjectName("fieldLabel")
        app_id_label.setFixedWidth(70)
        self.app_id_input = QLineEdit()
        self.app_id_input.setPlaceholderText("cli_a7d8f...")
        row1.addWidget(app_id_label)
        row1.addWidget(self.app_id_input)
        creds_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        secret_label = QLabel("App Secret")
        secret_label.setObjectName("fieldLabel")
        secret_label.setFixedWidth(70)
        self.app_secret_input = QLineEdit()
        self.app_secret_input.setPlaceholderText("飞书应用密钥")
        self.app_secret_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.toggle_secret_btn = QPushButton("👁")
        self.toggle_secret_btn.setFixedWidth(36)
        self.toggle_secret_btn.setObjectName("iconButton")
        self.toggle_secret_btn.clicked.connect(self._toggle_secret)
        row2.addWidget(secret_label)
        row2.addWidget(self.app_secret_input)
        row2.addWidget(self.toggle_secret_btn)
        creds_layout.addLayout(row2)

        btn_row = QHBoxLayout()
        self.connect_btn = QPushButton("连接飞书")
        self.connect_btn.setObjectName("primaryButton")
        self.connect_btn.clicked.connect(self._on_connect)
        self.status_label = QLabel("")
        self.status_label.setObjectName("statusLabel")
        btn_row.addWidget(self.connect_btn)
        btn_row.addWidget(self.status_label)
        btn_row.addStretch()
        creds_layout.addLayout(btn_row)

        self.oauth_btn = QPushButton("授权登录")
        self.oauth_btn.setObjectName("secondaryButton")
        self.oauth_btn.setVisible(False)
        self.oauth_btn.clicked.connect(self.oauth_requested.emit)
        creds_layout.addWidget(self.oauth_btn)

        layout.addWidget(creds_group)

        self.auth_banner = QLabel('⚠ 尚未获得用户授权，请点击"授权登录"按钮以同步个人日历和任务')
        self.auth_banner.setObjectName("authBanner")
        self.auth_banner.setWordWrap(True)
        self.auth_banner.setVisible(False)
        style = "background: #fff7ed; color: #c2410c; border: 1px solid #fed7aa; border-radius: 6px; padding: 10px 14px; font-size: 13px;"
        self.auth_banner.setStyleSheet(style)
        layout.addWidget(self.auth_banner)

        layout.addSpacing(8)

        self.calendar_select_all = QCheckBox("全选")
        self.calendar_select_all.setObjectName("selectAllCheckbox")
        self.calendar_select_all.stateChanged.connect(self._toggle_all_calendars)
        self.calendar_list = QListWidget()
        self.calendar_list.setObjectName("sourceList")
        self.calendar_list.setMaximumHeight(150)
        layout.addWidget(QLabel("日历列表"))
        layout.addWidget(self.calendar_select_all)
        layout.addWidget(self.calendar_list)

        layout.addSpacing(8)

        self.task_select_all = QCheckBox("全选")
        self.task_select_all.setObjectName("selectAllCheckbox")
        self.task_select_all.stateChanged.connect(self._toggle_all_tasks)
        self.task_list_widget = QListWidget()
        self.task_list_widget.setObjectName("sourceList")
        self.task_list_widget.setMaximumHeight(150)
        layout.addWidget(QLabel("任务列表"))
        layout.addWidget(self.task_select_all)
        layout.addWidget(self.task_list_widget)

        layout.addStretch()

    def _toggle_secret(self):
        if self.app_secret_input.echoMode() == QLineEdit.EchoMode.Password:
            self.app_secret_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.toggle_secret_btn.setText("🙈")
        else:
            self.app_secret_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.toggle_secret_btn.setText("👁")

    def _on_connect(self):
        app_id = self.app_id_input.text().strip()
        app_secret = self.app_secret_input.text().strip()
        if not app_id or not app_secret:
            self.status_label.setText("请输入完整的凭证信息")
            self.status_label.setStyleSheet("color: #b91c1c;")
            return
        config = SecureConfig.instance()
        config.set("feishu_app_id", app_id)
        config.set("feishu_app_secret", app_secret)
        self.connection_requested.emit()

    def set_connected(self, enterprise_name: str):
        self._connected = True
        self._oauth_requires_reauth = False
        self.status_label.setText(f"✓ 已连接 · {enterprise_name}")
        self.status_label.setStyleSheet("color: #15803d;")
        self.app_id_input.setReadOnly(True)
        self.app_secret_input.setReadOnly(True)
        self.oauth_btn.setVisible(True)
        self._apply_action_state()

    def set_disconnected(self):
        self._connected = False
        self._oauth_authenticated = False
        self._oauth_requires_reauth = False
        self.status_label.setText("未连接")
        self.status_label.setStyleSheet("color: #a8a29e;")
        self.app_id_input.setReadOnly(False)
        self.app_secret_input.setReadOnly(False)
        self.oauth_btn.setVisible(False)
        self.auth_banner.setVisible(False)
        self._apply_action_state()

    def set_oauth_authenticated(self):
        self._oauth_authenticated = True
        self._oauth_requires_reauth = False
        self.oauth_btn.setStyleSheet("")
        self.status_label.setText("✓ 已连接 · 已授权")
        self.status_label.setStyleSheet("color: #15803d;")
        self.auth_banner.setVisible(False)
        self._apply_action_state()

    def set_auth_invalid(self, message: str = "授权失效，需要重新授权"):
        self._oauth_authenticated = False
        self._oauth_requires_reauth = True
        self._connected = True
        self.status_label.setWordWrap(True)
        self.status_label.setText(message)
        self.status_label.setStyleSheet("color: #b91c1c;")
        self.oauth_btn.setVisible(True)
        self.auth_banner.setText(message)
        self.auth_banner.setVisible(True)
        self._apply_action_state()

    def set_error(self, code: int, message: str):
        self._connected = False
        self._oauth_authenticated = False
        self._oauth_requires_reauth = False
        self.status_label.setWordWrap(True)
        self.status_label.setText(f"✗ 错误 {code}\n{message}")
        self.status_label.setStyleSheet("color: #b91c1c;")
        self.app_id_input.setReadOnly(False)
        self.app_secret_input.setReadOnly(False)
        self.oauth_btn.setVisible(False)
        self.auth_banner.setVisible(False)
        self._apply_action_state()

    def show_auth_banner(self):
        self.auth_banner.setVisible(True)

    def hide_auth_banner(self):
        self.auth_banner.setVisible(False)

    def set_connection_busy(self, busy: bool, message: str = "正在连接飞书..."):
        self._connection_busy = busy
        if busy:
            self.status_label.setText(message)
            self.status_label.setStyleSheet("color: #c2410c;")
        self._apply_action_state()

    def set_oauth_busy(self, busy: bool, message: str = "请在浏览器中完成飞书授权..."):
        self._oauth_busy = busy
        if busy:
            self.oauth_btn.setVisible(True)
            self.status_label.setText(message)
            self.status_label.setStyleSheet("color: #c2410c;")
        self._apply_action_state()

    def set_sync_busy(self, busy: bool):
        self._sync_busy = busy
        self._apply_action_state()

    def set_calendar_list(self, items: list[dict]):
        self.calendar_list.clear()
        for item in items:
            start = item.get("start_time", "")
            end = item.get("end_time", "")
            time_range = self._format_event_time_range(start, end)
            summary = item.get("summary", "")
            display = f"{time_range}  {summary}" if time_range else summary
            list_item = QListWidgetItem(display)
            list_item.setCheckState(Qt.CheckState.Unchecked)
            list_item.setData(Qt.ItemDataRole.UserRole, item.get("event_id", item.get("calendar_id", item.get("id", ""))))
            self.calendar_list.addItem(list_item)

    def set_task_list(self, items: list[dict]):
        self.task_list_widget.clear()
        for item in items:
            summary = item.get("summary", item.get("name", ""))
            due = item.get("due_date", "")
            if due:
                display = f"{summary}  ({due})"
            else:
                display = summary
            list_item = QListWidgetItem(display)
            list_item.setCheckState(Qt.CheckState.Unchecked)
            list_item.setData(Qt.ItemDataRole.UserRole, item.get("task_id", item.get("tasklist_id", item.get("id", ""))))
            self.task_list_widget.addItem(list_item)

    def _toggle_all_calendars(self, state):
        check_state = Qt.CheckState.Checked if state else Qt.CheckState.Unchecked
        for i in range(self.calendar_list.count()):
            self.calendar_list.item(i).setCheckState(check_state)

    def _toggle_all_tasks(self, state):
        check_state = Qt.CheckState.Checked if state else Qt.CheckState.Unchecked
        for i in range(self.task_list_widget.count()):
            self.task_list_widget.item(i).setCheckState(check_state)

    @staticmethod
    def _format_event_time_range(start_time: str, end_time: str) -> str:
        """Format start~end into a readable time range string."""
        s_date, s_time = FeishuTab._split_datetime(start_time)
        e_date, e_time = FeishuTab._split_datetime(end_time)

        if not s_date:
            return ""

        if not e_date or s_date == e_date:
            # Same day
            if s_time and e_time:
                return f"{s_date[5:]} {s_time}~{e_time}"
            elif s_time:
                return f"{s_date[5:]} {s_time}"
            elif e_time:
                return f"{s_date[5:]} ~{e_time}"
            else:
                return s_date[5:]
        else:
            # Multi-day
            s_part = f"{s_date[5:]} {s_time}" if s_time else s_date[5:]
            e_part = f"{e_date[5:]} {e_time}" if e_time else e_date[5:]
            return f"{s_part} ~ {e_part}"

    @staticmethod
    def _split_datetime(raw: str) -> tuple:
        """Split a start_time/end_time value into (date_str, time_str).
        Returns ("", "") if the input is empty or unparseable.
        """
        if not raw:
            return ("", "")
        if raw.isdigit() and len(raw) >= 10:
            try:
                ts = int(raw)
                if ts > 1000000000:
                    from datetime import datetime
                    dt = datetime.fromtimestamp(ts)
                    return (dt.strftime("%Y-%m-%d"), dt.strftime("%H:%M"))
            except (ValueError, OSError):
                pass
        # Already a date string, possibly with time
        if len(raw) >= 10:
            date = raw[:10]
            time = raw[11:16] if len(raw) >= 16 else ""
            return (date, time)
        return (raw, "")

    def _apply_action_state(self):
        self.connect_btn.setText("连接中..." if self._connection_busy else ("重新连接" if self._connected else "连接飞书"))
        oauth_visible = not self.oauth_btn.isHidden()
        oauth_text = "重新授权" if (self._oauth_authenticated or self._oauth_requires_reauth) else "授权登录"
        if oauth_visible:
            self.oauth_btn.setText("处理中..." if self._oauth_busy else oauth_text)
        can_interact = not (self._connection_busy or self._oauth_busy or self._sync_busy)
        self.connect_btn.setEnabled(can_interact)
        self.oauth_btn.setEnabled(oauth_visible and can_interact)

    def get_selected_calendars(self) -> list[str]:
        ids = []
        for i in range(self.calendar_list.count()):
            item = self.calendar_list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                ids.append(item.data(Qt.ItemDataRole.UserRole))
        return ids

    def get_selected_task_lists(self) -> list[str]:
        ids = []
        for i in range(self.task_list_widget.count()):
            item = self.task_list_widget.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                ids.append(item.data(Qt.ItemDataRole.UserRole))
        return ids

    def get_app_id(self) -> str:
        return self.app_id_input.text().strip()

    def get_app_secret(self) -> str:
        return self.app_secret_input.text().strip()
