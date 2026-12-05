from functools import wraps

from flask import abort
from flask_login import current_user, login_required

STAFF_ROLES = ("admin", "blood bank")


def role_name(user=None) -> str:
    user = user or current_user
    return (getattr(getattr(user, "role", None), "name", "") or "").lower()


def roles_required(*roles):
    allowed = {role.strip().lower() for role in roles}

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if role_name() not in allowed:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def admin_required(view):
    return roles_required("admin")(view)
