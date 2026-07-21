from __future__ import annotations

from unittest.mock import patch, MagicMock

import pytest

from src.services.scheduler import SchedulerManager
from src.services.feishu_client import FeishuError


class TestSchedulerManager:
    @pytest.fixture(autouse=True)
    def setup(self):
        with patch("src.services.scheduler.BackgroundScheduler") as mock_bg:
            self.mock_scheduler = MagicMock()
            mock_bg.return_value = self.mock_scheduler
            self.manager = SchedulerManager()
        yield

    def test_initial_state(self):
        assert self.manager.is_running is False
        assert self.manager.is_paused is False

    def test_start_sets_running(self):
        self.manager.start()
        assert self.manager.is_running is True
        assert self.manager.is_paused is False
        self.mock_scheduler.add_job.assert_called_once()
        self.mock_scheduler.start.assert_called_once()

    def test_start_idempotent(self):
        self.manager.start()
        self.manager.start()
        assert self.manager.is_running is True

    def test_stop_sets_not_running(self):
        self.manager.start()
        self.manager.stop()
        assert self.manager.is_running is False
        self.mock_scheduler.shutdown.assert_called_once()

    def test_pause_when_running(self):
        self.manager.start()
        self.manager.pause()
        assert self.manager.is_paused is True
        self.mock_scheduler.pause_job.assert_called_once_with("sync_job")

    def test_pause_when_not_running_noop(self):
        self.manager.pause()
        assert self.manager.is_paused is False

    def test_resume_when_paused(self):
        self.manager.start()
        self.manager.pause()
        self.manager.resume()
        assert self.manager.is_paused is False
        self.mock_scheduler.resume_job.assert_called_once_with("sync_job")

    def test_resume_when_not_paused_noop(self):
        self.manager.start()
        self.manager.resume()
        assert self.manager.is_paused is False

    def test_configure_sets_parameters(self):
        self.manager.configure(
            interval_minutes=30,
            sync_days=14,
        )
        assert self.manager._interval == 30
        assert self.manager._sync_days == 14

    def test_update_interval_reschedules_if_running(self):
        self.manager.start()
        self.mock_scheduler.add_job.reset_mock()

        self.manager.update_interval(60)

        self.mock_scheduler.add_job.assert_called_once()
        call_args = self.mock_scheduler.add_job.call_args
        assert call_args.kwargs["id"] == "sync_job"
        assert call_args.kwargs["replace_existing"] is True

    def test_update_interval_noop_if_stopped(self):
        self.manager.update_interval(60)
        self.mock_scheduler.add_job.assert_not_called()

    def test_update_interval_disables_auto_sync_when_zero(self):
        self.manager.start()
        self.mock_scheduler.add_job.reset_mock()

        self.manager.update_interval(0)

        self.mock_scheduler.remove_job.assert_called_once_with("sync_job")

    def test_sync_now_queues_job_when_scheduler_running(self):
        self.manager.start()

        with patch("src.config.SecureConfig.instance") as mock_config_instance:
            mock_config = MagicMock()
            mock_config.get.return_value = "api-key"
            mock_config_instance.return_value = mock_config
            result = self.manager.sync_now()

        assert result is True
        assert self.mock_scheduler.add_job.call_count == 2
        call_args = self.mock_scheduler.add_job.call_args_list[-1]
        assert call_args.kwargs["trigger"] == "date"
        assert call_args.kwargs["id"] == "manual_sync_job"
        assert call_args.kwargs["replace_existing"] is True

    def test_sync_now_emits_error_when_zectrix_api_key_missing(self):
        errors = []
        self.manager.sync_error.connect(lambda e: errors.append(e))

        with patch("src.config.SecureConfig.instance") as mock_config_instance:
            mock_config = MagicMock()
            mock_config.get.return_value = None
            mock_config_instance.return_value = mock_config

            result = self.manager.sync_now()

        assert result is False
        assert errors == ["极趣 API Key 未配置，请在设备管理页面设置"]
        self.mock_scheduler.add_job.assert_not_called()

    def test_sync_now_uses_background_thread_when_scheduler_stopped(self):
        with patch("src.config.SecureConfig.instance") as mock_config_instance:
            mock_config = MagicMock()
            mock_config.get.return_value = "api-key"
            mock_config_instance.return_value = mock_config
            with patch("src.services.scheduler.threading.Thread") as mock_thread:
                result = self.manager.sync_now()

        assert result is True
        mock_thread.assert_called_once()
        mock_thread.return_value.start.assert_called_once()

    def test_do_sync_handles_engine_exception(self):
        mock_engine = MagicMock()
        mock_engine.run_full_sync.side_effect = RuntimeError("db locked")
        self.manager._engine = mock_engine

        error_received = []
        self.manager.sync_error.connect(lambda e: error_received.append(e))

        self.manager._do_sync()

        assert len(error_received) == 1
        assert "db locked" in error_received[0]

    def test_do_sync_blocks_scheduler_on_oauth_invalid(self):
        mock_engine = MagicMock()
        mock_engine.run_full_sync.side_effect = FeishuError(
            -2, "本地授权已失效，需要重新授权"
        )
        self.manager._engine = mock_engine

        errors = []
        signals = []
        self.manager.sync_error.connect(lambda e: errors.append(e))
        self.manager.status_changed.connect(
            lambda running, detail: signals.append((running, detail))
        )

        self.manager._do_sync()

        assert errors == ["飞书授权已失效，自动同步已停止，请先重新授权"]
        assert signals[-1] == (False, "飞书授权失效")
        assert self.manager.is_oauth_blocked is True

    def test_sync_now_rejects_when_oauth_blocked(self):
        self.manager.block_oauth("飞书授权已失效，自动同步已停止，请先重新授权")

        errors = []
        self.manager.sync_error.connect(lambda e: errors.append(e))

        result = self.manager.sync_now()

        assert result is False
        assert errors == ["飞书授权已失效，自动同步已停止，请先重新授权"]
        self.mock_scheduler.add_job.assert_not_called()

    def test_status_changed_signal_on_start(self):
        signals = []
        self.manager.status_changed.connect(
            lambda running, detail: signals.append((running, detail))
        )
        self.manager.start()
        assert len(signals) >= 1
        assert signals[0] == (True, "运行中")

    def test_status_changed_signal_on_pause_resume(self):
        signals = []
        self.manager.status_changed.connect(
            lambda running, detail: signals.append((running, detail))
        )
        self.manager.start()
        signals.clear()
        self.manager.pause()
        assert signals[0] == (True, "已暂停")
        signals.clear()
        self.manager.resume()
        assert signals[0] == (True, "运行中")

    def test_update_delete_unlinked_todos_updates_engine(self):
        self.manager.update_delete_unlinked_todos(False)

        assert self.manager._engine.delete_unlinked_todos is False

    def test_update_sync_days(self):
        self.manager.update_sync_days(30)
        assert self.manager._sync_days == 30
