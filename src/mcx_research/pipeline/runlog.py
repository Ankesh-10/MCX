"""Logging helpers for the update run (the stream that update.bat redirects to logs/update.log).

Research tool for personal use, not investment advice.
"""

from __future__ import annotations

import logging
import re
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

LOGGER_NAME = "mcx_research"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_HANDLER_TAG = "_mcx_update_handler"
_IST = ZoneInfo("Asia/Kolkata")


def configure_logging(stream=None, level: int = logging.INFO) -> logging.Logger:
    """Set up the "mcx_research" logger to write to ``stream`` (default: sys.stdout).

    Safe to call repeatedly: the handler this function added earlier is replaced, never
    duplicated. Timestamps are local time (the PC runs in IST).
    """
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            logger.removeHandler(handler)
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))
    setattr(handler, _HANDLER_TAG, True)
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False  # one writer: no second copy through the root logger
    return logger


def one_line(text_or_exc: object, limit: int = 300) -> str:
    """Collapse whitespace and newlines to single spaces and cut to ``limit`` characters."""
    text = re.sub(r"\s+", " ", str(text_or_exc)).strip()
    if len(text) > limit:
        text = text[: max(limit - 3, 0)].rstrip() + "..."
    return text[:limit]


def now_ist_text() -> str:
    """Current time as "YYYY-MM-DD HH:MM:SS IST" (Asia/Kolkata)."""
    return datetime.now(_IST).strftime("%Y-%m-%d %H:%M:%S") + " IST"
