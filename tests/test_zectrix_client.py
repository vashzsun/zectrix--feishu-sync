from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest
import httpx

from src.services.zectrix_client import ZectrixClient, ZectrixError, BASE_URL


class TestZectrixClient:
    @pytest.fixture(autouse=True)
    def setup(self):
        self.client = ZectrixClient()
        self.client._config.get = MagicMock(return_value="test-api-key-12345")
        yield

    def test_get_api_key_raises_when_not_configured(self):
        self.client._config.get = MagicMock(return_value=None)
        with pytest.raises(ZectrixError, match="API Key 未配置"):
            self.client._get_api_key()

    def test_get_api_key_returns_configured_key(self):
        key = self.client._get_api_key()
        assert key == "test-api-key-12345"

    def test_request_network_error(self):
        with patch("src.services.zectrix_client.httpx.request", side_effect=httpx.RequestError("connection refused")):
            with pytest.raises(ZectrixError, match="网络错误"):
                self.client._request("GET", "/devices")

    def test_request_timeout(self):
        with patch("src.services.zectrix_client.httpx.request", side_effect=httpx.TimeoutException("timeout")):
            with pytest.raises(ZectrixError, match="请求超时"):
                self.client._request("GET", "/devices")

    def test_request_api_error_code(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 1001, "msg": "device not found"}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp):
            with pytest.raises(ZectrixError, match="device not found"):
                self.client._request("GET", "/devices")

    def test_request_retries_network_error_then_succeeds(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": [{"deviceId": "AA:BB:CC"}]}
        side_effects = [
            httpx.RequestError("connection reset"),
            httpx.RequestError("connection reset"),
            mock_resp,
        ]
        with patch("src.services.zectrix_client.httpx.request", side_effect=side_effects) as mock_request:
            result = self.client.list_devices()
        assert result == [{"deviceId": "AA:BB:CC"}]
        assert mock_request.call_count == 3

    def test_request_logs_warning_before_retry(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": []}
        side_effects = [
            httpx.RequestError("connection reset"),
            mock_resp,
        ]
        self.client._logger.warning = MagicMock()
        with patch("src.services.zectrix_client.httpx.request", side_effect=side_effects):
            self.client.list_devices()
        self.client._logger.warning.assert_called_once_with(
            "极趣请求失败，准备重试 2/3: GET /devices - 网络错误: connection reset"
        )

    def test_request_logs_timeout_warning_before_retry(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": []}
        side_effects = [
            httpx.TimeoutException("timeout"),
            mock_resp,
        ]
        self.client._logger.warning = MagicMock()
        with patch("src.services.zectrix_client.httpx.request", side_effect=side_effects):
            self.client.list_devices()
        self.client._logger.warning.assert_called_once_with(
            "极趣请求失败，准备重试 2/3: GET /devices - 请求超时"
        )

    def test_request_does_not_retry_http_status_error(self):
        response = MagicMock()
        response.status_code = 503
        error = httpx.HTTPStatusError("server error", request=MagicMock(), response=response)
        with patch("src.services.zectrix_client.httpx.request", side_effect=error) as mock_request:
            with pytest.raises(ZectrixError, match="HTTP 503"):
                self.client._request("GET", "/devices")
        assert mock_request.call_count == 1

    def test_list_devices_success(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "code": 0,
            "data": [{"deviceId": "AA:BB:CC", "alias": "设备1"}],
        }
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            result = self.client.list_devices()
            assert len(result) == 1
            assert result[0]["deviceId"] == "AA:BB:CC"
            mock_req.assert_called_with(
                "GET", f"{BASE_URL}/devices",
                headers={"X-API-Key": "test-api-key-12345"},
                timeout=30.0,
            )

    def test_create_todo(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": {"id": 42, "title": "测试待办"}}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            result = self.client.create_todo("AA:BB:CC", "测试待办", description="详情", dueDate="2026-05-15")
            assert result["id"] == 42
            call_args = mock_req.call_args.kwargs
            assert call_args["json"]["deviceId"] == "AA:BB:CC"
            assert call_args["json"]["title"] == "测试待办"

    def test_update_todo(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": {"id": 42}}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.update_todo(42, title="更新标题")
            mock_req.assert_called_with(
                "PUT", f"{BASE_URL}/todos/42",
                headers={"X-API-Key": "test-api-key-12345"},
                json={"title": "更新标题"},
                timeout=30.0,
            )

    def test_toggle_todo_complete(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp):
            result = self.client.toggle_todo_complete(42)
            assert result["code"] == 0

    def test_delete_todo(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.delete_todo(42)
            mock_req.assert_called_with(
                "DELETE", f"{BASE_URL}/todos/42",
                headers={"X-API-Key": "test-api-key-12345"},
                timeout=30.0,
            )

    def test_push_text_with_page_id(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.push_text("AA:BB:CC", "Hello World", font_size=24, page_id="1")
            call_json = mock_req.call_args.kwargs["json"]
            assert call_json["text"] == "Hello World"
            assert call_json["fontSize"] == 24
            assert call_json["pageId"] == "1"

    def test_push_structured_text(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.push_structured_text("AA:BB:CC", title="标题", body="正文", page_id="2")
            call_json = mock_req.call_args.kwargs["json"]
            assert call_json["title"] == "标题"
            assert call_json["body"] == "正文"
            assert call_json["pageId"] == "2"

    def test_push_structured_text_empty_title_omitted(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.push_structured_text("AA:BB:CC", title="", body="only body")
            call_json = mock_req.call_args.kwargs["json"]
            assert "title" not in call_json
            assert call_json["body"] == "only body"

    def test_delete_pages_all(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.delete_pages("AA:BB:CC")
            mock_req.assert_called_with(
                "DELETE", f"{BASE_URL}/devices/AA:BB:CC/display/pages",
                headers={"X-API-Key": "test-api-key-12345"},
                timeout=30.0,
            )

    def test_delete_pages_specific(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.delete_pages("AA:BB:CC", page_id="1")
            mock_req.assert_called_with(
                "DELETE", f"{BASE_URL}/devices/AA:BB:CC/display/pages/1",
                headers={"X-API-Key": "test-api-key-12345"},
                timeout=30.0,
            )

    def test_check_connection_true(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": []}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp):
            assert self.client.check_connection() is True

    def test_check_connection_false_on_error(self):
        with patch("src.services.zectrix_client.httpx.request", side_effect=ZectrixError(500, "server error")):
            assert self.client.check_connection() is False

    def test_list_todos_with_filters(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"code": 0, "data": []}
        with patch("src.services.zectrix_client.httpx.request", return_value=mock_resp) as mock_req:
            self.client.list_todos(device_id="AA:BB:CC", status=1)
            call_params = mock_req.call_args.kwargs.get("params", {})
            assert call_params.get("deviceId") == "AA:BB:CC"
            assert call_params.get("status") == 1
