from __future__ import annotations

from datetime import datetime

from src.models.database import get_connection


class SyncMappingStore:
    @staticmethod
    def _row_to_dict(row, cursor):
        if row is None:
            return None
        cols = [desc[0] for desc in cursor.description]
        return dict(zip(cols, row))

    def get_mapping(self, feishu_ref_type: str, feishu_ref_id: str, device_id: str) -> dict | None:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM sync_mapping WHERE feishu_ref_type=? AND feishu_ref_id=? AND device_id=?",
            (feishu_ref_type, feishu_ref_id, device_id),
        )
        row = cur.fetchone()
        return self._row_to_dict(row, cur)

    def upsert_mapping(
        self,
        feishu_ref_type: str,
        feishu_ref_id: str,
        device_id: str,
        zectrix_todo_id: int,
        content_hash: str,
    ):
        conn = get_connection()
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """INSERT INTO sync_mapping(
                feishu_ref_type, feishu_ref_id, device_id, zectrix_todo_id,
                content_hash, sync_status, last_synced_at, created_at, updated_at
            ) VALUES(?,?,?,?,?,'synced',?,?,?)
            ON CONFLICT(feishu_ref_type, feishu_ref_id, device_id) DO UPDATE SET
                zectrix_todo_id=excluded.zectrix_todo_id,
                content_hash=excluded.content_hash,
                sync_status='synced',
                last_synced_at=excluded.last_synced_at,
                updated_at=excluded.updated_at""",
            (feishu_ref_type, feishu_ref_id, device_id, zectrix_todo_id, content_hash, now, now, now),
        )
        conn.commit()

    def list_mappings_for_item(self, feishu_ref_type: str, feishu_ref_id: str) -> list[dict]:
        conn = get_connection()
        cur = conn.execute(
            "SELECT * FROM sync_mapping WHERE feishu_ref_type=? AND feishu_ref_id=? ORDER BY device_id ASC",
            (feishu_ref_type, feishu_ref_id),
        )
        rows = cur.fetchall()
        return [self._row_to_dict(row, cur) for row in rows]

    def delete_mapping(self, feishu_ref_type: str, feishu_ref_id: str, device_id: str):
        conn = get_connection()
        conn.execute(
            "DELETE FROM sync_mapping WHERE feishu_ref_type=? AND feishu_ref_id=? AND device_id=?",
            (feishu_ref_type, feishu_ref_id, device_id),
        )
        conn.commit()

    def delete_mappings_for_item(self, feishu_ref_type: str, feishu_ref_id: str):
        conn = get_connection()
        conn.execute(
            "DELETE FROM sync_mapping WHERE feishu_ref_type=? AND feishu_ref_id=?",
            (feishu_ref_type, feishu_ref_id),
        )
        conn.commit()
