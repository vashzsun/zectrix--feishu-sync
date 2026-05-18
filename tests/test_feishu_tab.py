from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from src.ui.feishu_tab import FeishuTab


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


class TestFeishuTab:
    @pytest.fixture(autouse=True)
    def setup(self, qapp):
        self.tab = FeishuTab()
        yield

    def test_set_error_displays_message(self):
        self.tab.set_error(99991663, "凭证无效")

        assert "凭证无效" in self.tab.status_label.text()
        assert "99991663" in self.tab.status_label.text()

    def test_set_error_shows_red_color(self):
        self.tab.set_error(12345, "测试错误")

        style = self.tab.status_label.styleSheet()
        assert "#b91c1c" in style

    def test_set_error_clears_connected_state(self):
        self.tab.set_connected("测试企业")
        self.tab.set_error(99991672, "权限不足")

        assert self.tab._connected is False
        assert "99991672" in self.tab.status_label.text()
        assert "权限不足" in self.tab.status_label.text()

    def test_set_connected_after_error_works(self):
        self.tab.set_error(999, "旧错误")
        self.tab.set_connected("新连接企业")

        assert self.tab._connected is True
        assert "新连接企业" in self.tab.status_label.text()

    def test_status_label_word_wrap_enabled(self):
        self.tab.set_error(
            99991672,
            "权限不足，请前往飞书开放平台开通以下权限：\ncalendar:calendar:readonly",
        )

        assert self.tab.status_label.wordWrap() is True

    def test_set_auth_invalid_prompts_reauth(self):
        self.tab.set_auth_invalid("授权失效，需要重新授权")

        assert "授权失效" in self.tab.status_label.text()
        assert self.tab.oauth_btn.isHidden() is False
        assert self.tab.oauth_btn.text() == "重新授权"
        assert self.tab.auth_banner.isHidden() is False

    def test_set_connection_busy_disables_actions(self):
        self.tab.set_connected("测试企业")

        self.tab.set_connection_busy(True)

        assert self.tab.connect_btn.isEnabled() is False
        assert self.tab.connect_btn.text() == "连接中..."
        assert self.tab.oauth_btn.isEnabled() is False
        assert "正在连接飞书" in self.tab.status_label.text()

    def test_set_oauth_busy_updates_oauth_button_and_status(self):
        self.tab.set_connected("测试企业")

        self.tab.set_oauth_busy(True, "已授权，正在加载日历和任务...")

        assert self.tab.connect_btn.isEnabled() is False
        assert self.tab.oauth_btn.isEnabled() is False
        assert self.tab.oauth_btn.text() == "处理中..."
        assert "正在加载日历和任务" in self.tab.status_label.text()

    def test_set_sync_busy_disables_connect_actions(self):
        self.tab.set_connected("测试企业")
        self.tab.set_oauth_authenticated()

        self.tab.set_sync_busy(True)

        assert self.tab.connect_btn.isEnabled() is False
        assert self.tab.oauth_btn.isEnabled() is False

        self.tab.set_sync_busy(False)

        assert self.tab.connect_btn.isEnabled() is True
        assert self.tab.oauth_btn.isEnabled() is True
        assert self.tab.oauth_btn.text() == "重新授权"
