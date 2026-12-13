"""Structured logging with an in-memory ring buffer and secret redaction."""

from __future__ import annotations

import logging
import re
from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any

_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_-]{12,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9._-]+)", re.IGNORECASE),
    re.compile(r"(api[_-]?key\s*[:=]\s*['\"]?)([^'\"\s,}]+)", re.IGNORECASE),
]


def redact_sensitive_text(text: str) -> str:
    """Redact potential API keys or bearer tokens from log strings."""
    result = text
    for pat in _SECRET_PATTERNS:
        if pat.groups == 2:
            result = pat.sub(r"\1[REDACTED]", result)
        else:
            result = pat.sub("[REDACTED]", result)
    return result


class InMemoryLogHandler(logging.Handler):
    """Stores recent sanitized log records for the diagnostics view."""

    def __init__(self, maxlen: int = 250) -> None:
        super().__init__()
        self._records: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._lock = Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = redact_sensitive_text(self.format(record))
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "logger": record.name,
                "message": msg,
            }
            with self._lock:
                self._records.append(entry)
        except Exception:
            self.handleError(record)

    def get_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._records)
        return items[-limit:][::-1]


_memory_handler = InMemoryLogHandler()


def setup_logging(level: str = "INFO") -> None:
    """Configure root logger and attach the sanitized ring-buffer handler."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    _memory_handler.setFormatter(formatter)

    if _memory_handler not in root.handlers:
        root.addHandler(_memory_handler)

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, InMemoryLogHandler) for h in root.handlers):
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        root.addHandler(stream)


def get_recent_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Return recent sanitized application logs."""
    return _memory_handler.get_logs(limit=limit)
