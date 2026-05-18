from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from src.utils.logger import setup_logger, sanitize, register_masked_words, get_logger
from src.config import SecureConfig

_log_emitter: LogEmitter | None = None


class LogEmitter(QObject):
    message_received = Signal(str)

    def __init__(self):
        super().__init__()
        self._handler_id: int | None = None

    def attach(self):
        if self._handler_id is not None:
            return
        import logging
        from loguru import logger

        sink = _LogSink(self)
        self._handler_id = logger.add(
            sink,
            level="DEBUG",
            format="{time:HH:mm:ss} | {level:<8} | {message}",
            enqueue=True,
        )

    def detach(self):
        if self._handler_id is not None:
            from loguru import logger
            logger.remove(self._handler_id)
            self._handler_id = None

    def emit(self, message: str):
        self.message_received.emit(message)


class _LogSink:
    def __init__(self, emitter: LogEmitter):
        self._emitter = emitter

    def write(self, message: str):
        if message.strip():
            safe = sanitize(message.strip())
            self._emitter.emit(safe)


def init_log_bridge() -> LogEmitter:
    global _log_emitter
    if _log_emitter is None:
        setup_logger()
        _log_emitter = LogEmitter()
        _log_emitter.attach()
    return _log_emitter


def init_secrets_masking():
    config = SecureConfig.instance()
    words = []
    for key in ["feishu_app_id", "feishu_app_secret", "zectrix_api_key"]:
        val = config.get(key)
        if val:
            words.append(val)
    register_masked_words(*words)
