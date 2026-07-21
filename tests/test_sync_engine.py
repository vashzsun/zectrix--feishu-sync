from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch, call

import pytest

from src.services.sync_engine import SyncEngine
from src.services.zectrix_client import ZectrixError
from src.services.feishu_client import FeishuError


class TestSyncEngine:
    @pytest.fixture(autouse=True)
    def setup(self, temp_db_path):
        from src.models.database import init_db, close_db

        init_db(str(temp_db_path))
        self.db_path = temp_db_path
        yield
        close_db()

    def _seed_devices(self):
        from src.models.database import get_connection

        conn = get_connection()
        conn.execute(
            "INSERT INTO device_mappings(device_id, device_alias, calendar_token, task_list_id, calendar_page_id, task_page_id, enabled) "
            "VALUES(?, ?, ?, ?, ?, ?, 1)",
            ("AA:BB:CC", "test_device", "cal_001", "", "1", "2"),
        )
        conn.execute(
            "INSERT INTO device_mappings(device_id, device_alias, calendar_token, task_list_id, enabled) "
            "VALUES(?, ?, ?, ?, 1)",
            ("DD:EE:FF", "task_device", "", "tasklist_001"),
        )
        conn.execute(
            "INSERT INTO device_mappings(device_id, device_alias, calendar_token, task_list_id, enabled) "
            "VALUES(?, ?, ?, ?, 0)",
            (
                "DE:AD:BE:EF",
                "disabled_device",
                "cal_002",
                "",
            ),
        )
        conn.commit()

    def test_fetch_from_feishu_stores_items(self):
        future_start = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
        future_end = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")

        engine = SyncEngine()
        task_due = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = [
                {
                    "task_id": "t_001",
                    "summary": "Write code",
                    "description": "",
                    "due_date": task_due,
                    "completed": False,
                    "completed_at": None,
                    "tasklist_id": "tl_1",
                    "tasklist_name": "My Tasks",
                }
            ]
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = [
                    {
                        "event_id": "ev_001",
                        "summary": "Meeting",
                        "description": "",
                        "start_time": future_start,
                        "end_time": future_end,
                        "location": "Room 3",
                        "status": "confirmed",
                        "calendar_id": "cal_1",
                        "calendar_summary": "Work",
                    }
                ]
                engine._fetch_from_feishu()
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        task = store.get_by_feishu_id("t_001", "task", "default")
        assert task is not None
        assert task["summary"] == "Write code"
        assert task["sync_status"] == "new"
        event = store.get_by_feishu_id("ev_001", "calendar_event", "default")
        assert event is not None
        assert event["summary"] == "Meeting"
        assert event["sync_status"] == "new"

    def test_fetch_from_feishu_detects_changes(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "t_001",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Old title",
                "content_hash": "old_hash",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = [
                {
                    "task_id": "t_001",
                    "summary": "New title",
                    "description": "",
                    "due_date": "",
                    "completed": False,
                    "completed_at": None,
                    "tasklist_id": "tl_1",
                    "tasklist_name": "My Tasks",
                }
            ]
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = []
                engine._fetch_from_feishu()
        result = store.get_by_feishu_id("t_001", "task", "default")
        assert result["summary"] == "New title"
        assert result["sync_status"] == "updated"

    def test_fetch_from_feishu_stores_items_for_non_default_zectrix_key(self):
        from src.config import SecureConfig
        from src.models.feishu_items import FeishuItemStore

        config = SecureConfig.instance()
        config.set("zectrix_api_key", "zt_real_key")
        config.set("feishu_app_id", "cli_real_app")

        engine = SyncEngine()
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = [
                {
                    "task_id": "t_real_001",
                    "summary": "Write code",
                    "description": "",
                    "due_date": (datetime.now() + timedelta(days=1)).strftime(
                        "%Y-%m-%d"
                    ),
                    "completed": False,
                    "completed_at": None,
                    "tasklist_id": "tl_1",
                    "tasklist_name": "My Tasks",
                }
            ]
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = []
                engine._fetch_from_feishu()

        store = FeishuItemStore()
        tasks = [
            it
            for it in store.get_items_for_sync("zt_real_key")
            if it["source_type"] == "task"
        ]
        rows = store.list_active_items_for_ui("zt_real_key")

        assert len(tasks) == 1
        assert tasks[0]["summary"] == "Write code"
        assert len(rows) == 1
        assert rows[0]["summary"] == "Write code"

    def test_fetch_from_feishu_marks_completed_tasks_pending_cleanup(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "t_orphan",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Will go away",
                "content_hash": "hash",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = []
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = []
                engine._fetch_from_feishu()
        result = store.get_by_feishu_id("t_orphan", "task", "default")
        assert result["sync_status"] == "completed_pending_cleanup"

    def test_fetch_from_feishu_marks_overdue_tasks_pending_cleanup(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        due_date = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M")
        store.upsert(
            {
                "feishu_id": "t_overdue",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Overdue task",
                "content_hash": "hash",
                "due_date": due_date,
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(
            engine._feishu,
            "list_all_incomplete_tasks",
            return_value=[
                {
                    "task_id": "t_overdue",
                    "summary": "Overdue task",
                    "description": "",
                    "due_date": due_date,
                    "completed": False,
                    "completed_at": None,
                    "tasklist_id": "tl_1",
                    "tasklist_name": "My Tasks",
                }
            ],
        ):
            with patch.object(
                engine._feishu, "list_all_calendar_events", return_value=[]
            ):
                engine._fetch_from_feishu()

        task = store.get_by_feishu_id("t_overdue", "task", "default")
        assert task["sync_status"] == "completed_pending_cleanup"

    def test_fetch_from_feishu_passes_sync_days_to_calendar_fetch(self):
        engine = SyncEngine()
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = []
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = []
                engine._fetch_from_feishu(sync_days=9)
        mock_events.assert_called_once_with(sync_days=9)

    def test_fetch_from_feishu_raises_auth_invalid_and_stops_before_calendar_fetch(
        self,
    ):
        engine = SyncEngine()
        with patch.object(
            engine._feishu,
            "list_all_incomplete_tasks",
            side_effect=FeishuError(-2, "本地授权已失效，需要重新授权"),
        ):
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                with pytest.raises(FeishuError) as exc:
                    engine._fetch_from_feishu(sync_days=9)

        assert exc.value.code == -2
        mock_events.assert_not_called()

    def test_run_full_sync_stops_before_phase2_when_task_fetch_fails(self):
        engine = SyncEngine()
        with patch.object(
            engine,
            "_fetch_from_feishu",
            side_effect=FeishuError(-1, "飞书任务刷新超时"),
        ):
            with patch.object(engine, "_push_to_zectrix") as mock_push:
                with pytest.raises(FeishuError, match="飞书任务刷新超时"):
                    engine.run_full_sync(sync_days=3)
        mock_push.assert_not_called()

        engine = SyncEngine()
        with patch.object(engine, "_fetch_from_feishu") as mock_fetch:
            mock_fetch.return_value = None
            with patch.object(
                engine,
                "_push_to_zectrix",
                side_effect=ZectrixError(-1, "获取设备列表失败：[-1] 网络错误"),
            ):
                with pytest.raises(ZectrixError, match="网络错误"):
                    engine.run_full_sync(sync_days=3)

        from src.models.sync_mapping import SyncMappingStore

        task_due = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        event_start = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d 09:30")
        event_end = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d 10:30")
        engine = SyncEngine()
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = [
                {
                    "task_id": "t_reset",
                    "summary": "Reset task",
                    "description": "task desc",
                    "due_date": task_due,
                    "completed": False,
                    "completed_at": None,
                    "tasklist_id": "tl_1",
                    "tasklist_name": "My Tasks",
                }
            ]
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = [
                    {
                        "event_id": "ev_reset",
                        "summary": "Reset event",
                        "description": "event desc",
                        "start_time": event_start,
                        "end_time": event_end,
                        "location": "",
                        "status": "confirmed",
                        "calendar_id": "cal_1",
                        "calendar_summary": "Work",
                    }
                ]
                with patch.object(engine._zectrix, "list_devices") as mock_devices:
                    mock_devices.return_value = [{"deviceId": "AA:BB:CC"}]
                    with patch.object(engine._zectrix, "list_todos") as mock_todos:
                        mock_todos.return_value = [
                            {
                                "id": 501,
                                "title": "Reset task",
                                "dueDate": task_due,
                                "dueTime": "08:00",
                            },
                            {
                                "id": 601,
                                "title": "Reset event",
                                "dueDate": task_due,
                                "dueTime": "09:30",
                            },
                        ]
                        with patch.object(
                            engine._zectrix, "create_todo"
                        ) as mock_create:
                            with patch.object(
                                engine._zectrix, "update_todo"
                            ) as mock_update:
                                with patch.object(
                                    engine._zectrix, "delete_todo"
                                ) as mock_delete:
                                    result = engine.run_full_sync(sync_days=3)
        mock_create.assert_not_called()
        mock_delete.assert_not_called()
        assert mock_update.call_count == 2
        assert (
            call(
                501,
                title="Reset task",
                description="task desc",
                dueDate=task_due,
                dueTime="08:00",
            )
            in mock_update.call_args_list
        )
        assert (
            call(
                601,
                title="Reset event",
                description="event desc",
                dueDate=task_due,
                dueTime="09:30",
            )
            in mock_update.call_args_list
        )
        mapping_store = SyncMappingStore()
        assert (
            mapping_store.get_mapping("task", "t_reset", "AA:BB:CC")["zectrix_todo_id"]
            == 501
        )
        assert (
            mapping_store.get_mapping("calendar_event", "ev_reset", "AA:BB:CC")[
                "zectrix_todo_id"
            ]
            == 601
        )

    def test_run_full_sync_deletes_past_orphaned_event_from_zectrix(self):
        """An event with past end_time that was deleted in Feishu must still
        be pushed as a delete to Zectrix, not prematurely removed from cache."""
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "ev_past_deleted",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "past event",
                "content_hash": "hash1",
                "start_time": "1700000000",
                "end_time": "1700003600",
                "due_date": "",
                "description": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
                "zectrix_todo_id": 88,
            }
        )
        store.mark_synced(
            "ev_past_deleted", "calendar_event", "default", zectrix_todo_id=88
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(engine._feishu, "list_all_incomplete_tasks") as mock_tasks:
            mock_tasks.return_value = []
            with patch.object(
                engine._feishu, "list_all_calendar_events"
            ) as mock_events:
                mock_events.return_value = []
                with patch.object(engine._zectrix, "list_devices") as mock_devices:
                    mock_devices.return_value = [{"deviceId": "AA:BB:CC"}]
                    with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                        with patch.object(
                            engine._zectrix, "create_todo"
                        ) as mock_create:
                            with patch.object(
                                engine._zectrix, "update_todo"
                            ) as mock_update:
                                engine.run_full_sync(sync_days=3)
        result = store.get_by_feishu_id("ev_past_deleted", "calendar_event", "default")
        assert result is None
        mock_delete.assert_called_once_with(88)
        mock_create.assert_not_called()
        mock_update.assert_not_called()

        mock_create.assert_not_called()
        mock_update.assert_not_called()

    def test_run_full_sync_deletes_expired_event_returned_by_feishu(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        start_time = (datetime.now() - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
        end_time = (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M")
        store.upsert(
            {
                "feishu_id": "ev_ended",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "Ended event",
                "content_hash": "hash1",
                "start_time": start_time,
                "end_time": end_time,
                "due_date": "",
                "description": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("ev_ended", "calendar_event", "default", zectrix_todo_id=88)
        mapping_store.upsert_mapping(
            "calendar_event", "ev_ended", "AA:BB:CC", 88, "hash1"
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        event = {
            "event_id": "ev_ended",
            "summary": "Ended event",
            "description": "",
            "start_time": start_time,
            "end_time": end_time,
            "location": "",
            "status": "confirmed",
            "calendar_id": "cal_1",
            "calendar_summary": "Work",
        }
        with patch.object(engine._feishu, "list_all_incomplete_tasks", return_value=[]):
            with patch.object(
                engine._feishu, "list_all_calendar_events", return_value=[event]
            ):
                with patch.object(
                    engine._zectrix,
                    "list_devices",
                    return_value=[{"deviceId": "AA:BB:CC"}],
                ):
                    with patch.object(engine._zectrix, "update_todo") as mock_update:
                        with patch.object(
                            engine._zectrix, "create_todo"
                        ) as mock_create:
                            with patch.object(
                                engine._zectrix, "delete_todo"
                            ) as mock_delete:
                                result = engine.run_full_sync(sync_days=3)

        mock_update.assert_not_called()
        mock_create.assert_not_called()

        assert result["deleted"] == 1
        mock_delete.assert_called_once_with(88)
        assert store.get_by_feishu_id("ev_ended", "calendar_event", "default") is None
        assert mapping_store.list_mappings_for_item("calendar_event", "ev_ended") == []

    def test_push_to_zectrix_deletes_dangling_calendar_mapping(self):
        from src.models.sync_mapping import SyncMappingStore

        mapping_store = SyncMappingStore()
        mapping_store.upsert_mapping(
            "calendar_event", "ev_legacy", "AA:BB:CC", 99, "hash1"
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(
            engine._zectrix, "list_devices", return_value=[{"deviceId": "AA:BB:CC"}]
        ):
            with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                result = engine._push_to_zectrix()

        assert result["deleted"] == 1
        mock_delete.assert_called_once_with(99)
        assert mapping_store.list_mappings_for_item("calendar_event", "ev_legacy") == []

    def test_push_to_zectrix_clears_dangling_mapping_when_todo_is_missing(self):
        from src.models.sync_mapping import SyncMappingStore

        mapping_store = SyncMappingStore()
        mapping_store.upsert_mapping(
            "calendar_event", "ev_missing", "AA:BB:CC", 68893, "hash1"
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(
            engine._zectrix, "list_devices", return_value=[{"deviceId": "AA:BB:CC"}]
        ):
            with patch.object(
                engine._zectrix,
                "delete_todo",
                side_effect=ZectrixError(500, "待办不存在"),
            ) as mock_delete:
                result = engine._push_to_zectrix()

        assert result["deleted"] == 1
        mock_delete.assert_called_once_with(68893)
        assert mapping_store.list_mappings_for_item("calendar_event", "ev_missing") == []

    def test_push_to_zectrix_deletes_unlinked_todos_by_default(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "t_linked",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Linked task",
                "content_hash": "hash1",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("t_linked", "task", "default", zectrix_todo_id=1)
        mapping_store.upsert_mapping("task", "t_linked", "AA:BB:CC", 1, "hash1")
        engine = SyncEngine()
        with patch.object(
            engine._zectrix, "list_devices", return_value=[{"deviceId": "AA:BB:CC"}]
        ):
            with patch.object(
                engine._zectrix, "list_todos", return_value=[{"id": 1}, {"id": 2}]
            ):
                with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                    result = engine._push_to_zectrix()

        assert result["deleted"] == 1
        mock_delete.assert_called_once_with(2)

    def test_push_to_zectrix_keeps_unlinked_todos_when_disabled(self):
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(
            engine._zectrix, "list_devices", return_value=[{"deviceId": "AA:BB:CC"}]
        ):
            with patch.object(engine._zectrix, "list_todos", return_value=[{"id": 2}]):
                with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                    result = engine._push_to_zectrix()

        assert result["deleted"] == 0
        mock_delete.assert_not_called()

    def test_push_to_zectrix_raises_summary_when_zectrix_requests_fail(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "t_fail",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Fail task",
                "content_hash": "hash",
                "due_date": "2026-05-20",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "list_todos") as mock_todos:
                mock_todos.return_value = []
                with patch.object(engine._zectrix, "create_todo") as mock_create:
                    mock_create.side_effect = ZectrixError(401, "API Key 无效")
                    with pytest.raises(
                        ZectrixError, match="极趣同步过程中发生 1 个错误"
                    ) as exc:
                        engine._push_to_zectrix()
        assert "创建任务失败：Fail task - [401] API Key 无效" in str(exc.value)

    def test_push_to_zectrix_creates_device_specific_mappings(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "t_new",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "New task",
                "content_hash": "hash",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [
                {"deviceId": "AA:BB:CC"},
                {"deviceId": "DD:EE:FF"},
            ]
            with patch.object(engine._zectrix, "list_todos") as mock_todos:
                mock_todos.return_value = []
                with patch.object(engine._zectrix, "create_todo") as mock_create:
                    mock_create.side_effect = [{"id": 99}, {"id": 100}]
                    with patch.object(engine._zectrix, "update_todo") as mock_update:
                        with patch.object(
                            engine._zectrix, "delete_todo"
                        ) as mock_delete:
                            engine._push_to_zectrix()
        assert mock_create.call_count == 2
        mock_update.assert_not_called()
        assert (
            mapping_store.get_mapping("task", "t_new", "AA:BB:CC")["zectrix_todo_id"]
            == 99
        )
        assert (
            mapping_store.get_mapping("task", "t_new", "DD:EE:FF")["zectrix_todo_id"]
            == 100
        )
        result = store.get_by_feishu_id("t_new", "task", "default")
        assert result["sync_status"] == "synced"

    def test_push_to_zectrix_reuses_existing_task_by_title_and_due_time(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "t_existing",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Existing task",
                "content_hash": "hash_new",
                "due_date": "2026-05-20",
                "description": "new desc",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "list_todos") as mock_todos:
                mock_todos.return_value = [
                    {
                        "id": 301,
                        "title": "Existing task",
                        "dueDate": "2026-05-20",
                        "dueTime": "08:00",
                    }
                ]
                with patch.object(engine._zectrix, "create_todo") as mock_create:
                    with patch.object(engine._zectrix, "update_todo") as mock_update:
                        with patch.object(
                            engine._zectrix, "delete_todo"
                        ) as mock_delete:
                            engine._push_to_zectrix()
        mock_create.assert_not_called()
        mock_update.assert_called_once_with(
            301,
            title="Existing task",
            description="new desc",
            dueDate="2026-05-20",
            dueTime="08:00",
        )
        assert (
            mapping_store.get_mapping("task", "t_existing", "AA:BB:CC")[
                "zectrix_todo_id"
            ]
            == 301
        )
        result = store.get_by_feishu_id("t_existing", "task", "default")
        assert result["sync_status"] == "synced"
        assert result["zectrix_todo_id"] == 301

    def test_push_to_zectrix_reuses_existing_calendar_event_by_title_and_due_time(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "ev_existing",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "Existing event",
                "content_hash": "hash_event",
                "due_date": "",
                "description": "event desc",
                "start_time": "2026-05-20 09:30",
                "end_time": "2026-05-20 10:30",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "list_todos") as mock_todos:
                mock_todos.return_value = [
                    {
                        "id": 401,
                        "title": "Existing event",
                        "dueDate": "2026-05-20",
                        "dueTime": "09:30",
                    }
                ]
                with patch.object(engine._zectrix, "create_todo") as mock_create:
                    with patch.object(engine._zectrix, "update_todo") as mock_update:
                        with patch.object(
                            engine._zectrix, "delete_todo"
                        ) as mock_delete:
                            engine._push_to_zectrix()
        mock_create.assert_not_called()
        mock_update.assert_called_once_with(
            401,
            title="Existing event",
            description="event desc",
            dueDate="2026-05-20",
            dueTime="09:30",
        )
        assert (
            mapping_store.get_mapping("calendar_event", "ev_existing", "AA:BB:CC")[
                "zectrix_todo_id"
            ]
            == 401
        )
        result = store.get_by_feishu_id("ev_existing", "calendar_event", "default")
        assert result["sync_status"] == "synced"
        assert result["zectrix_todo_id"] == 401

    def test_push_to_zectrix_updates_changed_items_by_device_mapping(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "t_chg",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Changed task",
                "content_hash": "hash",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("t_chg", "task", "default")
        mapping_store.upsert_mapping("task", "t_chg", "AA:BB:CC", 55, "hash")
        store.upsert(
            {
                "feishu_id": "t_chg",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Changed v2",
                "content_hash": "hash2",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "create_todo") as mock_create:
                with patch.object(engine._zectrix, "update_todo") as mock_update:
                    with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                        engine._push_to_zectrix()
        mock_update.assert_called_once_with(
            55, title="Changed v2", description="", dueDate="", dueTime=""
        )
        mock_create.assert_not_called()

    def test_push_to_zectrix_deletes_orphaned_task_found_without_mapping(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "t_legacy",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Legacy completed task",
                "content_hash": "hash",
                "due_date": "2026-05-20",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_orphaned(["__none__"], "task", "default")
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(
            engine._zectrix, "list_devices", return_value=[{"deviceId": "AA:BB:CC"}]
        ):
            with patch.object(
                engine._zectrix,
                "list_todos",
                return_value=[
                    {
                        "id": 77,
                        "title": "Legacy completed task",
                        "dueDate": "2026-05-20",
                        "dueTime": "08:00",
                    }
                ],
            ):
                with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                    result = engine._push_to_zectrix()

        assert result["deleted"] == 1
        mock_delete.assert_called_once_with(77)
        assert store.get_by_feishu_id("t_legacy", "task", "default") is None

    def test_push_to_zectrix_deletes_orphaned_device_mappings(self):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "t_del",
                "source_type": "task",
                "source_list_id": "tl_1",
                "feishu_app_id": "default",
                "summary": "Delete me",
                "content_hash": "hash",
                "due_date": "",
                "description": "",
                "start_time": "",
                "end_time": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("t_del", "task", "default")
        mapping_store.upsert_mapping("task", "t_del", "AA:BB:CC", 77, "hash")
        mapping_store.upsert_mapping("task", "t_del", "DD:EE:FF", 88, "hash")
        store.mark_orphaned(["__none__"], "task", "default")
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [
                {"deviceId": "AA:BB:CC"},
                {"deviceId": "DD:EE:FF"},
            ]
            with patch.object(engine._zectrix, "create_todo") as mock_create:
                with patch.object(engine._zectrix, "update_todo") as mock_update:
                    with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                        engine._push_to_zectrix()
        mock_create.assert_not_called()
        mock_update.assert_not_called()
        assert mock_delete.call_args_list == [call(77), call(88)]
        assert mapping_store.list_mappings_for_item("task", "t_del") == []
        assert store.get_by_feishu_id("t_del", "task", "default") is None

    def test_push_to_zectrix_uses_calendar_start_time_for_due_fields(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        start_time = datetime.now() + timedelta(hours=1)
        end_time = datetime.now() + timedelta(hours=2)
        store.upsert(
            {
                "feishu_id": "ev_new",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "Morning Meeting",
                "content_hash": "hash_event",
                "due_date": "",
                "description": "",
                "start_time": str(int(start_time.timestamp())),
                "end_time": str(int(end_time.timestamp())),
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "list_todos") as mock_todos:
                mock_todos.return_value = []
                with patch.object(engine._zectrix, "create_todo") as mock_create:
                    mock_create.return_value = {"id": 101}
                    with patch.object(engine._zectrix, "update_todo") as mock_update:
                        with patch.object(
                            engine._zectrix, "delete_todo"
                        ) as mock_delete:
                            engine._push_to_zectrix()

        mock_create.assert_called_once_with(
            device_id="AA:BB:CC",
            title="Morning Meeting",
            description="",
            dueDate=start_time.strftime("%Y-%m-%d"),
            dueTime=start_time.strftime("%H:%M"),
        )
        mock_update.assert_not_called()

    def test_push_to_zectrix_updates_calendar_with_start_time_and_all_day_midnight(
        self,
    ):
        from src.models.feishu_items import FeishuItemStore
        from src.models.sync_mapping import SyncMappingStore

        store = FeishuItemStore()
        mapping_store = SyncMappingStore()
        store.upsert(
            {
                "feishu_id": "ev_all_day",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "Day Event",
                "content_hash": "hash_old",
                "due_date": "",
                "description": "",
                "start_time": "2026-05-20",
                "end_time": "2026-05-21",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("ev_all_day", "calendar_event", "default")
        mapping_store.upsert_mapping(
            "calendar_event", "ev_all_day", "AA:BB:CC", 201, "hash_old"
        )
        store.upsert(
            {
                "feishu_id": "ev_all_day",
                "source_type": "calendar_event",
                "source_list_id": "cal_1",
                "feishu_app_id": "default",
                "summary": "Day Event",
                "content_hash": "hash_new",
                "due_date": "",
                "description": "",
                "start_time": "2026-05-20",
                "end_time": "2026-05-21",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "zectrix_api_key": "default",
            }
        )
        engine = SyncEngine()
        engine.set_delete_unlinked_todos(False)
        with patch.object(engine._zectrix, "list_devices") as mock_list:
            mock_list.return_value = [{"deviceId": "AA:BB:CC"}]
            with patch.object(engine._zectrix, "create_todo") as mock_create:
                with patch.object(engine._zectrix, "update_todo") as mock_update:
                    with patch.object(engine._zectrix, "delete_todo") as mock_delete:
                        engine._push_to_zectrix()

        mock_create.assert_not_called()
        mock_update.assert_called_once_with(
            201,
            title="Day Event",
            description="",
            dueDate="2026-05-20",
            dueTime="08:00",
        )
