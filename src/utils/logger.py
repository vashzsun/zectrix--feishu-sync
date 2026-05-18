from __future__ import annotations

import sys
import logging
from pathlib import Path

from loguru import logger

from src.config import get_data_dir


def setup_logger() -> int:
    handler_id: int = 0

    logger.remove()

    data_dir = get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)

    logger.add(
        data_dir / "logs" / "app_{time:YYYY-MM-DD}.log",
        rotation="10 MB",
        retention="30 days",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | {name}:{function}:{line} | {message}",
        encoding="utf-8",
        enqueue=True,
    )

    if sys.stderr is not None:
        logger.add(
            sys.stderr,
            level="INFO",
            format="<level>{level:<8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | {message}",
            colorize=True,
            enqueue=True,
        )

    return handler_id


_MASKED_WORDS: list[str] = []


def register_masked_words(*words: str):
    _MASKED_WORDS.extend(words)


def sanitize(message: str) -> str:
    for word in _MASKED_WORDS:
        if word:
            message = message.replace(word, "***")
    return message


def get_logger():
    return logger
