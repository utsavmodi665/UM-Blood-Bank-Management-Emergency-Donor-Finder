from datetime import timedelta
from urllib.parse import urlparse

from flask import current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import check_password_hash

from app.auth import auth_bp
from app.auth.forms import ChangePasswordForm, LoginForm, RegisterForm, normalize_phone
from app.extensions import db
from app.hospital.models import HOSPITAL_PENDING, Hospital
from app.models.notification import Notification
from app.models.role import Role
from app.models.user import User
from app.utils.audit import audit
from app.utils.forms import flash_form_errors
from app.utils.timeutil import utcnow

# Roles that can act on stock/requests are only usable after an administrator approves them.
APPROVAL_REQUIRED_ROLES = {"hospital", "blood bank"}
# Used to keep response time similar for unknown e-mails (avoids easy user enumeration).
_DUMMY_HASH = "scrypt:32768:8:1$dummy$" + "0" * 128

DASHBOARD_ENDPOINTS = {
    "admin": "admin.dashboard",
    "donor": "dashboard.donor",
    "hospital": "hospital.dashboard",
    "blood bank": "dashboard.blood_bank",
    "patient": "dashboard.patient",
}


def _dashboard_for(user):
    return redirect(url_for(DASHBOARD_ENDPOINTS.get(user.role_name, "auth.account")))


def _safe_next(target):
    """Only allow same-site relative redirects (prevents open redirects)."""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    return target


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return _dashboard_for(current_user)

    form = RegisterForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        phone = normalize_phone(form.phone.data)
        if User.query.filter(db.func.lower(User.email) == email).first():
            flash("Email already registered.", "danger")
            return render_template("auth/register.html", form=form)
        if User.query.filter_by(phone=phone).first():
            flash("Phone number already registered.", "danger")
            return render_template("auth/register.html", form=form)

        role_name = form.role.data.replace("_", " ").title()
        role = Role.query.filter_by(name=role_name).first()
        if role is None:
            flash("Selected role is unavailable.", "danger")
            return render_template("auth/register.html", form=form)

        needs_approval = role.name.lower() in APPROVAL_REQUIRED_ROLES
        hospital = None
        if role.name.lower() == "hospital":
            reg_no = form.registration_no.data.strip().upper()
            hospital = Hospital.query.filter(db.func.upper(Hospital.registration_no) == reg_no).first()
            if hospital is None:
                hospital = Hospital(name=form.hospital_name.data.strip(), registration_no=reg_no,
                                    city=form.hospital_city.data.strip(),
                                    address=(form.hospital_address.data or "").strip() or None,
                                    contact_number=phone, email=email, contact_person=form.full_name.data.strip(),
                                    status=HOSPITAL_PENDING)
                db.session.add(hospital)
                db.session.flush()
        user = User(full_name=form.full_name.data.strip(), email=email, phone=phone,
                    role_id=role.id, is_active=not needs_approval, password_hash="x",
                    hospital_id=hospital.id if hospital else None)
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.flush()
        audit("register", "user", user.id,
              f"role={role.name} approval_required={needs_approval}" + (f" hospital={hospital.id}" if hospital else ""), user=user)
        if needs_approval:
            admin_role = Role.query.filter_by(name="Admin").first()
            for admin in (User.query.filter_by(role_id=admin_role.id, is_active=True).all() if admin_role else []):
                db.session.add(Notification(
                    user_id=admin.id, title="Account awaiting approval",
                    message=f"{user.full_name} ({user.email}) registered as {role.name}"
                            + (f" for {hospital.name} (reg. {hospital.registration_no})" if hospital else "")
                            + " and needs approval."))
        db.session.commit()
        if needs_approval:
            flash("Registration received. A hospital/blood-bank account must be approved by an administrator "
                  "before you can sign in.", "info")
        else:
            flash("Registration successful. Please login.", "success")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        flash_form_errors(form)
    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return _dashboard_for(current_user)

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter(db.func.lower(User.email) == email).first()
        max_failed = current_app.config["MAX_FAILED_LOGINS"]
        lock_minutes = current_app.config["LOCKOUT_MINUTES"]

        if user is None:
            check_password_hash(_DUMMY_HASH, form.password.data)  # constant-ish timing
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form)

        if user.is_locked:
            remaining = max(1, int((user.locked_until - utcnow()).total_seconds() // 60) + 1)
            flash(f"Too many failed attempts. Try again in about {remaining} minute(s).", "warning")
            return render_template("auth/login.html", form=form), 429

        if not user.check_password(form.password.data):
            user.failed_login_count = (user.failed_login_count or 0) + 1
            if user.failed_login_count >= max_failed:
                user.locked_until = utcnow() + timedelta(minutes=lock_minutes)
                user.failed_login_count = 0
                audit("login_locked", "user", user.id, f"locked for {lock_minutes} min", user=user)
            db.session.commit()
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form)

        if not user.is_active:
            audit("login_blocked_inactive", "user", user.id, user=user)
            db.session.commit()
            flash("Your account is not active. It may be awaiting administrator approval or has been disabled.", "warning")
            return render_template("auth/login.html", form=form)

        user.failed_login_count = 0
        user.locked_until = None
        user.last_login_at = utcnow()
        session.clear()
        login_user(user, remember=False)
        session.permanent = True
        audit("login", "user", user.id, user=user)
        db.session.commit()
        flash(f"Welcome {user.full_name}.", "success")
        return redirect(_safe_next(request.args.get("next")) or url_for(DASHBOARD_ENDPOINTS.get(user.role_name, "auth.account")))

    if request.method == "POST":
        flash_form_errors(form)
    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    audit("logout", "user", current_user.id)
    db.session.commit()
    logout_user()
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Current password is incorrect.", "danger")
        else:
            current_user.set_password(form.new_password.data)
            audit("password_changed", "user", current_user.id)
            db.session.commit()
            flash("Password changed successfully.", "success")
            return redirect(url_for("auth.account"))
    elif request.method == "POST":
        flash_form_errors(form)
    return render_template("auth/account.html", form=form)
