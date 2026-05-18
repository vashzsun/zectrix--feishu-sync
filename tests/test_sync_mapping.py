from __future__ import annotations

import pytest


class TestSyncMappingStore:
    @pytest.fixture(autouse=True)
    def setup(self, temp_db_path):
        from src.models.database import close_db, init_db

        init_db(str(temp_db_path))
        yield
        close_db()

    def test_upsert_and_get_mapping(self):
        from src.models.sync_mapping import SyncMappingStore

        store = SyncMappingStore()
        store.upsert_mapping("task", "task_001", "AA:BB:CC", 42, "hash_1")

        mapping = store.get_mapping("task", "task_001", "AA:BB:CC")
        assert mapping is not None
        assert mapping["zectrix_todo_id"] == 42
        assert mapping["content_hash"] == "hash_1"

    def test_list_and_delete_mappings_for_item(self):
        from src.models.sync_mapping import SyncMappingStore

        store = SyncMappingStore()
        store.upsert_mapping("task", "task_001", "AA:BB:CC", 42, "hash_1")
        store.upsert_mapping("task", "task_001", "DD:EE:FF", 43, "hash_1")

        mappings = store.list_mappings_for_item("task", "task_001")
        assert [mapping["device_id"] for mapping in mappings] == ["AA:BB:CC", "DD:EE:FF"]

        store.delete_mapping("task", "task_001", "AA:BB:CC")
        assert store.get_mapping("task", "task_001", "AA:BB:CC") is None

        store.delete_mappings_for_item("task", "task_001")
        assert store.list_mappings_for_item("task", "task_001") == []
