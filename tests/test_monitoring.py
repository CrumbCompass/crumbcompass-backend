"""Error reporting (app/core/monitoring.py) starts only with a DSN, without personal data."""
from unittest.mock import patch

from app.core import monitoring
from app.core.config import settings


def test_off_without_dsn(monkeypatch):
    monkeypatch.setattr(settings, "SENTRY_DSN", "")
    with patch("sentry_sdk.init") as init:
        assert monitoring.init_error_reporting() is False
    init.assert_not_called()


def test_starts_with_dsn_and_sends_no_pii(monkeypatch):
    monkeypatch.setattr(settings, "SENTRY_DSN", "https://key@o1.ingest.de.sentry.io/1")
    monkeypatch.setattr(settings, "ENVIRONMENT", "staging")
    with patch("sentry_sdk.init") as init:
        assert monitoring.init_error_reporting() is True
    kwargs = init.call_args.kwargs
    assert kwargs["dsn"] == "https://key@o1.ingest.de.sentry.io/1"
    assert kwargs["environment"] == "staging"
    assert kwargs["traces_sample_rate"] is None
    collected = kwargs["data_collection"]
    assert collected["user_info"] is False
    assert collected["cookies"] == {"mode": "off"}
    assert collected["http_headers"] == {"request": {"mode": "off"}}
    assert collected["http_bodies"] == []
    assert collected["stack_frame_variables"] is False


def test_real_sdk_accepts_the_options(monkeypatch):
    """The options are valid for the installed sentry-sdk (no mock)."""
    import sentry_sdk

    monkeypatch.setattr(settings, "SENTRY_DSN", "https://key@o1.ingest.de.sentry.io/1")
    try:
        assert monitoring.init_error_reporting() is True
        client = sentry_sdk.get_client()
        assert client.is_active()
        assert client.options["data_collection"]["user_info"] is False
    finally:
        sentry_sdk.init()  # back to a disabled client; nothing was sent
