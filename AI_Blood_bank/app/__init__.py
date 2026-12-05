
"""Application factory for UM Blood Bank Management System."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_login import current_user
from flask_wtf.csrf import CSRFError, generate_csrf
from sqlalchemy import text

from app.config import BASE_DIR, Config, validate_config
from app.extensions import csrf, db, login_manager, mail, migrate


def _configure_logging(app):
    app.logger.setLevel(logging.INFO)

    if app.testing or app.debug:
        return

    try:
        log_dir = BASE_DIR / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)

        handler = RotatingFileHandler(
            log_dir / "app.log",
            maxBytes=1_000_000,
            backupCount=5,
            encoding="utf-8",
        )

        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s %(levelname)s "
                "[%(name)s] %(message)s"
            )
        )

        handler.setLevel(logging.INFO)
        app.logger.addHandler(handler)

    except OSError:
        app.logger.warning(
            "Could not create log file; using console logging."
        )


def create_app(config_class=Config):
    app = Flask(__name__)

    app.config.from_object(config_class)
    validate_config(app)
    _configure_logging(app)

    # Create required directories without deleting existing data.
    (BASE_DIR / "database").mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "uploads").mkdir(parents=True, exist_ok=True)

    # Initialize extensions.
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)

    # Import all models before creating tables.
    # Keep these imports so SQLAlchemy registers their metadata.
    from app.models import (  # noqa: F401
        AuditLog,
        BloodBank,
        BloodIssue,
        BloodRequest,
        BloodStock,
        Donation,
        Donor,
        Feedback,
        Inventory,
        Notification,
        Patient,
        Role,
        User,
    )

    from app.hospital.models import Hospital  # noqa: F401

    # Register blueprints.
    from app.admin import admin_bp
    from app.ai import ai_bp
    from app.auth import auth_bp
    from app.blood_issue import blood_issue_bp
    from app.blood_request import blood_request_bp
    from app.controllers.dashboard import dashboard_bp
    from app.controllers.home_controller import home_bp
    from app.donation import donation_bp
    from app.donor import donor_bp
    from app.hospital import hospital_bp
    from app.inventory import inventory_bp
    from app.notifications import notifications_bp
    from app.reports import reports_bp

    blueprints = (
        home_bp,
        dashboard_bp,
        auth_bp,
        admin_bp,
        donor_bp,
        blood_request_bp,
        hospital_bp,
        inventory_bp,
        blood_issue_bp,
        ai_bp,
        reports_bp,
        donation_bp,
        notifications_bp,
    )

    for blueprint in blueprints:
        app.register_blueprint(blueprint)

    # User session loader.
    from app.models import User

    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # Initialize missing tables after every model has been imported.
    # create_all() does not drop existing tables or migrate old schemas.
    with app.app_context():
        db.create_all()
        app.logger.info(
            "Database initialized: %s",
            app.config["SQLALCHEMY_DATABASE_URI"],
        )

    @app.context_processor
    def inject_globals():
        unread = 0

        if current_user.is_authenticated:
            try:
                from app.models import Notification

                unread = Notification.query.filter_by(
                    user_id=current_user.id,
                    is_read=False,
                ).count()

            except Exception:
                db.session.rollback()
                app.logger.exception(
                    "Unable to retrieve unread notifications."
                )

        return {
            "csrf_token": generate_csrf,
            "unread_notifications": unread,
        }

    @app.after_request
    def security_headers(response):
        response.headers.setdefault(
            "X-Content-Type-Options", "nosniff"
        )
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), camera=(), microphone=()",
        )

        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000; includeSubDomains",
            )

        if current_user.is_authenticated:
            response.headers.setdefault("Cache-Control", "no-store")

        return response

    def error_page(code, title, message):
        return (
            render_template(
                "errors/error.html",
                code=code,
                title=title,
                message=message,
            ),
            code,
        )

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return error_page(
            400,
            "Session expired",
            "Refresh the page and submit the form again.",
        )

    @app.errorhandler(400)
    def bad_request(_error):
        return error_page(
            400, "Bad request", "The request could not be understood."
        )

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return error_page(
            405,
            "Method not allowed",
            "That action is not available for this address.",
        )

    @app.errorhandler(413)
    def too_large(_error):
        return error_page(
            413,
            "Upload too large",
            "The submitted data was too large.",
        )

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()

        app.logger.exception(
            "Unhandled application error on %s %s",
            request.method,
            request.path,
        )

        return render_template("errors/500.html"), 500

    @app.get("/health")
    def health():
        try:
            db.session.execute(text("SELECT 1"))

            return jsonify(
                status="ok",
                service="um-blood-bank",
                database="ok",
            )

        except Exception:
            db.session.rollback()
            app.logger.exception("Health check database failure")

            return jsonify(
                status="degraded",
                service="um-blood-bank",
                database="error",
            ), 503

    from app.cli import register_cli

    register_cli(app)

    return app
