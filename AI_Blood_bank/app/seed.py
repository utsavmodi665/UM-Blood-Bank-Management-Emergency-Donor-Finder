"""Backwards-compatible entry point. The logic now lives in app.cli (used by `flask init-db`)."""
from flask import current_app

from app.cli import create_admin_user, ensure_reference_data


def seed_database():
    ensure_reference_data()
    password = current_app.config.get("SEED_ADMIN_PASSWORD")
    if password:
        create_admin_user(current_app.config.get("SEED_ADMIN_EMAIL"), password)
