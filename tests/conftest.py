"""Shared pytest fixtures for NEXUS unit, hardware, security, and integration tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Ensure backend package is importable
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.cache import get_hardware_cache  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.database import db as db_mod  # noqa: E402
from app.database.db import Database  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolate SQLite DB, settings, and TTL cache for every test."""
    db_file = tmp_path / "test_nexus.db"
    monkeypatch.setenv("NEXUS_DB_PATH", str(db_file))
    monkeypatch.setenv("NEXUS_AI_MODE", "deterministic")
    monkeypatch.setenv("NEXUS_CLOUD_CONSENT_GRANTED", "false")
    monkeypatch.setenv("NEXUS_ENABLE_SUDO_DMIDECODE", "false")

    get_settings.cache_clear()
    get_hardware_cache().invalidate()
    db_mod._db_instance = Database(db_path=db_file)
    yield
    get_hardware_cache().invalidate()
    get_settings.cache_clear()
    db_mod._db_instance = None
