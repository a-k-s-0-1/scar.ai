"""The service key must not be silently open outside development.

``verify_service_key`` accepts a missing header in development so a fresh clone
runs with no setup. The same tolerance outside development hands the service
identity (which sees every session) to any anonymous caller, so startup refuses
an empty or shipped key.
"""

from __future__ import annotations

import pytest

from app.config import DEV_DEFAULT_API_KEY, Settings


def _settings(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_development_keeps_the_zero_setup_default() -> None:
    settings = _settings()

    assert settings.ENVIRONMENT == "development"
    assert settings.API_KEY == DEV_DEFAULT_API_KEY


@pytest.mark.parametrize("environment", ["production", "staging", "PRODUCTION"])
def test_non_development_refuses_the_default_key(environment: str) -> None:
    with pytest.raises(ValueError, match="API_KEY"):
        _settings(ENVIRONMENT=environment, PAYMENT_PROVIDER="disabled")


@pytest.mark.parametrize("environment", ["production", "staging"])
def test_non_development_refuses_an_empty_key(environment: str) -> None:
    with pytest.raises(ValueError, match="API_KEY"):
        _settings(ENVIRONMENT=environment, API_KEY="", PAYMENT_PROVIDER="disabled")
    with pytest.raises(ValueError, match="API_KEY"):
        _settings(
            ENVIRONMENT=environment, API_KEY="   ", PAYMENT_PROVIDER="disabled"
        )


def test_non_development_starts_with_a_real_key() -> None:
    settings = _settings(
        ENVIRONMENT="Production",
        API_KEY="a-real-service-key",
        PAYMENT_PROVIDER="disabled",
    )

    assert settings.ENVIRONMENT == "production"
    assert settings.API_KEY == "a-real-service-key"
