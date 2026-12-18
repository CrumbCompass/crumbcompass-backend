"""Error reports to Sentry (STATUS I-5).

Off unless SENTRY_DSN is set. Reports unhandled exceptions and 5xx responses,
tagged with ENVIRONMENT (staging or production). Privacy: no user identity or
IP address, cookies, request headers or bodies, local variables, or AI prompts
and replies (review texts); no performance tracing. Log lines at ERROR and
above (e.g. a failed AI job, a refused Supabase key) become events too; INFO
and WARNING lines ride along as context.

The SDK speaks the Sentry protocol, which a self-hosted GlitchTip also accepts,
so moving off sentry.io is a change of DSN.
"""
from app.core.config import settings

# What the SDK may collect on its own (sentry-sdk 3 `data_collection`).
NO_PERSONAL_DATA = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}},
    "http_bodies": [],
    "stack_frame_variables": False,
    "gen_ai": {"inputs": False, "outputs": False},
}


def init_error_reporting() -> bool:
    """Start the Sentry SDK when a DSN is configured. Returns True if started."""
    if not settings.SENTRY_DSN:
        return False

    import sentry_sdk

    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=settings.VERSION,
        traces_sample_rate=None,  # no tracing at all
        data_collection=NO_PERSONAL_DATA,
    )
    return True
