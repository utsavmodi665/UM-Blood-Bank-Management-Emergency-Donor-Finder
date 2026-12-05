from datetime import date, timedelta

from flask import current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.admin import admin_bp
from app.extensions import db
from app.hospital.models import HOSPITAL_ACTIVE, HOSPITAL_PENDING, Hospital
from app.models.audit_log import AuditLog
from app.models.blood_bank import BloodBank
from app.models.blood_request import STATUS_ISSUED, STATUS_PENDING, STATUS_REJECTED, STATUS_WAITING, BloodRequest
from app.models.donor import Donor
from app.models.patient import Patient
from app.models.role import Role
from app.models.user import User
from app.services.inventory_service import InventoryService
from app.services.notification_service import notify
from app.utils.audit import audit
from app.utils.auth import admin_required
from app.utils.pagination import paginate
from app.utils.timeutil import utcnow
from app.models.inventory import Inventory


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    totals = InventoryService.totals_by_group()
    return render_template(
        "admin/dashboard.html",
        total_users=User.query.count(),
        total_donors=Donor.query.count(),
        total_patients=Patient.query.count(),
        total_hospitals=Hospital.query.count(),
        total_blood_banks=BloodBank.query.count(),
        total_requests=BloodRequest.query.count(),
        pending_requests=BloodRequest.query.filter_by(status=STATUS_PENDING).count(),
        approved_requests=BloodRequest.query.filter_by(status=STATUS_ISSUED).count(),
        rejected_requests=BloodRequest.query.filter_by(status=STATUS_REJECTED).count(),
        waiting_requests=BloodRequest.query.filter_by(status=STATUS_WAITING).count(),
        available_donors=Donor.query.filter_by(available=True).count(),
        total_inventory=sum(totals.values()),          # usable units (was: row count)
        low_stock=len(InventoryService.low_stock_groups()),  # blood groups at/below threshold
        low_stock_groups=InventoryService.low_stock_groups(),
        expiring=InventoryService.expiring_soon(),
        expired_units=InventoryService.expired_units(),
        pending_accounts=User.query.filter_by(is_active=False).count(),
        pending_hospitals=Hospital.query.filter_by(status=HOSPITAL_PENDING).count(),
        recent_requests=BloodRequest.query.order_by(BloodRequest.created_at.desc()).limit(5).all(),
    )


@admin_bp.route("/users")
@admin_required
def users():
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    state = request.args.get("state", "")
    query = User.query.join(Role)
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(User.full_name.ilike(like), User.email.ilike(like), User.phone.ilike(like)))
    if role:
        query = query.filter(Role.name == role)
    if state == "inactive":
        query = query.filter(User.is_active.is_(False))
    elif state == "active":
        query = query.filter(User.is_active.is_(True))
    # accounts waiting for approval first
    pagination = paginate(query.order_by(User.is_active, User.created_at.desc()))
    return render_template("admin/users.html", users=pagination.items, pagination=pagination, roles=Role.query.order_by(Role.name).all(),
                           filters={"q": q, "role": role, "state": state})


def _target_user(id):
    user = User.query.get_or_404(id)
    if user.id == current_user.id:
        flash("You cannot change your own account here.", "warning")
        return None
    return user


@admin_bp.route("/users/<int:id>/toggle", methods=["POST"])
@admin_required
def toggle_user(id):
    user = _target_user(id)
    if user is None:
        return redirect(url_for("admin.users"))
    user.is_active = not bool(user.is_active)
    if user.is_active:
        user.failed_login_count, user.locked_until = 0, None
        notify(user.id, "Account approved", "Your account is now active. You can sign in.")
        hospital = user.hospital
        if hospital is not None and hospital.status == HOSPITAL_PENDING:
            hospital.status = HOSPITAL_ACTIVE
            hospital.verified_at = utcnow()
            audit("hospital_verified", "hospital", hospital.id, f"via approval of {user.email}")
    audit("user_activated" if user.is_active else "user_deactivated", "user", user.id, user.email)
    db.session.commit()
    flash(f"{user.full_name} is now {'active' if user.is_active else 'deactivated'}.", "success")
    return redirect(url_for("admin.users", **{k: v for k, v in request.args.items()}))


@admin_bp.route("/users/<int:id>/role", methods=["POST"])
@admin_required
def change_role(id):
    user = _target_user(id)
    if user is None:
        return redirect(url_for("admin.users"))
    role = db.session.get(Role, request.form.get("role_id", type=int) or 0)
    if role is None:
        flash("Unknown role.", "danger")
    elif role.id != user.role_id:
        old = user.role.name
        user.role_id = role.id
        audit("user_role_changed", "user", user.id, f"{old} -> {role.name}")
        db.session.commit()
        flash(f"{user.full_name} is now {role.name}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:id>/unlock", methods=["POST"])
@admin_required
def unlock_user(id):
    user = User.query.get_or_404(id)
    user.failed_login_count, user.locked_until = 0, None
    audit("user_unlocked", "user", user.id, user.email)
    db.session.commit()
    flash("Login lock cleared.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/audit")
@admin_required
def audit_log():
    q = request.args.get("q", "").strip()
    action = request.args.get("action", "")
    query = AuditLog.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(AuditLog.user_email.ilike(like), AuditLog.details.ilike(like), AuditLog.entity.ilike(like)))
    if action:
        query = query.filter(AuditLog.action == action)
    pagination = paginate(query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()), per_page=30)
    actions = [a for (a,) in db.session.query(AuditLog.action).distinct().order_by(AuditLog.action).all()]
    return render_template("admin/audit.html", logs=pagination.items, pagination=pagination, actions=actions,
                           filters={"q": q, "action": action})
