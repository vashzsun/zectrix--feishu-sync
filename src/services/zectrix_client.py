from __future__ import annotations

import httpx
from typing import Any

from src.config import SecureConfig
from src.utils.logger import get_logger

BASE_URL = "https://cloud.zectrix.com/open/v1"
TIMEOUT = 30.0
REQUEST_RETRIES = 3


class ZectrixError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        self.message = message
        super().__init__(f"[{code}] {message}")


class ZectrixClient:
    def __init__(self):
        self._config = SecureConfig.instance()
        self._logger = get_logger()

    def _get_api_key(self) -> str:
        key = self._config.get("zectrix_api_key")
        if not key:
            raise ZectrixError(-1, "极趣 API Key 未配置，请在设备管理页面设置")
        return key

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        url = f"{BASE_URL}{path}"
        headers = {"X-API-Key": self._get_api_key()}
        if "headers" in kwargs:
            headers.update(kwargs.pop("headers"))
        for attempt in range(REQUEST_RETRIES):
            try:
                resp = httpx.request(method, url, headers=headers, timeout=TIMEOUT, **kwargs)
                resp.raise_for_status()
                data = resp.json()
                code = data.get("code", -1)
                if code != 0:
                    raise ZectrixError(code, data.get("msg", data.get("message", "未知错误")))
                return data.get("data", data)
            except httpx.HTTPStatusError as e:
                raise ZectrixError(e.response.status_code, f"HTTP {e.response.status_code}")
            except httpx.TimeoutException:
                if attempt == REQUEST_RETRIES - 1:
                    raise ZectrixError(-1, "请求超时")
                self._logger.warning(f"极趣请求失败，准备重试 {attempt + 2}/{REQUEST_RETRIES}: {method} {path} - 请求超时")
            except httpx.RequestError as e:
                if attempt == REQUEST_RETRIES - 1:
                    raise ZectrixError(-1, f"网络错误: {e}")
                self._logger.warning(f"极趣请求失败，准备重试 {attempt + 2}/{REQUEST_RETRIES}: {method} {path} - 网络错误: {e}")

    def list_devices(self) -> list[dict]:
        return self._request("GET", "/devices")

    def list_todos(self, device_id: str | None = None, status: int | None = None) -> list[dict]:
        params = {}
        if device_id:
            params["deviceId"] = device_id
        if status is not None:
            params["status"] = status
        return self._request("GET", "/todos", params=params)

    def create_todo(self, device_id: str, title: str, **kwargs) -> dict:
        body = {"deviceId": device_id, "title": title}
        body.update(kwargs)
        return self._request("POST", "/todos", json=body)

    def update_todo(self, todo_id: int, **kwargs) -> dict:
        return self._request("PUT", f"/todos/{todo_id}", json=kwargs)

    def toggle_todo_complete(self, todo_id: int) -> dict:
        return self._request("PUT", f"/todos/{todo_id}/complete")

    def delete_todo(self, todo_id: int) -> dict:
        return self._request("DELETE", f"/todos/{todo_id}")

    def push_text(self, device_id: str, text: str, font_size: int = 20, page_id: str | None = None) -> dict:
        body = {"text": text, "fontSize": font_size}
        if page_id:
            body["pageId"] = page_id
        return self._request("POST", f"/devices/{device_id}/display/text", json=body)

    def push_structured_text(self, device_id: str, title: str = "", body: str = "", page_id: str | None = None) -> dict:
        payload = {}
        if title:
            payload["title"] = title
        if body:
            payload["body"] = body
        if page_id:
            payload["pageId"] = page_id
        return self._request("POST", f"/devices/{device_id}/display/structured-text", json=payload)

    def push_image(self, device_id: str, image_paths: list[str], dither: bool = True, page_id: str | None = None) -> dict:
        import os
        files = []
        opened = []
        try:
            for p in image_paths[:5]:
                f = open(p, "rb")
                opened.append(f)
                files.append(("images", (os.path.basename(p), f, "image/png")))
            data = {"dither": str(dither).lower()}
            if page_id:
                data["pageId"] = page_id
            return self._request("POST", f"/devices/{device_id}/display/image", data=data, files=files)
        finally:
            for f in opened:
                f.close()

    def delete_pages(self, device_id: str, page_id: str | None = None) -> dict:
        path = f"/devices/{device_id}/display/pages/{page_id}" if page_id else f"/devices/{device_id}/display/pages"
        return self._request("DELETE", path)

    def check_connection(self) -> bool:
        try:
            self.list_devices()
            return True
        except ZectrixError:
            return False
