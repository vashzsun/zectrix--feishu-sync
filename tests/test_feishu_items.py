from __future__ import annotations

from unittest.mock import patch, MagicMock
import pytest
from src.models.feishu_items import FeishuItemStore


class TestFeishuItemStore:
    @pytest.fixture(autouse=True)
    def setup(self, temp_db_path):
        from src.models.database import init_db
        init_db(temp_db_path)
        self.store = FeishuItemStore()
        yield

    def test_upsert_inserts_new_item(self):
        item = {
            "feishu_id": "task_001", "source_type": "task",
            "source_list_id": "list_1", "feishu_app_id": "app_1",
            "summary": "Test task", "description": "desc",
            "start_time": "", "end_time": "", "due_date": "2026-05-14",
            "location": "", "completed": 0, "completed_at": "",
            "content_hash": "abc123", "zectrix_api_key": "key_1",
        }
        self.store.upsert(item)
        result = self.store.get_by_feishu_id("task_001", "task", "app_1")
        assert result is not None
        assert result["summary"] == "Test task"
        assert result["sync_status"] == "new"

    def test_upsert_updates_existing_item(self):
        item = {
            "feishu_id": "task_002", "source_type": "task",
            "source_list_id": "list_1", "feishu_app_id": "app_1",
            "summary": "Old title", "content_hash": "hash1",
            "due_date": "", "description": "", "start_time": "",
            "end_time": "", "location": "", "completed": 0,
            "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(item)
        item["summary"] = "New title"
        item["content_hash"] = "hash2"
        self.store.upsert(item)
        result = self.store.get_by_feishu_id("task_002", "task", "app_1")
        assert result["summary"] == "New title"
        assert result["sync_status"] == "updated"

    def test_mark_orphaned_sets_status(self):
        active = {
            "feishu_id": "task_active", "source_type": "task",
            "source_list_id": "list_1", "feishu_app_id": "app_1",
            "summary": "Active", "content_hash": "hash",
            "due_date": "", "description": "", "start_time": "",
            "end_time": "", "location": "", "completed": 0,
            "completed_at": "", "zectrix_api_key": "key_1",
        }
        gone = {
            "feishu_id": "task_gone", "source_type": "task",
            "source_list_id": "list_1", "feishu_app_id": "app_1",
            "summary": "Gone", "content_hash": "hash",
            "due_date": "", "description": "", "start_time": "",
            "end_time": "", "location": "", "completed": 0,
            "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(active)
        self.store.upsert(gone)
        self.store.mark_orphaned(["task_active"], "task", "app_1")
        active_result = self.store.get_by_feishu_id("task_active", "task", "app_1")
        gone_result = self.store.get_by_feishu_id("task_gone", "task", "app_1")
        assert active_result["sync_status"] == "new"
        assert gone_result["sync_status"] == "completed_pending_cleanup"

    def test_get_items_for_sync_returns_all_active(self):
        items = [
            {"feishu_id": f"t_{i}", "source_type": "task",
             "source_list_id": "l", "feishu_app_id": "app_1",
             "summary": f"Task {i}", "content_hash": f"h{i}",
             "due_date": "", "description": "", "start_time": "",
             "end_time": "", "location": "", "completed": 0,
             "completed_at": "", "zectrix_api_key": "key_1"}
            for i in range(3)
        ]
        for item in items:
            self.store.upsert(item)
        items[0]["summary"] = "Updated"
        items[0]["content_hash"] = "h0_new"
        self.store.upsert(items[0])
        self.store.mark_orphaned(["t_0", "t_1"], "task", "app_1")

        sync_items = self.store.get_items_for_sync("key_1")
        statuses = {it["feishu_id"]: it["sync_status"] for it in sync_items}
        assert statuses["t_0"] == "updated"
        assert statuses["t_1"] == "new"
        assert statuses["t_2"] == "completed_pending_cleanup"

    def test_mark_synced_updates_status_and_timestamp(self):
        item = {
            "feishu_id": "task_004", "source_type": "task",
            "source_list_id": "l", "feishu_app_id": "app_1",
            "summary": "Sync me", "content_hash": "hash",
            "due_date": "", "description": "", "start_time": "",
            "end_time": "", "location": "", "completed": 0,
            "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(item)
        self.store.mark_synced("task_004", "task", "app_1", zectrix_todo_id=42)
        result = self.store.get_by_feishu_id("task_004", "task", "app_1")
        assert result["sync_status"] == "synced"
        assert result["zectrix_todo_id"] == 42
        assert result["last_synced_at"] is not None

    def test_delete_expired_events_removes_old_calendar_events(self):
        from datetime import datetime, timedelta
        past = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        future = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d %H:%M")

        past_item = {
            "feishu_id": "ev_old", "source_type": "calendar_event",
            "source_list_id": "cal_1", "feishu_app_id": "app_1",
            "summary": "Old event", "content_hash": "hash",
            "start_time": past, "end_time": past,
            "due_date": "", "description": "", "location": "",
            "completed": 0, "completed_at": "", "zectrix_api_key": "key_1",
        }
        future_item = {
            "feishu_id": "ev_new", "source_type": "calendar_event",
            "source_list_id": "cal_1", "feishu_app_id": "app_1",
            "summary": "Future event", "content_hash": "hash",
            "start_time": future, "end_time": future,
            "due_date": "", "description": "", "location": "",
            "completed": 0, "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(past_item)
        self.store.upsert(future_item)
        self.store.delete_expired_events()
        past_result = self.store.get_by_feishu_id("ev_old", "calendar_event", "app_1")
        future_result = self.store.get_by_feishu_id("ev_new", "calendar_event", "app_1")
        assert past_result is None
        assert future_result is not None

    def test_delete_expired_events_keeps_future_timestamp_events(self):
        future_ts = "1893456000"
        item = {
            "feishu_id": "ev_future_ts", "source_type": "calendar_event",
            "source_list_id": "cal_1", "feishu_app_id": "app_1",
            "summary": "Future timestamp event", "content_hash": "hash_ts",
            "start_time": future_ts, "end_time": future_ts,
            "due_date": "", "description": "", "location": "",
            "completed": 0, "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(item)
        self.store.delete_expired_events()
        result = self.store.get_by_feishu_id("ev_future_ts", "calendar_event", "app_1")
        assert result is not None

    def test_get_items_for_push_orders_by_time(self):
        now_str = "2026-05-14 09:00"
        later_str = "2026-05-15 10:00"
        items = [
            {"feishu_id": "t_late", "source_type": "task",
             "source_list_id": "l", "feishu_app_id": "app_1",
             "summary": "Late task", "content_hash": "hash",
             "due_date": later_str, "start_time": "",
             "description": "", "end_time": "", "location": "",
             "completed": 0, "completed_at": "", "zectrix_api_key": "key_1"},
            {"feishu_id": "ev_early", "source_type": "calendar_event",
             "source_list_id": "l", "feishu_app_id": "app_1",
             "summary": "Early event", "content_hash": "hash",
             "start_time": now_str, "due_date": "",
             "description": "", "end_time": "", "location": "",
             "completed": 0, "completed_at": "", "zectrix_api_key": "key_1"},
        ]
        for item in items:
            self.store.upsert(item)
        result = self.store.get_items_for_push("key_1")
        assert len(result) == 2
        assert result[0]["feishu_id"] == "ev_early"
        assert result[1]["feishu_id"] == "t_late"

    def test_upsert_marks_completed_task_as_updated(self):
        item = {
            "feishu_id": "task_done", "source_type": "task",
            "source_list_id": "l", "feishu_app_id": "app_1",
            "summary": "Will complete", "content_hash": "hash1",
            "due_date": "", "description": "", "start_time": "",
            "end_time": "", "location": "", "completed": 0,
            "completed_at": "", "zectrix_api_key": "key_1",
        }
        self.store.upsert(item)
        item["completed"] = 1
        item["content_hash"] = "hash2"
        self.store.upsert(item)
        result = self.store.get_by_feishu_id("task_done", "task", "app_1")
        assert result["completed"] == 1
        assert result["sync_status"] == "updated"
