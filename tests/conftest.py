"""Shared pytest fixtures."""

from __future__ import annotations

import pytest
from src.core.config import Settings, get_settings


@pytest.fixture()
def test_settings(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Provide isolated test settings using a temporary SQLite DB and index dir."""
    get_settings.cache_clear()
    db_path = tmp_path / "test_acme.db"  # type: ignore[operator]
    index_dir = tmp_path / "test_index"  # type: ignore[operator]
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("VECTOR_INDEX_DIR", str(index_dir))
    settings = Settings()
    yield settings
    get_settings.cache_clear()
