from __future__ import annotations

from datetime import datetime, timedelta

import pytest


class TestFeishuItemsUi:
    @pytest.fixture(autouse=True)
    def setup(self, temp_db_path):
        from src.models.database import close_db, init_db

        init_db(str(temp_db_path))
        yield
        close_db()

    def test_upsert_updates_zectrix_api_key_for_existing_item(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "task_move",
                "source_type": "task",
                "source_list_id": "tl",
                "feishu_app_id": "app_1",
                "summary": "Task Move",
                "description": "",
                "start_time": "",
                "end_time": "",
                "due_date": "2026-05-20",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "same_hash",
                "zectrix_api_key": "old_key",
            }
        )
        store.upsert(
            {
                "feishu_id": "task_move",
                "source_type": "task",
                "source_list_id": "tl",
                "feishu_app_id": "app_1",
                "summary": "Task Move",
                "description": "",
                "start_time": "",
                "end_time": "",
                "due_date": "2026-05-20",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "same_hash",
                "zectrix_api_key": "new_key",
            }
        )

        old_rows = store.get_items_for_sync("old_key")
        new_rows = store.get_items_for_sync("new_key")

        assert old_rows == []
        assert len(new_rows) == 1
        assert new_rows[0]["feishu_id"] == "task_move"

        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        future_start = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")
        future_end = (datetime.now() + timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")

        store.upsert(
            {
                "feishu_id": "task_new",
                "source_type": "task",
                "source_list_id": "tl",
                "feishu_app_id": "default",
                "summary": "Task A",
                "description": "",
                "start_time": "",
                "end_time": "",
                "due_date": "2026-05-20",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h1",
                "zectrix_api_key": "default",
            }
        )
        store.upsert(
            {
                "feishu_id": "event_synced",
                "source_type": "calendar_event",
                "source_list_id": "cal",
                "feishu_app_id": "default",
                "summary": "Event B",
                "description": "",
                "start_time": future_start,
                "end_time": future_end,
                "due_date": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h2",
                "zectrix_api_key": "default",
            }
        )
        store.mark_synced("event_synced", "calendar_event", "default")

        rows = store.list_active_items_for_ui("default")

        assert [row["feishu_id"] for row in rows] == ["task_new", "event_synced"]
        assert rows[0]["status_text"] == "待同步"
        assert rows[1]["status_text"] == "已同步"
        assert rows[0]["source_type_text"] == "任务"
        assert rows[1]["source_type_text"] == "日程"

    def test_list_active_items_for_ui_keeps_completed_pending_cleanup_tasks(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        store.upsert(
            {
                "feishu_id": "task_orphan",
                "source_type": "task",
                "source_list_id": "tl",
                "feishu_app_id": "default",
                "summary": "Task Orphan",
                "description": "",
                "start_time": "",
                "end_time": "",
                "due_date": "2026-05-21",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h3",
                "zectrix_api_key": "default",
            }
        )
        store.mark_orphaned(["__none__"], "task", "default")

        rows = store.list_active_items_for_ui("default")

        assert len(rows) == 1
        assert rows[0]["status_text"] == "待清理"
        assert rows[0]["note_text"] == "飞书已完成，等待清理"

    def test_list_active_items_for_ui_includes_timestamp_calendar_and_sorts_mixed_items(
        self,
    ):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        event_start = datetime.now() + timedelta(hours=1)
        event_end = datetime.now() + timedelta(hours=2)

        store.upsert(
            {
                "feishu_id": "task_later",
                "source_type": "task",
                "source_list_id": "tl",
                "feishu_app_id": "default",
                "summary": "Task Later",
                "description": "",
                "start_time": "",
                "end_time": "",
                "due_date": (datetime.now() + timedelta(hours=3)).strftime(
                    "%Y-%m-%d %H:%M"
                ),
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h4",
                "zectrix_api_key": "default",
            }
        )
        store.upsert(
            {
                "feishu_id": "event_early",
                "source_type": "calendar_event",
                "source_list_id": "cal",
                "feishu_app_id": "default",
                "summary": "Event Early",
                "description": "",
                "start_time": str(int(event_start.timestamp())),
                "end_time": str(int(event_end.timestamp())),
                "due_date": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h5",
                "zectrix_api_key": "default",
            }
        )

        rows = store.list_active_items_for_ui("default")

        assert [row["feishu_id"] for row in rows] == ["event_early", "task_later"]
        assert rows[0]["source_type_text"] == "日程"
        assert rows[0]["time_text"] == event_start.strftime("%m-%d %H:%M")
        assert rows[1]["time_text"] == (datetime.now() + timedelta(hours=3)).strftime(
            "%m-%d %H:%M"
        )

    def test_list_active_items_for_ui_formats_all_day_calendar_as_midnight(self):
        from src.models.feishu_items import FeishuItemStore

        store = FeishuItemStore()
        start_date = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
        end_date = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
        store.upsert(
            {
                "feishu_id": "event_allday",
                "source_type": "calendar_event",
                "source_list_id": "cal",
                "feishu_app_id": "default",
                "summary": "All Day",
                "description": "",
                "start_time": start_date,
                "end_time": end_date,
                "due_date": "",
                "location": "",
                "completed": 0,
                "completed_at": "",
                "content_hash": "h6",
                "zectrix_api_key": "default",
            }
        )

        rows = store.list_active_items_for_ui("default")

        assert rows[0]["time_text"] == (datetime.now() + timedelta(days=1)).strftime(
            "%m-%d 08:00"
        )
