
"""Application configuration for UM Blood Bank Management System."""

import os
import secrets
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

# Project root: E:/claud/AI_Blood_bank
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _database_uri() -> str:
    """Resolve relative SQLite database paths against the project root."""

    raw = os.getenv("DATABASE_URL", "").strip()

    default_db = BASE_DIR / "database" / "blood_bank.db"

    if not raw:
        return f"sqlite:///{default_db.as_posix()}"

    try:
        url = make_url(raw)
    except Exception:
        return raw

    if (
        url.drivername.startswith("sqlite")
        and url.database
        and url.database != ":memory:"
    ):
        path = Path(url.database)

        if not path.is_absolute():
            path = BASE_DIR / path

        return str(
            url.set(database=path.resolve().as_posix()).render_as_string(
                hide_password=False
            )
        )

    return raw


class Config:
    ENV_NAME = os.getenv("APP_ENV", "development").strip().lower()
    IS_PRODUCTION = ENV_NAME == "production"

    SECRET_KEY = os.getenv("SECRET_KEY")
    DEBUG = _bool("FLASK_DEBUG", False)

    SQLALCHEMY_DATABASE_URI = _database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # Email configuration
    MAIL_SERVER = os.getenv("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = _int("MAIL_PORT", 587)
    MAIL_USE_TLS = _bool("MAIL_USE_TLS", True)
    MAIL_USE_SSL = _bool("MAIL_USE_SSL", False)
    MAIL_USERNAME = os.getenv("MAIL_USERNAME") or None
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD") or None

    MAIL_DEFAULT_SENDER = (
        os.getenv("MAIL_DEFAULT_SENDER")
        or MAIL_USERNAME
        or "noreply@umbloodbank.org"
    )

    MAIL_SUPPRESS_SEND = _bool("MAIL_SUPPRESS_SEND", False)

    # Security and sessions
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _bool("SESSION_COOKIE_SECURE", False)
    PERMANENT_SESSION_LIFETIME = timedelta(
        hours=_int("SESSION_HOURS", 8)
    )
    REMEMBER_COOKIE_HTTPONLY = True

    # Login security
    MAX_FAILED_LOGINS = _int("MAX_FAILED_LOGINS", 5)
    LOCKOUT_MINUTES = _int("LOCKOUT_MINUTES", 15)

    # Blood bank settings
    DONATION_INTERVAL_DAYS = _int("DONATION_INTERVAL_DAYS", 90)
    WHOLE_BLOOD_SHELF_LIFE_DAYS = _int(
        "WHOLE_BLOOD_SHELF_LIFE_DAYS", 35
    )
    LOW_STOCK_THRESHOLD = _int("LOW_STOCK_THRESHOLD", 5)
    EXPIRY_WARNING_DAYS = _int("EXPIRY_WARNING_DAYS", 7)
    PAGE_SIZE = _int("PAGE_SIZE", 15)
    MAX_OPEN_REQUESTS_PER_HOSPITAL = _int(
        "MAX_OPEN_REQUESTS_PER_HOSPITAL", 50
    )

    # Admin bootstrap configuration
    SEED_ADMIN_EMAIL = os.getenv(
        "SEED_ADMIN_EMAIL", "admin@bloodbank.com"
    )
    SEED_ADMIN_PASSWORD = os.getenv("SEED_ADMIN_PASSWORD")


def validate_config(app) -> None:
    """Validate application settings."""

    if not app.config.get("SECRET_KEY"):
        if app.config.get("IS_PRODUCTION"):
            raise RuntimeError(
                "SECRET_KEY must be set when APP_ENV=production."
            )

        app.config["SECRET_KEY"] = secrets.token_hex(32)
        app.logger.warning(
            "SECRET_KEY not set; using a temporary development key."
        )

    if app.config.get("IS_PRODUCTION"):
        if app.config.get("DEBUG"):
            raise RuntimeError(
                "FLASK_DEBUG must be false in production."
            )

        if not app.config.get("SESSION_COOKIE_SECURE"):
            app.logger.warning(
                "Enable SESSION_COOKIE_SECURE when running behind HTTPS."
            )
