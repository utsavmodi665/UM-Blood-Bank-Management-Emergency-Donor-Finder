"""Audit-trail helper. Never raises: auditing must not break the user action."""
from flask import request
from flask_login import current_user

from app.extensions import db


def audit(action: str, entity: str = None, entity_id=None, details: str = None, user=None):
    from app.models.audit_log import AuditLog

    try:
        actor = user or (current_user if getattr(current_user, "is_authenticated", False) else None)
        ip = None
        try:
            ip = request.headers.get("X-Forwarded-For", request.remote_addr)
            ip = (ip or "").split(",")[0].strip()[:45] or None
        except RuntimeError:
            pass
        db.session.add(AuditLog(
            user_id=getattr(actor, "id", None),
            user_email=getattr(actor, "email", None),
            action=action[:60],
            entity=(entity or "")[:60] or None,
            entity_id=str(entity_id)[:40] if entity_id is not None else None,
            details=(details or "")[:500] or None,
            ip_address=ip,
        ))
    except Exception:  # pragma: no cover - defensive
        pass
