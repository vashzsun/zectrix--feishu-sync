from __future__ import annotations

from typing import Any
from datetime import datetime

import json
import socket
import sys
import time
import webbrowser
import urllib.parse
import threading

import time

import httpx

import lark_oapi as lark
from lark_oapi.api.calendar.v4 import (
    ListCalendarRequest,
    ListCalendarEventRequest,
)
from lark_oapi.api.task.v2 import (
    ListTasklistRequest,
    TasksTasklistRequest,
    GetTaskRequest,
)
from lark_oapi.core.model.request_option import RequestOption

from src.config import SecureConfig
from src.utils.logger import get_logger

AUTH_INVALID_MESSAGE = "本地授权已失效，需要重新授权"
AUTH_INVALID_CODES = {-2, 99991661}


class FeishuError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class FeishuClient:
    _instance: FeishuClient | None = None

    def __init__(self):
        self._config = SecureConfig.instance()
        self._logger = get_logger()
        self._client: lark.Client | None = None
        self._oauth_redirect_uri = "http://127.0.0.1:8888/oauth/callback"

    def _diag(self, message: str):
        self._logger.info(message)
        try:
            print(f"[diag] {message}", file=sys.stderr, flush=True)
        except Exception:
            pass

    @staticmethod
    def is_auth_invalid_error(code: int) -> bool:
        return code in AUTH_INVALID_CODES

    @staticmethod
    def _auth_invalid_error() -> FeishuError:
        return FeishuError(-2, AUTH_INVALID_MESSAGE)

    @staticmethod
    def instance() -> FeishuClient:
        if FeishuClient._instance is None:
            FeishuClient._instance = FeishuClient()
        return FeishuClient._instance

    def _get_client(self) -> lark.Client:
        if self._client is not None:
            return self._client
        app_id = self._config.get("feishu_app_id")
        app_secret = self._config.get("feishu_app_secret")
        if not app_id or not app_secret:
            raise FeishuError(-1, "飞书应用凭证未配置，请在飞书配置页面设置")
        self._client = lark.Client.builder() \
            .app_id(app_id) \
            .app_secret(app_secret) \
            .log_level(lark.LogLevel.WARNING) \
            .build()
        return self._client

    def _build_option(self) -> RequestOption | None:
        token = self._config.get("feishu_user_access_token")
        if not token and self._config.consume_invalid_key("feishu_user_access_token"):
            self.invalidate_token()
            raise self._auth_invalid_error()
        if not token:
            return None
        expires_str = self._config.get("feishu_token_expires_at")
        if expires_str:
            try:
                if time.time() > int(expires_str) - 300:
                    self._refresh_access_token()
            except FeishuError:
                self.invalidate_token()
                return None
        token = self._config.get("feishu_user_access_token")
        if token:
            return RequestOption.builder().user_access_token(token).build()
        return None

    def check_connection(self) -> tuple[bool, int, str]:
        try:
            self._app_credentials()
            token = self._config.get("feishu_user_access_token")
            if not token:
                if self._config.consume_invalid_key("feishu_user_access_token"):
                    self.invalidate_token()
                    raise self._auth_invalid_error()
                return True, 0, "连接成功"
            self.list_calendars(page_size=50)
            return True, 0, "连接成功"
        except FeishuError as e:
            return False, e.code, human_message(e.code, e.message)

    def list_calendars(self, page_size: int = 50) -> list[dict]:
        headers = self._http_headers()
        resp = httpx.get(
            "https://open.feishu.cn/open-apis/calendar/v4/calendars",
            headers=headers,
            params={"page_size": page_size},
            timeout=30.0,
        )
        data = resp.json()
        if self.is_auth_invalid_error(data.get("code", -1)):
            raise self._auth_invalid_error()
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        items = []
        for cal in data.get("data", {}).get("calendar_list", []):
            items.append({
                "calendar_id": cal.get("calendar_id", cal.get("id", "")),
                "summary": cal.get("summary", cal.get("name", "")),
                "description": cal.get("description", ""),
            })
        return items

    def list_calendar_events(
        self,
        calendar_id: str,
        start_time: str = "",
        end_time: str = "",
        page_size: int = 50,
    ) -> list[dict]:
        headers = self._http_headers()
        params = {"page_size": page_size}
        if start_time:
            params["start_time"] = start_time
        if end_time:
            params["end_time"] = end_time
        resp = httpx.get(
            f"https://open.feishu.cn/open-apis/calendar/v4/calendars/{calendar_id}/events",
            headers=headers,
            params=params,
            timeout=30.0,
        )
        data = resp.json()
        if self.is_auth_invalid_error(data.get("code", -1)):
            raise self._auth_invalid_error()
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        items = []
        for ev in data.get("data", {}).get("items", []):
            st = ev.get("start_time", {})
            et = ev.get("end_time", {})
            loc = ev.get("location", {}) or {}
            items.append({
                "event_id": ev.get("event_id", ""),
                "summary": ev.get("summary", ""),
                "description": ev.get("description", ""),
                "start_time": st.get("date") or str(st.get("timestamp", "")) if st else "",
                "end_time": et.get("date") or str(et.get("timestamp", "")) if et else "",
                "location": loc.get("name", ""),
                "status": ev.get("status", "confirmed"),
            })
        return items

    def list_all_calendar_events(self, sync_days: int = 3) -> list[dict]:
        """Fetch events from all calendars for sync_days starting today."""
        from datetime import datetime, timedelta

        now = datetime.now()
        start_time = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        if sync_days > 0:
            end_date = now + timedelta(days=sync_days)
            end_time = int(end_date.replace(hour=23, minute=59, second=59).timestamp())
        else:
            end_time = int((now + timedelta(days=3650)).replace(hour=23, minute=59, second=59).timestamp())

        all_events = []
        try:
            calendars = self.list_calendars()
        except FeishuError as e:
            if self.is_auth_invalid_error(e.code):
                raise
            return []

        for cal in calendars:
            calendar_id = cal.get("calendar_id", "")
            if not calendar_id:
                continue
            try:
                events = self.list_calendar_events(calendar_id, start_time, end_time)
                for ev in events:
                    if ev.get("status") == "cancelled":
                        continue
                    ev["calendar_summary"] = cal.get("summary", "")
                    ev["calendar_id"] = calendar_id
                all_events.extend([ev for ev in events if ev.get("status") != "cancelled"])
            except FeishuError as e:
                if self.is_auth_invalid_error(e.code):
                    raise
                continue

        all_events.sort(key=lambda e: e.get("start_time", ""))
        return all_events

    def list_all_incomplete_tasks(self) -> list[dict]:
        """Fetch all incomplete tasks across all task lists."""
        self._diag("开始拉取飞书未完成任务")
        all_tasks = []
        try:
            task_lists = self.list_task_lists()
            self._diag(f"飞书任务清单数量: {len(task_lists)}")
        except FeishuError as e:
            if e.code == -2:
                raise
            return []

        for tl in task_lists:
            tasklist_guid = tl.get("tasklist_guid", "")
            if not tasklist_guid:
                continue
            try:
                tasks = self.list_tasks(tasklist_guid, include_completed=False)
                for t in tasks:
                    t["tasklist_name"] = tl.get("name", "")
                    t["tasklist_id"] = tasklist_guid
                all_tasks.extend(tasks)
            except FeishuError as e:
                if e.code == -2:
                    raise
                continue

        all_tasks.sort(key=lambda t: t.get("due_date") or "9999-99-99")
        self._diag(f"飞书未完成任务总数: {len(all_tasks)}")
        return all_tasks


    def _http_headers(self) -> dict[str, str]:
        token = self._config.get("feishu_user_access_token")
        if not token and self._config.consume_invalid_key("feishu_user_access_token"):
            self.invalidate_token()
            raise self._auth_invalid_error()
        if not token:
            raise self._auth_invalid_error()
        expires_str = self._config.get("feishu_token_expires_at")
        if expires_str:
            try:
                if time.time() > int(expires_str) - 300:
                    self._refresh_access_token()
                    token = self._config.get("feishu_user_access_token") or token
            except FeishuError as e:
                self.invalidate_token()
                if self.is_auth_invalid_error(e.code):
                    raise self._auth_invalid_error()
                raise
        return {"Authorization": f"Bearer {token}"}

    def list_task_lists(self, page_size: int = 50) -> list[dict]:
        self._diag("开始请求飞书 tasklists")
        headers = self._http_headers()
        resp = httpx.get(
            "https://open.feishu.cn/open-apis/task/v2/tasklists",
            headers=headers,
            params={"page_size": page_size},
            timeout=30.0,
        )
        data = resp.json()
        if self.is_auth_invalid_error(data.get("code", -1)):
            raise self._auth_invalid_error()
        self._diag(f"飞书 tasklists 响应: status={resp.status_code}, items={len(data.get('data', {}).get('items', []))}")
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        items = []
        for tl in data.get("data", {}).get("items", []):
            items.append({
                "tasklist_id": tl.get("guid", ""),
                "name": tl.get("name", ""),
                "tasklist_guid": tl.get("guid", ""),
            })
        return items

    def list_tasks(self, tasklist_guid: str, page_size: int = 100, include_completed: bool = False) -> list[dict]:
        self._diag(f"开始请求飞书 tasks: tasklist_guid={tasklist_guid}")
        headers = self._http_headers()
        resp = httpx.get(
            "https://open.feishu.cn/open-apis/task/v2/tasks",
            headers=headers,
            params={"tasklist_guid": tasklist_guid, "page_size": page_size},
            timeout=30.0,
        )
        data = resp.json()
        if self.is_auth_invalid_error(data.get("code", -1)):
            raise self._auth_invalid_error()
        self._diag(f"飞书 tasks 响应: tasklist_guid={tasklist_guid}, status={resp.status_code}, items={len(data.get('data', {}).get('items', []))}")
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        items = []
        for task in data.get("data", {}).get("items", []):
            is_completed = bool(task.get("completed_at")) and task.get("completed_at") != "0"
            if not include_completed and is_completed:
                continue
            due_str = ""
            due = task.get("due")
            if due and due.get("timestamp") and int(due["timestamp"]) > 0:
                due_str = datetime.fromtimestamp(int(due["timestamp"]) // 1000).strftime("%Y-%m-%d %H:%M")
            items.append({
                "task_id": task.get("guid", ""),
                "summary": task.get("summary", ""),
                "description": task.get("description", ""),
                "due_date": due_str,
                "completed": is_completed,
                "created_at": str(task.get("created_at", "")),
            })
        return items

    def get_task(self, task_guid: str) -> dict | None:
        req = GetTaskRequest.builder().task_guid(task_guid).build()
        try:
            resp = self._get_client().task.v2.task.get(req, self._build_option())
            if not resp.success():
                return None
            t = resp.data.task if resp.data else None
            if not t:
                return None
            return {
                "task_id": t.guid or "",
                "summary": t.summary or "",
                "description": t.description or "",
                "due_date": _due_str(t.due),
                "completed": t.completed_at is not None and str(t.completed_at).strip() != "",
            }
        except FeishuError:
            return None

    def is_authenticated(self) -> bool:
        return self._config.get("feishu_user_access_token") is not None

    def store_tokens(self, access_token: str, refresh_token: str, expires_in: int = 0):
        self._config.set("feishu_user_access_token", access_token)
        self._config.set("feishu_refresh_token", refresh_token)
        if expires_in > 0:
            self._config.set("feishu_token_expires_at", str(int(time.time()) + expires_in))

    def invalidate_token(self):
        self._config.delete("feishu_user_access_token")
        self._config.delete("feishu_refresh_token")
        self._config.delete("feishu_token_expires_at")
        self._client = None

    def _app_credentials(self) -> tuple[str, str]:
        app_id = self._config.get("feishu_app_id") or ""
        app_secret = self._config.get("feishu_app_secret") or ""
        if not app_id or not app_secret:
            raise FeishuError(-1, "飞书应用凭证未配置")
        return app_id, app_secret

    def start_oauth(self):
        app_id, _ = self._app_credentials()
        port = self._start_callback_server(8888)
        redirect_uri = f"http://127.0.0.1:{port}/oauth/callback"
        self._oauth_redirect_uri = redirect_uri
        state = "feishu_" + app_id[:8]
        params = {
            "app_id": app_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "scope": "calendar:calendar:readonly task:task:readonly offline_access",
        }
        url = f"https://open.feishu.cn/open-apis/authen/v1/authorize?{urllib.parse.urlencode(params)}"
        webbrowser.open(url)
        self._logger.info(f"OAuth 授权页面已打开，等待回调 (端口 {port})")

    def _start_callback_server(self, port: int = 8888) -> int:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        for attempt in range(5):
            try:
                s.bind(("127.0.0.1", port + attempt))
                break
            except OSError:
                continue
        else:
            s.close()
            self._logger.error(f"无法绑定回调端口 {port}-{port+4}")
            return 0
        s.listen(1)
        actual_port = s.getsockname()[1]
        client_ref = self

        def _serve():
            s.settimeout(120)
            try:
                conn, addr = s.accept()
                data = conn.recv(4096).decode(errors="replace")
                request_line = data.split("\r\n")[0] if data else ""
                parts = request_line.split(" ")
                path = parts[1] if len(parts) > 1 else "/"
                parsed = urllib.parse.urlparse(path)
                qs = urllib.parse.parse_qs(parsed.query)
                code = qs.get("code", [None])[0]
                if code:
                    try:
                        client_ref._exchange_code(code)
                        body = json.dumps({"status": "ok", "message": "authorization complete"})
                        status = "200 OK"
                        client_ref._logger.info("OAuth 授权成功")
                    except FeishuError as e:
                        body = json.dumps({"status": "error", "message": str(e)})
                        status = "400 Bad Request"
                        client_ref._logger.error(f"OAuth token 交换失败: {e}")
                else:
                    body = json.dumps({"status": "error", "message": "no code parameter"})
                    status = "400 Bad Request"
                response = f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n{body}"
                conn.sendall(response.encode())
                conn.close()
            except socket.timeout:
                client_ref._logger.error("OAuth 回调超时（2分钟未收到请求）")
            except Exception as e:
                client_ref._logger.error(f"回调服务异常: {e}")
                body = json.dumps({"status": "error", "message": str(e)})
                response = f"HTTP/1.1 500 Internal Server Error\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n{body}"
                try:
                    conn.sendall(response.encode())
                    conn.close()
                except Exception:
                    pass
            finally:
                s.close()

        threading.Thread(target=_serve, daemon=True).start()
        return actual_port

    def _exchange_code(self, code: str):
        app_id, app_secret = self._app_credentials()
        resp = httpx.post(
            "https://open.feishu.cn/open-apis/authen/v2/oauth/token",
            json={
                "grant_type": "authorization_code",
                "client_id": app_id,
                "client_secret": app_secret,
                "code": code,
                "redirect_uri": self._oauth_redirect_uri,
            },
            timeout=30.0,
        )
        data = resp.json()
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        inner = data.get("data", data)
        self.store_tokens(
            inner.get("access_token", ""),
            inner.get("refresh_token", ""),
            inner.get("expires_in", 0),
        )

    def _refresh_access_token(self):
        app_id, app_secret = self._app_credentials()
        refresh_token = self._config.get("feishu_refresh_token")
        if not refresh_token and self._config.consume_invalid_key("feishu_refresh_token"):
            self.invalidate_token()
            raise self._auth_invalid_error()
        if not refresh_token:
            raise self._auth_invalid_error()
        resp = httpx.post(
            "https://open.feishu.cn/open-apis/authen/v2/oauth/token",
            json={
                "grant_type": "refresh_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "refresh_token": refresh_token,
            },
            timeout=30.0,
        )
        data = resp.json()
        if self.is_auth_invalid_error(data.get("code", -1)):
            raise self._auth_invalid_error()
        if resp.status_code != 200 or data.get("code", -1) != 0:
            raise FeishuError(data.get("code", resp.status_code), data.get("msg", resp.text))
        inner = data.get("data", data)
        self.store_tokens(
            inner.get("access_token", ""),
            inner.get("refresh_token", ""),
            inner.get("expires_in", 0),
        )
def _time_info_str(ti) -> str:
    if ti is None:
        return ""
    date = getattr(ti, "date", None)
    if date:
        return str(date)
    ts = getattr(ti, "timestamp", None)
    if ts:
        return str(ts)
    return ""


def _due_str(due) -> str:
    if due is None:
        return ""
    ts = getattr(due, "timestamp", None)
    if ts and ts > 0:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
    return ""


def human_message(code: int, raw_msg: str) -> str:
    if code == 99991663:
        return f"凭证无效：App ID 或 App Secret 错误，请检查后重试\n({code}: {raw_msg})"
    if code == 99991664:
        return f"应用未启用或未获得用户授权，请在飞书管理后台确认\n({code}: {raw_msg})"
    if code == 99991672:
        import re
        scopes = re.findall(r"\[([^\]]+)\]", raw_msg)
        scope_text = scopes[0] if scopes else ""
        return f"权限不足，请前往飞书开放平台开通以下权限：\n{scope_text}\n({code})"
    if code == 99992402:
        return f"请求参数不符合 API 要求，请联系开发者\n({code}: {raw_msg})"
    return f"[{code}] {raw_msg}"
