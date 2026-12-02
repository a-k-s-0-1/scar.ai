"""Tests for how startup builds the schema in each environment."""

import pytest

from app.database import session as session_module


@pytest.mark.asyncio
async def test_development_keeps_the_create_all_shortcut(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fresh clone in development starts without a migration step."""
    calls: list[str] = []

    async def fake_init_db() -> None:
        calls.append("create_all")

    monkeypatch.setattr(session_module, "init_db", fake_init_db)
    monkeypatch.setattr(
        session_module, "_run_migrations", lambda: calls.append("migrations")
    )
    monkeypatch.setattr(session_module.settings, "ENVIRONMENT", "development")

    await session_module.prepare_database()

    assert calls == ["create_all"]


@pytest.mark.asyncio
@pytest.mark.parametrize("environment", ["staging", "production"])
async def test_other_environments_upgrade_through_alembic(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    """Deployed databases never drift from the migrations: no create_all there."""
    calls: list[str] = []

    async def fake_init_db() -> None:
        calls.append("create_all")

    monkeypatch.setattr(session_module, "init_db", fake_init_db)
    monkeypatch.setattr(
        session_module, "_run_migrations", lambda: calls.append("migrations")
    )
    monkeypatch.setattr(session_module.settings, "ENVIRONMENT", environment)

    await session_module.prepare_database()

    assert calls == ["migrations"]
