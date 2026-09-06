from __future__ import annotations

import hashlib
import json
from datetime import datetime

from src.services.feishu_client import FeishuClient, FeishuError
from src.services.zectrix_client import ZectrixClient, ZectrixError
from src.utils.logger import get_logger


class SyncEngine:
    def __init__(self):
        self._feishu = FeishuClient.instance()
        self._zectrix = ZectrixClient()
        self._logger = get_logger()
        self._delete_unlinked_todos = True

    @property
    def delete_unlinked_todos(self) -> bool:
        return self._delete_unlinked_todos

    def set_delete_unlinked_todos(self, enabled: bool):
        self._delete_unlinked_todos = enabled

    @staticmethod
    def _raise_zectrix_sync_errors(errors: list[str]):
        if not errors:
            return
        lines = [f"极趣同步过程中发生 {len(errors)} 个错误："]
        for idx, error in enumerate(errors[:3], start=1):
            lines.append(f"{idx}. {error}")
        if len(errors) > 3:
            lines.append("更多详情请查看日志。")
        raise ZectrixError(-1, "\n".join(lines))

    @staticmethod
    def _parse_schedule_datetime(value: str) -> datetime | None:
        if not value:
            return None
        try:
            if value.isdigit():
                return datetime.fromtimestamp(int(value))
            if len(value) == 10 and value[4] == "-" and value[7] == "-":
                return datetime.fromisoformat(f"{value} 08:00")
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    def _is_overdue_task(self, task: dict) -> bool:
        due_at = self._parse_schedule_datetime(task.get("due_date", ""))
        return due_at is not None and due_at < datetime.now()

    def _is_expired_event(self, event: dict) -> bool:
        end_at = self._parse_schedule_datetime(event.get("end_time", ""))
        return end_at is not None and end_at < datetime.now()

    def _todo_due_fields(self, item: dict) -> tuple[str, str]:
        if item["source_type"] == "calendar_event":
            schedule_at = self._parse_schedule_datetime(item.get("start_time", ""))
        else:
            schedule_at = self._parse_schedule_datetime(item.get("due_date", ""))
        if schedule_at is None:
            return "", ""
        return schedule_at.strftime("%Y-%m-%d"), schedule_at.strftime("%H:%M")

    def _find_existing_todo_on_device(self, device_id: str, item: dict) -> int | None:
        title = item["summary"]
        due_date, due_time = self._todo_due_fields(item)
        todos = self._zectrix.list_todos(device_id=device_id)

        for todo in todos:
            if todo.get("title", "") != title:
                continue
            if todo.get("dueDate", "") != due_date:
                continue
            if todo.get("dueTime", "") != due_time:
                continue
            return todo.get("id")
        return None

    def run_full_sync(self, sync_days: int = 3) -> dict:
        self._logger.info("Starting full sync (two-phase)")
        total = {"devices": 0, "created": 0, "updated": 0, "deleted": 0}

        # Phase 1: Feishu to DB
        try:
            self._fetch_from_feishu(sync_days=sync_days)
        except Exception:
            self._logger.exception("Phase 1 sync failed")
            raise

        # Phase 2: DB to Zectrix
        try:
            count = self._push_to_zectrix()
            total["created"] = count.get("created", 0)
            total["updated"] = count.get("updated", 0)
            total["deleted"] = count.get("deleted", 0)
        except Exception:
            self._logger.exception("Phase 2 sync failed")
            raise

        # Count devices
        try:
            devices = self._zectrix.list_devices()
            total["devices"] = len(devices)
        except Exception:
            pass

        self._logger.info(
            f"Sync complete: {total['devices']} devices, created {total['created']} updated {total['updated']} deleted {total['deleted']}"
        )

        return total

    def _fetch_from_feishu(self, sync_days: int = 3):
        from src.config import SecureConfig
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        config = SecureConfig.instance()
        app_id = config.get("feishu_app_id") or "default"
        configured_api_key = config.get("zectrix_api_key")
        api_key = configured_api_key or "default"
        self._logger.info(
            f"Phase 1 读取 zectrix_api_key: {'存在' if configured_api_key else '缺失'}"
        )

        # Fetch tasks
        active_task_ids = []
        try:
            tasks = self._feishu.list_all_incomplete_tasks()
            for t in tasks:
                if self._is_overdue_task(t):
                    continue
                content = json.dumps(t, sort_keys=True)
                content_hash = hashlib.sha256(content.encode()).hexdigest()
                active_task_ids.append(t["task_id"])
                item = {
                    "feishu_id": t["task_id"],
                    "source_type": "task",
                    "source_list_id": t.get("tasklist_id", ""),
                    "feishu_app_id": app_id,
                    "summary": t["summary"],
                    "description": t.get("description", ""),
                    "start_time": "",
                    "end_time": "",
                    "due_date": t.get("due_date", ""),
                    "location": "",
                    "completed": 1 if t.get("completed") else 0,
                    "completed_at": t.get("completed_at", ""),
                    "content_hash": content_hash,
                    "zectrix_api_key": api_key,
                }
                store.upsert(item)
            active_ids_for_orphan = active_task_ids if active_task_ids else ["__none__"]
            store.mark_orphaned(active_ids_for_orphan, "task", app_id)
        except FeishuError as e:
            if self._feishu.is_auth_invalid_error(e.code):
                self._logger.exception(
                    "Phase 1: Feishu auth invalid while fetching tasks"
                )
                raise
            self._logger.exception("Phase 1: Failed to fetch tasks from Feishu")
        except Exception:
            self._logger.exception("Phase 1: Failed to fetch tasks from Feishu")

        # Fetch calendar events
        active_event_ids = []
        try:
            events = self._feishu.list_all_calendar_events(sync_days=sync_days)
            for ev in events:
                if self._is_expired_event(ev):
                    continue
                content = json.dumps(ev, sort_keys=True)
                content_hash = hashlib.sha256(content.encode()).hexdigest()
                active_event_ids.append(ev["event_id"])
                item = {
                    "feishu_id": ev["event_id"],
                    "source_type": "calendar_event",
                    "source_list_id": ev.get("calendar_id", ""),
                    "feishu_app_id": app_id,
                    "summary": ev["summary"],
                    "description": ev.get("description", ""),
                    "start_time": ev.get("start_time", ""),
                    "end_time": ev.get("end_time", ""),
                    "due_date": "",
                    "location": ev.get("location", ""),
                    "completed": 0,
                    "completed_at": "",
                    "content_hash": content_hash,
                    "zectrix_api_key": api_key,
                }
                store.upsert(item)
            active_ids_for_orphan = (
                active_event_ids if active_event_ids else ["__none__"]
            )
            store.mark_orphaned(active_ids_for_orphan, "calendar_event", app_id)
        except FeishuError as e:
            if self._feishu.is_auth_invalid_error(e.code):
                self._logger.exception(
                    "Phase 1: Feishu auth invalid while fetching calendar events"
                )
                raise
            self._logger.exception(
                "Phase 1: Failed to fetch calendar events from Feishu"
            )
        except Exception:
            self._logger.exception(
                "Phase 1: Failed to fetch calendar events from Feishu"
            )

    def _push_to_zectrix(self) -> dict:
        from src.config import SecureConfig
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        config = SecureConfig.instance()
        configured_api_key = config.get("zectrix_api_key")
        api_key = configured_api_key or "default"
        self._logger.info(
            f"Phase 2 读取 zectrix_api_key: {'存在' if configured_api_key else '缺失'}"
        )

        result = {"created": 0, "updated": 0, "deleted": 0}
        zectrix_errors: list[str] = []

        try:
            devices = self._zectrix.list_devices()
        except ZectrixError as e:
            self._logger.exception("Phase 2: Failed to list devices")
            raise ZectrixError(
                e.code, f"获取设备列表失败：[{e.code}] {e.message}"
            ) from e

        device_count = len(devices)
        items_to_push = store.get_items_for_push(api_key)
        orphaned = [
            it
            for it in store.get_items_for_sync(api_key)
            if it["sync_status"] in {"orphaned", "completed_pending_cleanup"}
        ]

        for device in devices:
            device_id = device.get("deviceId", "")
            for item in items_to_push:
                if item["sync_status"] not in ("new", "updated"):
                    continue
                try:
                    title = item["summary"]
                    description = item.get("description", "")
                    due_date, due_time = self._todo_due_fields(item)
                    mapping = mapping_store.get_mapping(
                        item["source_type"], item["feishu_id"], device_id
                    )
                    zectrix_id = mapping["zectrix_todo_id"] if mapping else None

                    if (
                        zectrix_id is None
                        and device_count == 1
                        and item.get("zectrix_todo_id") is not None
                    ):
                        zectrix_id = item["zectrix_todo_id"]
                        mapping_store.upsert_mapping(
                            item["source_type"],
                            item["feishu_id"],
                            device_id,
                            zectrix_id,
                            item["content_hash"],
                        )

                    if zectrix_id is None:
                        try:
                            zectrix_id = self._find_existing_todo_on_device(
                                device_id, item
                            )
                        except ZectrixError as e:
                            self._logger.error(
                                f"List Zectrix todos failed on {device_id}: [{e.code}] {e.message}"
                            )
                            zectrix_errors.append(
                                f"查询设备待办失败：{title} - [{e.code}] {e.message}"
                            )
                            continue
                        if zectrix_id is not None:
                            mapping_store.upsert_mapping(
                                item["source_type"],
                                item["feishu_id"],
                                device_id,
                                zectrix_id,
                                item["content_hash"],
                            )

                    if zectrix_id is not None:
                        try:
                            self._zectrix.update_todo(
                                zectrix_id,
                                title=title,
                                description=description,
                                dueDate=due_date,
                                dueTime=due_time,
                            )
                            mapping_store.upsert_mapping(
                                item["source_type"],
                                item["feishu_id"],
                                device_id,
                                zectrix_id,
                                item["content_hash"],
                            )
                            result["updated"] += 1
                            self._logger.info(
                                f"Updated Zectrix todo {zectrix_id}: {title}"
                            )
                        except ZectrixError as e:
                            self._logger.error(
                                f"Update Zectrix todo {zectrix_id} failed on {device_id}: [{e.code}] {e.message}"
                            )
                            zectrix_errors.append(
                                f"更新任务失败：{title} - [{e.code}] {e.message}"
                            )
                            continue
                    else:
                        try:
                            zr = self._zectrix.create_todo(
                                device_id=device_id,
                                title=title,
                                description=description,
                                dueDate=due_date,
                                dueTime=due_time,
                            )
                            zectrix_id = zr.get("id")
                            if zectrix_id is None:
                                self._logger.error(
                                    f"Create returned null ID for item {item['feishu_id']} on {device_id}"
                                )
                                continue
                            mapping_store.upsert_mapping(
                                item["source_type"],
                                item["feishu_id"],
                                device_id,
                                zectrix_id,
                                item["content_hash"],
                            )
                            result["created"] += 1
                            self._logger.info(
                                f"Created Zectrix todo {zectrix_id}: {title}"
                            )
                        except ZectrixError as e:
                            self._logger.error(
                                f"Create Zectrix todo failed for {item['feishu_id']} on {device_id}: [{e.code}] {e.message}"
                            )
                            zectrix_errors.append(
                                f"创建任务失败：{title} - [{e.code}] {e.message}"
                            )
                            continue

                    if device_count == 1:
                        store.mark_synced(
                            item["feishu_id"],
                            item["source_type"],
                            item.get("feishu_app_id", "default"),
                            zectrix_todo_id=zectrix_id,
                        )
                    else:
                        store.mark_synced(
                            item["feishu_id"],
                            item["source_type"],
                            item.get("feishu_app_id", "default"),
                        )
                except Exception:
                    self._logger.exception(
                        f"Push failed for item {item.get('feishu_id')} on device {device_id}"
                    )

        for item in orphaned:
            mappings = mapping_store.list_mappings_for_item(
                item["source_type"], item["feishu_id"]
            )
            if not mappings and device_count == 1:
                device_id = devices[0].get("deviceId", "")
                zectrix_id = item.get("zectrix_todo_id")
                if zectrix_id is None:
                    try:
                        zectrix_id = self._find_existing_todo_on_device(device_id, item)
                    except ZectrixError as e:
                        self._logger.error(
                            f"List Zectrix todos failed on {device_id}: [{e.code}] {e.message}"
                        )
                        zectrix_errors.append(
                            f"查询设备待办失败：{item['summary']} - [{e.code}] {e.message}"
                        )
                        continue
                if zectrix_id is not None:
                    mappings = [{"device_id": device_id, "zectrix_todo_id": zectrix_id}]
            for mapping in mappings:
                try:
                    self._zectrix.delete_todo(mapping["zectrix_todo_id"])
                    mapping_store.delete_mapping(
                        item["source_type"], item["feishu_id"], mapping["device_id"]
                    )
                    result["deleted"] += 1
                    self._logger.info(
                        f"Deleted orphaned Zectrix todo {mapping['zectrix_todo_id']}: {item['summary']}"
                    )
                except ZectrixError as e:
                    self._logger.error(
                        f"Delete Zectrix todo {mapping['zectrix_todo_id']} failed: [{e.code}] {e.message}"
                    )
                    zectrix_errors.append(
                        f"删除任务失败：{item['summary']} - [{e.code}] {e.message}"
                    )
                except Exception:
                    self._logger.exception(
                        f"Delete failed for item {item.get('feishu_id')}"
                    )

        for mapping in mapping_store.list_dangling_calendar_mappings():
            todo_id = mapping.get("zectrix_todo_id")
            if todo_id is None:
                continue
            try:
                self._zectrix.delete_todo(todo_id)
                mapping_store.delete_mapping(
                    mapping["feishu_ref_type"],
                    mapping["feishu_ref_id"],
                    mapping["device_id"],
                )
                result["deleted"] += 1
                self._logger.info(f"Deleted dangling Zectrix calendar todo {todo_id}")
            except ZectrixError as e:
                if e.code == 500 and "待办不存在" in e.message:
                    mapping_store.delete_mapping(
                        mapping["feishu_ref_type"],
                        mapping["feishu_ref_id"],
                        mapping["device_id"],
                    )
                    result["deleted"] += 1
                    self._logger.info(
                        f"Cleared dangling Zectrix calendar mapping for missing todo {todo_id}"
                    )
                    continue
                self._logger.error(
                    f"Delete dangling Zectrix todo {todo_id} failed: [{e.code}] {e.message}"
                )
                zectrix_errors.append(f"删除遗留日程失败：[{e.code}] {e.message}")

        if self._delete_unlinked_todos:
            for device in devices:
                device_id = device.get("deviceId", "")
                linked_todo_ids = {
                    mapping["zectrix_todo_id"]
                    for mapping in mapping_store.list_mappings_for_device(device_id)
                    if mapping.get("zectrix_todo_id") is not None
                }
                try:
                    todos = self._zectrix.list_todos(device_id=device_id)
                except ZectrixError as e:
                    self._logger.error(
                        f"List Zectrix todos failed on {device_id}: [{e.code}] {e.message}"
                    )
                    zectrix_errors.append(f"查询设备待办失败：[{e.code}] {e.message}")
                    continue
                for todo in todos:
                    todo_id = todo.get("id")
                    if todo_id is None or todo_id in linked_todo_ids:
                        continue
                    try:
                        self._zectrix.delete_todo(todo_id)
                        result["deleted"] += 1
                        self._logger.info(
                            f"Deleted unlinked Zectrix todo {todo_id} on {device_id}"
                        )
                    except ZectrixError as e:
                        self._logger.error(
                            f"Delete unlinked Zectrix todo {todo_id} failed: [{e.code}] {e.message}"
                        )
                        zectrix_errors.append(
                            f"删除未关联待办失败：[{e.code}] {e.message}"
                        )

        store.delete_orphaned_items(api_key)
        self._raise_zectrix_sync_errors(zectrix_errors)
        return result
