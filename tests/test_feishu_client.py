from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

from src.services.feishu_client import FeishuClient, FeishuError, human_message


class TestFeishuClient:
    @pytest.fixture(autouse=True)
    def setup(self):
        FeishuClient._instance = None
        self.client = FeishuClient()
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_user_access_token": "user_token_123",
        }.get(k)
        self.client._config.consume_invalid_key = MagicMock(return_value=False)
        yield
        FeishuClient._instance = None

    def _mk_client(self):
        return MagicMock()

    def _mk_resp(self, success=True, code=0, data=None):
        r = MagicMock()
        r.success.return_value = success
        r.code = code
        r.msg = "" if success else "error"
        r.data = data
        return r

    def test_get_client_raises_when_not_configured(self):
        self.client._config.get = MagicMock(return_value=None)
        with pytest.raises(FeishuError, match="未配置"):
            self.client._get_client()

    def test_get_client_returns_same_instance(self):
        c1 = self.client._get_client()
        c2 = self.client._get_client()
        assert c1 is c2

    def test_check_connection_success(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_user_access_token": "user_token_123",
        }.get(k)

        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"calendar_list": []}}
            mock_get.return_value = mock_resp

            ok, code, msg = self.client.check_connection()
            assert ok is True
            assert code == 0
            assert msg == "连接成功"

    def test_check_connection_failure(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_user_access_token": "user_token_123",
        }.get(k)

        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.json.return_value = {"code": 999, "msg": "auth failed"}
            mock_get.return_value = mock_resp

            ok, code, msg = self.client.check_connection()
            assert ok is False
            assert code == 999
            assert "auth failed" in msg

    def test_check_connection_succeeds_without_user_token(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.httpx.get") as mock_get:
            ok, code, msg = self.client.check_connection()

        assert ok is True
        assert code == 0
        assert msg == "连接成功"
        mock_get.assert_not_called()

    def test_check_connection_returns_auth_invalid_when_local_token_is_invalid(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)
        self.client._config.consume_invalid_key.return_value = True
        self.client.invalidate_token = MagicMock()

        with patch("src.services.feishu_client.httpx.get") as mock_get:
            ok, code, msg = self.client.check_connection()

        assert ok is False
        assert code == -2
        assert "重新授权" in msg
        self.client.invalidate_token.assert_called_once()
        mock_get.assert_not_called()

    def test_list_calendars(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"calendar_list": [
                    {"calendar_id": "cal_001", "summary": "我的日历", "description": "个人日历"},
                ]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_calendars()
            assert len(result) == 1
            assert result[0]["calendar_id"] == "cal_001"
            assert result[0]["summary"] == "我的日历"
            assert result[0]["description"] == "个人日历"

    def test_list_calendars_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"calendar_list": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_calendars()
            assert result == []

    def test_http_headers_raises_when_local_auth_invalid(self):
        self.client._config.get = MagicMock(side_effect=lambda k: None)
        self.client._config.consume_invalid_key = MagicMock(
            side_effect=lambda k: k == "feishu_user_access_token"
        )
        self.client.invalidate_token = MagicMock()

        with pytest.raises(FeishuError) as exc:
            self.client._http_headers()

        assert exc.value.code == -2
        assert "重新授权" in exc.value.message
        self.client.invalidate_token.assert_called_once()

    def test_list_calendar_events(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [{
                    "event_id": "ev_001",
                    "summary": "晨会",
                    "description": "每日站会",
                    "start_time": {"date": "2026-05-11"},
                    "end_time": {"timestamp": "1715439600"},
                    "location": {"name": "3楼会议室"},
                    "status": "confirmed",
                }]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_calendar_events("cal_001", start_time="2026-05-01T00:00:00", end_time="2026-05-31T23:59:59")
            assert len(result) == 1
            assert result[0]["event_id"] == "ev_001"
            assert result[0]["summary"] == "晨会"
            assert result[0]["location"] == "3楼会议室"
            assert result[0]["status"] == "confirmed"
            assert result[0]["start_time"] == "2026-05-11"

    def test_list_calendar_events_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"items": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_calendar_events("cal_001")
            assert result == []

    def test_list_task_lists_logs_request_and_response(self, capsys):
        logger = MagicMock()
        self.client._logger = logger
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [
                    {"guid": "guid_001", "name": "默认任务清单"},
                ]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_task_lists()

        assert len(result) == 1
        logger.info.assert_any_call("开始请求飞书 tasklists")
        logger.info.assert_any_call("飞书 tasklists 响应: status=200, items=1")
        err = capsys.readouterr().err
        assert "[diag] 开始请求飞书 tasklists" in err
        assert "[diag] 飞书 tasklists 响应: status=200, items=1" in err

    def test_list_tasks_logs_request_and_response(self, capsys):
        logger = MagicMock()
        self.client._logger = logger
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [
                    {"guid": "task_001", "summary": "待办1", "completed_at": "0", "due": None},
                ]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001")

        assert len(result) == 1
        logger.info.assert_any_call("开始请求飞书 tasks: tasklist_guid=guid_001")
        logger.info.assert_any_call("飞书 tasks 响应: tasklist_guid=guid_001, status=200, items=1")
        err = capsys.readouterr().err
        assert "[diag] 开始请求飞书 tasks: tasklist_guid=guid_001" in err
        assert "[diag] 飞书 tasks 响应: tasklist_guid=guid_001, status=200, items=1" in err

    def test_list_all_incomplete_tasks_logs_entry_and_total(self, capsys):
        logger = MagicMock()
        self.client._logger = logger
        with patch.object(self.client, "list_task_lists", return_value=[{"tasklist_guid": "guid_001", "name": "默认任务清单"}]), \
             patch.object(self.client, "list_tasks", return_value=[{"task_id": "task_001", "summary": "待办1"}]):
            result = self.client.list_all_incomplete_tasks()

        assert len(result) == 1
        logger.info.assert_any_call("开始拉取飞书未完成任务")
        logger.info.assert_any_call("飞书任务清单数量: 1")
        logger.info.assert_any_call("飞书未完成任务总数: 1")
        err = capsys.readouterr().err
        assert "[diag] 开始拉取飞书未完成任务" in err
        assert "[diag] 飞书任务清单数量: 1" in err
        assert "[diag] 飞书未完成任务总数: 1" in err

    def test_list_task_lists(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [{"guid": "guid_001", "name": "项目任务"}]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_task_lists()
            assert len(result) == 1
            assert result[0]["tasklist_id"] == "guid_001"
            assert result[0]["name"] == "项目任务"
            assert result[0]["tasklist_guid"] == "guid_001"

    def test_list_task_lists_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"items": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_task_lists()
            assert result == []

    def test_list_task_lists_raises_reauth_when_user_token_missing(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with pytest.raises(FeishuError) as exc:
            self.client.list_task_lists()

        assert exc.value.code == -2
        assert "重新授权" in exc.value.message

    def test_list_tasks(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [{"guid": "t_001", "summary": "写周报", "completed_at": None, "due": None}]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001")
            assert len(result) == 1
            assert result[0]["task_id"] == "t_001"
            assert result[0]["summary"] == "写周报"
            assert result[0]["completed"] is False

    def test_list_tasks_completed(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [{"guid": "t_002", "summary": "已完成", "completed_at": "2026-01-01", "due": None}]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001", include_completed=True)
            assert result[0]["completed"] is True

    def test_list_tasks_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"items": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001")
            assert result == []

    def test_list_tasks_filters_completed_by_default(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [
                    {"guid": "t1", "summary": "待完成", "completed_at": "0", "due": None},
                    {"guid": "t2", "summary": "已完成", "completed_at": "1778493607894", "due": None},
                    {"guid": "t3", "summary": "也待完成", "completed_at": None, "due": None},
                ]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001")
            assert len(result) == 2
            assert "已完成" not in [r["summary"] for r in result]
            assert "待完成" in [r["summary"] for r in result]

    def test_list_tasks_include_completed_param(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {"items": [
                    {"guid": "t1", "summary": "待完成", "completed_at": "0", "due": None},
                    {"guid": "t2", "summary": "已完成", "completed_at": "1778493607894", "due": None},
                ]},
            }
            mock_get.return_value = mock_resp

            result = self.client.list_tasks("guid_001", include_completed=True)
            assert len(result) == 2

    def test_get_task_found(self):
        task = MagicMock()
        task.guid = "t_001"
        task.summary = "详细任务"
        task.description = "说明"
        task.due = None
        task.completed_at = None

        mock_data = MagicMock()
        mock_data.task = task

        mock_cli = self._mk_client()
        mock_cli.task.v2.task.get.return_value = self._mk_resp(data=mock_data)

        with patch.object(self.client, "_get_client", return_value=mock_cli):
            result = self.client.get_task("task_guid_001")
            assert result is not None
            assert result["task_id"] == "t_001"
            assert result["summary"] == "详细任务"

    def test_get_task_not_found(self):
        mock_cli = self._mk_client()
        mock_cli.task.v2.task.get.side_effect = FeishuError(404, "not found")

        with patch.object(self.client, "_get_client", return_value=mock_cli):
            result = self.client.get_task("nonexistent")
            assert result is None

    def test_list_calendars_api_error(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.json.return_value = {"code": 999, "msg": "api error"}
            mock_get.return_value = mock_resp

            with pytest.raises(FeishuError):
                self.client.list_calendars()

    def test_singleton_returns_same_instance(self):
        c1 = FeishuClient.instance()
        c2 = FeishuClient.instance()
        assert c1 is c2


    def test_list_all_calendar_events(self):
        """Should fetch events from all calendars for the date window."""
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            def side_effect(url, **kwargs):
                resp = MagicMock()
                resp.status_code = 200
                if "events" in url:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"items": [{
                            "event_id": "ev_001",
                            "summary": "morning standup",
                            "start_time": {"date": "2026-05-13"},
                            "end_time": {"timestamp": "1715580000"},
                            "location": {"name": "Room 3"},
                            "status": "confirmed",
                        }]},
                    }
                else:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"calendar_list": [
                            {"calendar_id": "cal_001", "summary": "My Calendar"},
                        ]},
                    }
                return resp
            mock_get.side_effect = side_effect

            result = self.client.list_all_calendar_events(sync_days=3)
            assert len(result) == 1
            assert result[0]["event_id"] == "ev_001"
            assert result[0]["summary"] == "morning standup"
            assert result[0]["calendar_summary"] == "My Calendar"
            assert result[0]["calendar_id"] == "cal_001"

    def test_list_all_calendar_events_skips_cancelled_events(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            def side_effect(url, **kwargs):
                resp = MagicMock()
                resp.status_code = 200
                if "events" in url:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"items": [
                            {
                                "event_id": "ev_cancelled",
                                "summary": "",
                                "start_time": {"timestamp": "1778751000"},
                                "end_time": {"timestamp": "1778752800"},
                                "status": "cancelled",
                            },
                            {
                                "event_id": "ev_active",
                                "summary": "active meeting",
                                "start_time": {"timestamp": "1778835600"},
                                "end_time": {"timestamp": "1778837400"},
                                "status": "confirmed",
                            },
                        ]},
                    }
                else:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"calendar_list": [
                            {"calendar_id": "cal_001", "summary": "My Calendar"},
                        ]},
                    }
                return resp
            mock_get.side_effect = side_effect

            result = self.client.list_all_calendar_events(sync_days=3)
            assert len(result) == 1
            assert result[0]["event_id"] == "ev_active"

    def test_list_all_calendar_events_empty_calendars(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"calendar_list": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_all_calendar_events()
            assert result == []

    def test_list_all_calendar_events_api_error_returns_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.json.return_value = {"code": 999, "msg": "error"}
            mock_get.return_value = mock_resp

            result = self.client.list_all_calendar_events()
            assert result == []

    def test_list_all_calendar_events_with_zero_sync_days_uses_large_future_range(self):
        with patch.object(self.client, "list_calendars", return_value=[{"calendar_id": "cal_001", "summary": "My Calendar"}]), \
             patch.object(self.client, "list_calendar_events", return_value=[]) as mock_list:
            self.client.list_all_calendar_events(sync_days=0)

        args = mock_list.call_args[0]
        assert args[0] == "cal_001"
        assert args[2] > args[1]

    def test_list_all_calendar_events_skips_failed_calendar(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            call_count = [0]
            def side_effect(url, **kwargs):
                call_count[0] += 1
                resp = MagicMock()
                if "events" in url:
                    resp.status_code = 400
                    resp.json.return_value = {"code": 999, "msg": "error"}
                else:
                    resp.status_code = 200
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"calendar_list": [
                            {"calendar_id": "cal_001", "summary": "My Calendar"},
                        ]},
                    }
                return resp
            mock_get.side_effect = side_effect

            result = self.client.list_all_calendar_events()
            assert result == []

    def test_list_all_incomplete_tasks(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            call_count = [0]
            def side_effect(url, **kwargs):
                call_count[0] += 1
                resp = MagicMock()
                resp.status_code = 200
                if "tasks" in url and "tasklists" not in url:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"items": [
                            {"guid": "t_001", "summary": "Write report", "completed_at": None, "due": None},
                            {"guid": "t_002", "summary": "Done task", "completed_at": "1778493607894", "due": None},
                        ]},
                    }
                else:
                    resp.json.return_value = {
                        "code": 0,
                        "data": {"items": [{"guid": "guid_001", "name": "Project Tasks"}]},
                    }
                return resp
            mock_get.side_effect = side_effect

            result = self.client.list_all_incomplete_tasks()
            assert len(result) == 1
            assert result[0]["task_id"] == "t_001"
            assert result[0]["summary"] == "Write report"
            assert result[0]["tasklist_name"] == "Project Tasks"
            assert result[0]["tasklist_id"] == "guid_001"

    def test_list_all_incomplete_tasks_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"items": []}}
            mock_get.return_value = mock_resp

            result = self.client.list_all_incomplete_tasks()
            assert result == []

    def test_list_all_incomplete_tasks_api_error_returns_empty(self):
        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.json.return_value = {"code": 999, "msg": "error"}
            mock_get.return_value = mock_resp

            result = self.client.list_all_incomplete_tasks()
            assert result == []

    def test_list_all_incomplete_tasks_rethrows_auth_invalid_error(self):
        with patch.object(self.client, "list_task_lists", side_effect=FeishuError(-2, "本地授权已失效，需要重新授权")):
            with pytest.raises(FeishuError) as exc:
                self.client.list_all_incomplete_tasks()

        assert exc.value.code == -2



class TestHumanMessage:
    def test_invalid_credentials(self):
        msg = human_message(99991663, "app_id or app_secret invalid")
        assert "凭证" in msg
        assert "App ID" in msg or "app_id" in msg.lower()
        assert "Secret" in msg or "secret" in msg.lower()

    def test_unauthorized_app(self):
        msg = human_message(99991664, "app is disabled")
        assert "授权" in msg or "启用" in msg

    def test_missing_scopes(self):
        raw = "Access denied. One of the following scopes is required: [calendar:calendar:readonly, calendar:calendar]"
        msg = human_message(99991672, raw)
        assert "权限" in msg
        assert "calendar:calendar:readonly" in msg
        assert "calendar:calendar" in msg

    def test_field_validation(self):
        msg = human_message(99992402, "field validation failed")
        assert "参数" in msg or "请求" in msg

    def test_unknown_code_falls_back_to_raw(self):
        msg = human_message(12345678, "something went wrong")
        assert "12345678" in msg
        assert "something went wrong" in msg


class TestFeishuOAuth:
    @pytest.fixture(autouse=True)
    def setup(self):
        FeishuClient._instance = None
        self.client = FeishuClient()
        self.client._config.get = MagicMock()
        self.client._config.set = MagicMock()
        self.client._config.delete = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)
        yield
        FeishuClient._instance = None

    def test_is_authenticated_false_when_no_token(self):
        assert self.client.is_authenticated() is False

    def test_is_authenticated_true_when_token_stored(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_user_access_token": "u_token_abc",
        }.get(k)
        assert self.client.is_authenticated() is True

    def test_get_client_works_without_user_token(self):
        import lark_oapi as lark
        c = self.client._get_client()
        assert isinstance(c, lark.Client)

    def test_get_client_caches_instance(self):
        c1 = self.client._get_client()
        c2 = self.client._get_client()
        assert c1 is c2

    def test_invalidate_token_clears_and_resets_client(self):
        self.client._client = MagicMock()
        self.client.invalidate_token()
        assert self.client._client is None

    def test_store_tokens_persists_both(self):
        self.client.store_tokens("access_123", "refresh_456")
        set_calls = self.client._config.set.call_args_list
        keys = {call[0][0] for call in set_calls}
        assert "feishu_user_access_token" in keys
        assert "feishu_refresh_token" in keys

    def test_list_calendars_passes_user_token_when_authenticated(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_user_access_token": "u_token_xyz",
        }.get(k)

        with patch("src.services.feishu_client.httpx.get") as mock_get:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"code": 0, "data": {"calendar_list": []}}
            mock_get.return_value = mock_resp

            self.client.list_calendars()

        call_kwargs = mock_get.call_args.kwargs
        assert call_kwargs["headers"]["Authorization"] == "Bearer u_token_xyz"

    def test_list_calendars_requires_oauth(self):
        with pytest.raises(FeishuError) as exc:
            self.client.list_calendars()

        assert exc.value.code == -2


class TestOAuthFlow:
    @pytest.fixture(autouse=True)
    def setup(self):
        FeishuClient._instance = None
        self.client = FeishuClient()
        self.client._config.get = MagicMock(return_value=None)
        self.client._config.set = MagicMock()
        self.client._config.delete = MagicMock()
        yield
        FeishuClient._instance = None

    def test_start_oauth_opens_browser_with_correct_url(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.webbrowser") as mock_wb:
            self.client.start_oauth()

        mock_wb.open.assert_called_once()
        url = mock_wb.open.call_args[0][0]
        assert "open.feishu.cn" in url
        assert "app_id=cli_test_123" in url
        assert "redirect_uri=" in url
        assert "127.0.0.1" in url
        assert "offline_access" in url
        assert "calendar" in url
        assert "task" in url

    def test_start_oauth_starts_socket_server(self):
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.webbrowser"):
            with patch("src.services.feishu_client.socket.socket") as mock_socket_class:
                mock_s = MagicMock()
                mock_s.getsockname.return_value = ("127.0.0.1", 54321)
                mock_socket_class.return_value = mock_s
                self.client.start_oauth()

        mock_socket_class.assert_called_once()
        mock_s.bind.assert_called_once_with(("127.0.0.1", 8888))
        mock_s.listen.assert_called_once_with(1)

    def test_exchange_code_sends_correct_request(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "access_abc",
                    "refresh_token": "refresh_xyz",
                    "expires_in": 7200,
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._exchange_code("auth_code_123")

        mock_httpx.post.assert_called_once()
        call_kwargs = mock_httpx.post.call_args.kwargs
        assert call_kwargs["json"]["grant_type"] == "authorization_code"
        assert call_kwargs["json"]["code"] == "auth_code_123"
        assert call_kwargs["json"]["redirect_uri"] == "http://127.0.0.1:8888/oauth/callback"

    def test_exchange_code_uses_actual_callback_redirect_uri(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)
        self.client._oauth_redirect_uri = "http://127.0.0.1:54321/oauth/callback"

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "access_abc",
                    "refresh_token": "refresh_xyz",
                    "expires_in": 7200,
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._exchange_code("auth_code_123")

        call_kwargs = mock_httpx.post.call_args.kwargs
        assert call_kwargs["json"]["redirect_uri"] == "http://127.0.0.1:54321/oauth/callback"

    def test_exchange_code_stores_tokens_on_success(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "new_access",
                    "refresh_token": "new_refresh",
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._exchange_code("auth_code_123")

        self.client._config.set.assert_any_call("feishu_user_access_token", "new_access")
        self.client._config.set.assert_any_call("feishu_refresh_token", "new_refresh")
        assert self.client._config.set.call_count >= 2

    def test_exchange_code_raises_on_api_error(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 400
            mock_resp.json.return_value = {"code": 50001, "msg": "invalid code"}
            mock_httpx.post.return_value = mock_resp

            with pytest.raises(FeishuError):
                self.client._exchange_code("bad_code")

    def test_refresh_token_sends_correct_request(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_refresh_token": "old_refresh",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "fresh_access",
                    "refresh_token": "fresh_refresh",
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._refresh_access_token()

        body = mock_httpx.post.call_args.kwargs["json"]
        assert body["grant_type"] == "refresh_token"
        assert body["refresh_token"] == "old_refresh"

    def test_refresh_token_stores_new_tokens(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
            "feishu_refresh_token": "old_refresh",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "fresh_access",
                    "refresh_token": "fresh_refresh",
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._refresh_access_token()

        self.client._config.set.assert_any_call("feishu_user_access_token", "fresh_access")
        self.client._config.set.assert_any_call("feishu_refresh_token", "fresh_refresh")

    def test_exchange_code_handles_missing_refresh_token(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        with patch("src.services.feishu_client.httpx") as mock_httpx:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {
                "code": 0,
                "data": {
                    "access_token": "access_only",
                },
            }
            mock_httpx.post.return_value = mock_resp

            self.client._exchange_code("auth_code_456")

        self.client._config.set.assert_any_call("feishu_user_access_token", "access_only")
        self.client._config.set.assert_any_call("feishu_refresh_token", "")

    def test_callback_server_sends_500_on_unexpected_exception(self):
        self.client._config.get = MagicMock()
        self.client._config.get.side_effect = lambda k: {
            "feishu_app_id": "cli_test_123",
            "feishu_app_secret": "test_secret_456",
        }.get(k)

        mock_conn = MagicMock()
        mock_conn.recv.return_value = b"GET /oauth/callback?code=test123 HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n"

        mock_socket = MagicMock()
        mock_socket.accept.return_value = (mock_conn, ("127.0.0.1", 12345))
        mock_socket.bind.return_value = None

        with patch("src.services.feishu_client.socket.socket", return_value=mock_socket):
            with patch("src.services.feishu_client.threading.Thread") as mock_thread:
                self.client._start_callback_server(8888)

        target = mock_thread.call_args.kwargs["target"]

        with patch.object(self.client, "_exchange_code", side_effect=ValueError("boom")):
            target()

        mock_conn.sendall.assert_called_once()
        response_data = mock_conn.sendall.call_args[0][0].decode()
        assert "500 Internal Server Error" in response_data


class TestTokenExpiry:
    @pytest.fixture(autouse=True)
    def setup(self):
        FeishuClient._instance = None
        self.client = FeishuClient()
        self.client._config.get = MagicMock(return_value=None)
        self.client._config.set = MagicMock()
        self.client._config.delete = MagicMock()
        yield
        FeishuClient._instance = None

    def test_store_tokens_saves_expires_at(self):
        frozen_now = 1715500000.0
        with patch("time.time", return_value=frozen_now):
            self.client.store_tokens("access_abc", "refresh_xyz", 3600)

        self.client._config.set.assert_any_call("feishu_user_access_token", "access_abc")
        self.client._config.set.assert_any_call("feishu_refresh_token", "refresh_xyz")
        expected_expiry = int(frozen_now + 3600)
        self.client._config.set.assert_any_call("feishu_token_expires_at", str(expected_expiry))

    def test_build_option_refreshes_when_expired(self):
        frozen_now = 1715500000.0
        expired_at = str(int(frozen_now - 300))

        def mock_get(key):
            if key == "feishu_user_access_token":
                return "old_token"
            if key == "feishu_token_expires_at":
                return expired_at
            if key == "feishu_app_id":
                return "cli_test"
            if key == "feishu_app_secret":
                return "secret_test"
            if key == "feishu_refresh_token":
                return "refresh_old"
            return None
        self.client._config.get = MagicMock(side_effect=mock_get)

        with patch("time.time", return_value=frozen_now):
            with patch("src.services.feishu_client.httpx") as mock_httpx:
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.json.return_value = {
                    "code": 0,
                    "data": {"access_token": "new_token", "refresh_token": "new_refresh"},
                }
                mock_httpx.post.return_value = mock_resp

                option = self.client._build_option()

        assert option is not None

    def test_build_option_returns_none_on_refresh_failure(self):
        frozen_now = 1715500000.0
        expired_at = str(int(frozen_now - 600))

        def mock_get(key):
            if key == "feishu_user_access_token":
                return "expired_token"
            if key == "feishu_token_expires_at":
                return expired_at
            if key == "feishu_app_id":
                return "cli_test"
            if key == "feishu_app_secret":
                return "secret_test"
            if key == "feishu_refresh_token":
                return "refresh_old"
            return None
        self.client._config.get = MagicMock(side_effect=mock_get)

        with patch("time.time", return_value=frozen_now):
            with patch("src.services.feishu_client.httpx") as mock_httpx:
                mock_resp = MagicMock()
                mock_resp.status_code = 400
                mock_resp.json.return_value = {"code": 1, "msg": "invalid refresh"}
                mock_httpx.post.return_value = mock_resp

                option = self.client._build_option()

        assert option is None

    def test_build_option_uses_cached_valid_token(self):
        frozen_now = 1715500000.0
        valid_expiry = str(int(frozen_now + 3000))

        def mock_get(key):
            if key == "feishu_user_access_token":
                return "valid_token"
            if key == "feishu_token_expires_at":
                return valid_expiry
            return None
        self.client._config.get = MagicMock(side_effect=mock_get)

        with patch("time.time", return_value=frozen_now):
            with patch.object(self.client, "_refresh_access_token") as mock_refresh:
                option = self.client._build_option()

        assert option is not None
        mock_refresh.assert_not_called()

    def test_refresh_access_token_stores_new_expires_at(self):
        frozen_now = 1715500000.0

        def mock_get(key):
            if key == "feishu_app_id":
                return "cli_test"
            if key == "feishu_app_secret":
                return "secret_test"
            if key == "feishu_refresh_token":
                return "refresh_old"
            return None
        self.client._config.get = MagicMock(side_effect=mock_get)

        with patch("time.time", return_value=frozen_now):
            with patch("src.services.feishu_client.httpx") as mock_httpx:
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.json.return_value = {
                    "code": 0,
                    "data": {
                        "access_token": "fresh_token",
                        "refresh_token": "fresh_refresh",
                        "expires_in": 7200,
                    },
                }
                mock_httpx.post.return_value = mock_resp

                self.client._refresh_access_token()

        expected_expiry = str(int(frozen_now + 7200))
        self.client._config.set.assert_any_call("feishu_token_expires_at", expected_expiry)
