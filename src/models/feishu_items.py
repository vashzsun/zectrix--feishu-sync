from __future__ import annotations

from datetime import datetime
from typing import Any

from src.models.database import get_connection


class FeishuItemStore:
    @staticmethod
    def _row_to_dict(row, cursor):
        if row is None:
            return None
        cols = [desc[0] for desc in cursor.description]
        return dict(zip(cols, row))

    def upsert(self, item: dict[str, Any]):
        conn = get_connection()
        existing = conn.execute(
            "SELECT id, content_hash, sync_status FROM feishu_items "
            "WHERE feishu_id=? AND source_type=? AND feishu_app_id=?",
            (item["feishu_id"], item["source_type"], item["feishu_app_id"]),
        ).fetchone()

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if existing is None:
            conn.execute(
                """INSERT INTO feishu_items(
                    feishu_id, source_type, source_list_id, feishu_app_id,
                    summary, description, start_time, end_time, due_date,
                    location, completed, completed_at, content_hash,
                    zectrix_todo_id, zectrix_api_key, sync_status,
                    last_fetched_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'new',?,?)""",
                (
                    item["feishu_id"], item["source_type"], item.get("source_list_id"),
                    item["feishu_app_id"], item["summary"], item.get("description", ""),
                    item.get("start_time", ""), item.get("end_time", ""),
                    item.get("due_date", ""), item.get("location", ""),
                    item.get("completed", 0), item.get("completed_at", ""),
                    item["content_hash"], item.get("zectrix_todo_id"),
                    item.get("zectrix_api_key", ""), now, now,
                ),
            )
        elif existing[1] != item["content_hash"] or (
            item["source_type"] == "task" and item.get("completed") and existing[2] != "updated"
        ):
            conn.execute(
                """UPDATE feishu_items SET
                    summary=?, description=?, start_time=?, end_time=?, due_date=?,
                    location=?, completed=?, completed_at=?, content_hash=?,
                    zectrix_api_key=?,
                    sync_status=?, last_fetched_at=?, updated_at=?
                WHERE id=?""",
                (
                    item["summary"], item.get("description", ""),
                    item.get("start_time", ""), item.get("end_time", ""),
                    item.get("due_date", ""), item.get("location", ""),
                    item.get("completed", 0), item.get("completed_at", ""),
                    item["content_hash"],
                    item.get("zectrix_api_key", ""),
                    "updated",
                    now, now,
                    existing[0],
                ),
            )
        else:
            conn.execute(
                "UPDATE feishu_items SET zectrix_api_key=?, last_fetched_at=?, updated_at=? WHERE id=?",
                (item.get("zectrix_api_key", ""), now, now, existing[0]),
            )
        conn.commit()

    def get_by_feishu_id(self, feishu_id: str, source_type: str, feishu_app_id: str) -> dict | None:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM feishu_items WHERE feishu_id=? AND source_type=? AND feishu_app_id=?",
            (feishu_id, source_type, feishu_app_id),
        )
        row = cur.fetchone()
        return self._row_to_dict(row, cur)

    def mark_orphaned(self, active_ids: list[str], source_type: str, feishu_app_id: str):
        conn = get_connection()
        target_status = "completed_pending_cleanup" if source_type == "task" else "orphaned"
        if not active_ids:
            conn.execute(
                "UPDATE feishu_items SET sync_status=?, updated_at=datetime('now') "
                "WHERE source_type=? AND feishu_app_id=? AND sync_status != ?",
                (target_status, source_type, feishu_app_id, target_status),
            )
        else:
            placeholders = ",".join("?" * len(active_ids))
            conn.execute(
                f"UPDATE feishu_items SET sync_status=?, updated_at=datetime('now') "
                f"WHERE source_type=? AND feishu_app_id=? AND sync_status != ? AND feishu_id NOT IN ({placeholders})",
                (target_status, source_type, feishu_app_id, target_status, *active_ids),
            )
        conn.commit()

    def get_items_for_sync(self, zectrix_api_key: str) -> list[dict]:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM feishu_items WHERE zectrix_api_key=? "
            "AND (completed=0 OR source_type='calendar_event') "
            "ORDER BY COALESCE(NULLIF(start_time,''), NULLIF(due_date,'')) ASC, completed ASC",
            (zectrix_api_key,),
        )
        rows = cur.fetchall()
        return [self._row_to_dict(r, cur) for r in rows]

    def get_items_for_push(self, zectrix_api_key: str) -> list[dict]:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM feishu_items WHERE zectrix_api_key=? "
            "AND sync_status IN ('new','updated') "
            "AND (completed=0 OR source_type='calendar_event') "
            "ORDER BY COALESCE(NULLIF(start_time,''), NULLIF(due_date,'')) ASC, completed ASC",
            (zectrix_api_key,),
        )
        rows = cur.fetchall()
        return [self._row_to_dict(r, cur) for r in rows]

    def mark_synced(self, feishu_id: str, source_type: str, feishu_app_id: str, zectrix_todo_id: int | None = None):
        conn = get_connection()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if zectrix_todo_id is not None:
            conn.execute(
                "UPDATE feishu_items SET sync_status='synced', zectrix_todo_id=?, "
                "last_synced_at=?, updated_at=? WHERE feishu_id=? AND source_type=? AND feishu_app_id=?",
                (zectrix_todo_id, now, now, feishu_id, source_type, feishu_app_id),
            )
        else:
            conn.execute(
                "UPDATE feishu_items SET sync_status='synced', last_synced_at=?, "
                "updated_at=? WHERE feishu_id=? AND source_type=? AND feishu_app_id=?",
                (now, now, feishu_id, source_type, feishu_app_id),
            )
        conn.commit()

    @staticmethod
    def _status_text(sync_status: str) -> str:
        return {
            "new": "待同步",
            "updated": "待同步",
            "synced": "已同步",
            "orphaned": "待清理",
            "completed_pending_cleanup": "待清理",
        }.get(sync_status, "待同步")

    @staticmethod
    def _status_color(sync_status: str) -> str:
        return {
            "new": "#c2410c",
            "updated": "#c2410c",
            "synced": "#15803d",
            "orphaned": "#78716c",
            "completed_pending_cleanup": "#78716c",
        }.get(sync_status, "#c2410c")

    @staticmethod
    def _source_type_text(source_type: str) -> str:
        return "任务" if source_type == "task" else "日程"

    @staticmethod
    def _note_text(sync_status: str) -> str:
        return {
            "new": "新建待推送",
            "updated": "内容已变更",
            "synced": "最近同步成功",
            "orphaned": "飞书已删除，等待清理",
            "completed_pending_cleanup": "飞书已完成，等待清理",
        }.get(sync_status, "")

    @staticmethod
    def _parse_datetime_value(value: str) -> datetime | None:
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

    def _todo_datetime(self, row: dict[str, Any]) -> datetime | None:
        if row["source_type"] == "task":
            return self._parse_datetime_value(row.get("due_date", ""))
        return self._parse_datetime_value(row.get("start_time", ""))

    def _display_time(self, value: str) -> str:
        parsed = self._parse_datetime_value(value)
        if parsed is not None:
            return parsed.strftime("%m-%d %H:%M")
        return value or "-"

    def _time_text(self, row: dict[str, Any]) -> str:
        todo_at = self._todo_datetime(row)
        if todo_at is None:
            return "-"
        return todo_at.strftime("%m-%d %H:%M")

    @staticmethod
    def _status_rank(sync_status: str) -> int:
        return {"new": 0, "updated": 0, "orphaned": 1, "completed_pending_cleanup": 1, "synced": 2}.get(sync_status, 3)

    def _sort_time(self, row: dict[str, Any]) -> datetime:
        return self._todo_datetime(row) or datetime.max

    def _should_include_in_ui(self, row: dict[str, Any], now: datetime) -> bool:
        if row["sync_status"] in {"orphaned", "completed_pending_cleanup"}:
            return True
        if row["source_type"] == "task":
            return not bool(row.get("completed"))
        end_time = self._parse_datetime_value(row.get("end_time", ""))
        return end_time is None or end_time >= now

    def list_active_items_for_ui(self, zectrix_api_key: str) -> list[dict]:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM feishu_items WHERE zectrix_api_key=? "
            "AND (source_type IN ('task','calendar_event') OR sync_status='orphaned')",
            (zectrix_api_key,),
        )
        now = datetime.now()
        rows = [self._row_to_dict(row, cur) for row in cur.fetchall()]
        result = []
        for row in rows:
            if not self._should_include_in_ui(row, now):
                continue
            result.append({
                **row,
                "status_text": self._status_text(row["sync_status"]),
                "status_color": self._status_color(row["sync_status"]),
                "source_type_text": self._source_type_text(row["source_type"]),
                "time_text": self._time_text(row),
                "note_text": self._note_text(row["sync_status"]),
            })
        result.sort(key=lambda row: (self._status_rank(row["sync_status"]), self._sort_time(row), row["summary"]))
        return result

    def delete_orphaned_items(self, zectrix_api_key: str):
        conn = get_connection()
        conn.execute(
            "DELETE FROM feishu_items WHERE zectrix_api_key=? AND sync_status IN ('orphaned', 'completed_pending_cleanup')",
            (zectrix_api_key,),
        )
        conn.commit()

    def delete_expired_events(self):
        conn = get_connection()
        rows = conn.execute(
            "SELECT id, end_time FROM feishu_items WHERE source_type='calendar_event'"
        ).fetchall()
        now = datetime.now()
        expired_ids = []
        for row in rows:
            event_id, end_time = row
            if not end_time:
                continue
            try:
                if end_time.isdigit():
                    event_end = datetime.fromtimestamp(int(end_time))
                else:
                    event_end = datetime.fromisoformat(end_time)
            except ValueError:
                continue
            if event_end < now:
                expired_ids.append(event_id)
        if expired_ids:
            placeholders = ",".join("?" * len(expired_ids))
            conn.execute(
                f"DELETE FROM feishu_items WHERE id IN ({placeholders})",
                expired_ids,
            )
        conn.commit()
