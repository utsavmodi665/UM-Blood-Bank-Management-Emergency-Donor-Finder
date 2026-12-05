"""Hospital module.

Two separate audiences share this blueprint:

* **Hospital portal** (role ``hospital``): every page is scoped to the signed-in user's own hospital.
  Hospitals never see donors, other hospitals, global inventory counts, reports or admin screens.
* **Registry management** (roles ``admin`` / ``blood bank``): verify, suspend, edit and review hospitals.
"""
from datetime import date, datetime, timedelta
from functools import wraps

from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.blood_request.forms import HospitalRequestForm
from app.extensions import db
from app.models.blood_issue import BloodIssue
from app.models.blood_request import (
    OPEN_STATUSES, REQUEST_STATUSES, STATUS_CANCELLED, STATUS_ISSUED, STATUS_PENDING, STATUS_REJECTED,
    STATUS_WAITING, BloodRequest,
)
from app.models.user import User
from app.services.inventory_service import BLOOD_GROUPS, COMPONENTS, InventoryService
from app.services.notification_service import notify
from app.services.request_service import (
    apply_form, find_duplicate, notify_staff_new_request, over_open_limit, record_decision,
)
from app.utils.audit import audit
from app.utils.auth import role_name, roles_required
from app.utils.csvutil import csv_response
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate
from app.utils.timeutil import utcnow

from . import hospital_bp
from .forms import HospitalForm, HospitalProfileForm, HospitalSetupForm
from .models import HOSPITAL_ACTIVE, HOSPITAL_PENDING, HOSPITAL_STATUSES, HOSPITAL_SUSPENDED, Hospital

MANAGE_ROLES = ("admin", "blood bank")


# --------------------------------------------------------------------------- helpers
def portal_required(view):
    """Hospital login that is linked to a hospital record (otherwise sent to onboarding)."""

    @wraps(view)
    @roles_required("hospital")
    def wrapped(*args, **kwargs):
        if not current_user.hospital_id:
            return redirect(url_for("hospital.setup"))
        return view(*args, **kwargs)

    return wrapped


def my_hospital() -> Hospital:
    return current_user.hospital


def my_requests():
    return BloodRequest.query.filter(BloodRequest.hospital_id == current_user.hospital_id)


def get_my_request_or_404(id):
    return my_requests().filter(BloodRequest.id == id).first_or_404()


def require_active_hospital():
    """Raise-style guard for actions that create demand on the blood bank."""
    hospital = my_hospital()
    if hospital.status == HOSPITAL_ACTIVE:
        return None
    if hospital.status == HOSPITAL_SUSPENDED:
        flash("Your hospital account is suspended. Please contact the blood bank.", "danger")
    else:
        flash("Your hospital is awaiting verification by the blood bank. You can raise requests once it is verified.", "warning")
    return redirect(url_for("hospital.dashboard"))


# --------------------------------------------------------------------------- portal: onboarding
@hospital_bp.route("/setup", methods=["GET", "POST"])
@roles_required("hospital")
def setup():
    if current_user.hospital_id:
        return redirect(url_for("hospital.dashboard"))
    form = HospitalSetupForm()
    if form.validate_on_submit():
        reg_no = form.registration_no.data.strip().upper()
        existing = Hospital.query.filter(db.func.upper(Hospital.registration_no) == reg_no).first()
        if existing:
            current_user.hospital_id = existing.id
            audit("hospital_joined", "hospital", existing.id, "linked via registration number")
            flash(f"You are linked to {existing.name}.", "success")
        else:
            hospital = Hospital(name=form.name.data.strip(), registration_no=reg_no, city=form.city.data.strip(),
                                address=(form.address.data or "").strip() or None, contact_person=current_user.full_name,
                                contact_number=current_user.phone, email=current_user.email, status=HOSPITAL_PENDING)
            db.session.add(hospital)
            db.session.flush()
            current_user.hospital_id = hospital.id
            audit("hospital_registered", "hospital", hospital.id, hospital.name)
            for staff_id in _staff_ids():
                notify(staff_id, "Hospital awaiting verification", f"{hospital.name} (reg. {reg_no}) needs verification.")
            flash("Hospital submitted. The blood bank will verify it shortly.", "success")
        db.session.commit()
        return redirect(url_for("hospital.dashboard"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("hospital/setup.html", form=form)


def _staff_ids():
    from app.services.request_service import blood_bank_staff_ids
    return blood_bank_staff_ids()


# --------------------------------------------------------------------------- portal: dashboard
@hospital_bp.route("/dashboard")
@portal_required
def dashboard():
    hospital = my_hospital()
    base = my_requests()
    counts = dict(db.session.query(BloodRequest.status, db.func.count(BloodRequest.id))
                  .filter(BloodRequest.hospital_id == hospital.id).group_by(BloodRequest.status).all())
    month_start = datetime.combine(date.today().replace(day=1), datetime.min.time())
    units_month = (db.session.query(db.func.coalesce(db.func.sum(BloodRequest.units), 0))
                   .filter(BloodRequest.hospital_id == hospital.id, BloodRequest.status == STATUS_ISSUED,
                           BloodRequest.decided_at >= month_start).scalar() or 0)
    emergencies = base.filter(BloodRequest.priority == "Emergency", BloodRequest.status.in_(OPEN_STATUSES)).count()
    matrix = InventoryService.availability_matrix()["Whole Blood"]
    return render_template(
        "hospital/dashboard.html", hospital=hospital,
        stats={"total": sum(counts.values()), "open": sum(counts.get(s, 0) for s in OPEN_STATUSES),
               "issued": counts.get(STATUS_ISSUED, 0), "rejected": counts.get(STATUS_REJECTED, 0),
               "emergencies": emergencies, "units_month": int(units_month)},
        recent=base.order_by(BloodRequest.created_at.desc()).limit(6).all(), availability=matrix,
        team_count=User.query.filter_by(hospital_id=hospital.id, is_active=True).count(),
    )


# --------------------------------------------------------------------------- portal: requests
@hospital_bp.route("/requests")
@portal_required
def requests():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    group = request.args.get("blood_group", "")
    query = my_requests()
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(BloodRequest.patient_name.ilike(like), BloodRequest.doctor_name.ilike(like)))
    if status in REQUEST_STATUSES:
        query = query.filter(BloodRequest.status == status)
    if group in BLOOD_GROUPS:
        query = query.filter(BloodRequest.blood_group == group)
    rank = db.case((BloodRequest.priority == "Emergency", 0), (BloodRequest.priority == "High", 1), else_=2)
    # open requests first, then newest
    open_first = db.case((BloodRequest.status.in_(OPEN_STATUSES), 0), else_=1)
    pagination = paginate(query.order_by(open_first, rank, BloodRequest.created_at.desc()))
    return render_template("hospital/requests.html", hospital=my_hospital(), requests=pagination.items,
                           pagination=pagination, statuses=REQUEST_STATUSES, blood_groups=BLOOD_GROUPS,
                           filters={"q": q, "status": status, "blood_group": group})


@hospital_bp.route("/requests/new", methods=["GET", "POST"])
@portal_required
def request_new():
    guard = require_active_hospital()
    if guard:
        return guard
    hospital = my_hospital()
    form = HospitalRequestForm()
    if request.method == "GET" and not form.contact_number.data:
        form.contact_number.data = hospital.emergency_contact or hospital.contact_number
    if form.validate_on_submit():
        if over_open_limit(hospital.id):
            flash("Your hospital has too many open requests. Please wait for some to be processed or cancel old ones.", "warning")
            return render_template("hospital/request_form.html", form=form, hospital=hospital, editing=None)
        dup = find_duplicate(patient_name=form.patient_name.data, blood_group=form.blood_group.data,
                             component=form.component.data, hospital_id=hospital.id)
        if dup:
            flash(f"An identical open request for this patient already exists ({dup.reference}). No duplicate was created.", "warning")
            return redirect(url_for("hospital.request_view", id=dup.id))
        blood_request = BloodRequest(status=STATUS_PENDING, created_by_id=current_user.id)
        apply_form(blood_request, form, hospital=hospital)
        db.session.add(blood_request)
        db.session.flush()
        audit("request_created", "blood_request", blood_request.id,
              f"hospital={hospital.id} {blood_request.units}u {blood_request.blood_group} {blood_request.component} "
              f"priority={blood_request.priority}")
        notify_staff_new_request(blood_request)
        db.session.commit()
        flash(f"Request {blood_request.reference} sent to the blood bank.", "success")
        return redirect(url_for("hospital.request_view", id=blood_request.id))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("hospital/request_form.html", form=form, hospital=hospital, editing=None)


@hospital_bp.route("/requests/<int:id>")
@portal_required
def request_view(id):
    blood_request = get_my_request_or_404(id)
    issue = BloodIssue.query.filter_by(request_id=blood_request.id).order_by(BloodIssue.id.desc()).first()
    timeline = [{"when": blood_request.created_at, "title": "Request submitted",
                 "text": f"by {blood_request.created_by.full_name}" if blood_request.created_by else "", "kind": "info"}]
    if blood_request.decided_at:
        kinds = {STATUS_ISSUED: ("Blood issued", "success"), STATUS_REJECTED: ("Request rejected", "danger"),
                 STATUS_WAITING: ("Waiting for stock / donors", "warning"), STATUS_CANCELLED: ("Request cancelled", "dark")}
        title, kind = kinds.get(blood_request.status, ("Updated by blood bank", "info"))
        text = blood_request.decision_note or ""
        if blood_request.decided_by and blood_request.status != STATUS_CANCELLED:
            text = (text + " " if text else "") + f"({blood_request.decided_by.full_name})"
        timeline.append({"when": blood_request.decided_at, "title": title, "text": text, "kind": kind})
    if issue and issue.issue_date:
        timeline.append({"when": issue.issue_date, "title": f"Issue slip #{issue.id} generated",
                         "text": f"{issue.units} unit(s) {issue.component}", "kind": "success"})
    timeline.sort(key=lambda e: e["when"])
    return render_template("hospital/request_view.html", hospital=my_hospital(), r=blood_request, issue=issue,
                           timeline=timeline, can_change=blood_request.status in OPEN_STATUSES)


@hospital_bp.route("/requests/<int:id>/edit", methods=["GET", "POST"])
@portal_required
def request_edit(id):
    blood_request = get_my_request_or_404(id)
    if blood_request.status not in OPEN_STATUSES:
        flash(f"A {blood_request.status.lower()} request can no longer be edited.", "warning")
        return redirect(url_for("hospital.request_view", id=id))
    guard = require_active_hospital()
    if guard:
        return guard
    form = HospitalRequestForm(obj=blood_request)
    if form.validate_on_submit():
        apply_form(blood_request, form, hospital=my_hospital())
        audit("request_updated", "blood_request", blood_request.id, f"hospital={blood_request.hospital_id}")
        for staff_id in _staff_ids():
            notify(staff_id, "Request updated", f"{blood_request.reference} was edited by {my_hospital().name}.")
        db.session.commit()
        flash("Request updated.", "success")
        return redirect(url_for("hospital.request_view", id=id))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("hospital/request_form.html", form=form, hospital=my_hospital(), editing=blood_request)


@hospital_bp.route("/requests/<int:id>/cancel", methods=["POST"])
@portal_required
def request_cancel(id):
    blood_request = get_my_request_or_404(id)
    if blood_request.status not in OPEN_STATUSES:
        flash("Only open requests can be cancelled.", "warning")
        return redirect(url_for("hospital.request_view", id=id))
    blood_request.status = STATUS_CANCELLED
    record_decision(blood_request, current_user, request.form.get("note") or "Cancelled by hospital")
    audit("request_cancelled", "blood_request", blood_request.id, f"hospital={blood_request.hospital_id}")
    for staff_id in _staff_ids():
        notify(staff_id, "Request cancelled", f"{blood_request.reference} was cancelled by {my_hospital().name}.")
    db.session.commit()
    flash("Request cancelled.", "success")
    return redirect(url_for("hospital.requests"))


@hospital_bp.route("/requests/export.csv")
@portal_required
def export_requests():
    rows = ((r.reference, r.created_at, r.patient_name, r.blood_group, r.component, r.units, r.priority, r.status,
             r.required_date, r.decision_note) for r in my_requests().order_by(BloodRequest.id))
    audit("report_exported", "hospital_requests", current_user.hospital_id)
    db.session.commit()
    return csv_response(f"hospital_requests_{date.today():%Y%m%d}.csv",
                        ["Reference", "Created", "Patient", "Blood group", "Component", "Units", "Priority", "Status",
                         "Required date", "Blood bank note"], rows)


# --------------------------------------------------------------------------- portal: availability / issues / profile
@hospital_bp.route("/availability")
@portal_required
def availability():
    return render_template("hospital/availability.html", hospital=my_hospital(),
                           matrix=InventoryService.availability_matrix(), groups=BLOOD_GROUPS, components=COMPONENTS)


def _my_issues():
    return (BloodIssue.query.join(BloodRequest, BloodIssue.request_id == BloodRequest.id)
            .filter(BloodRequest.hospital_id == current_user.hospital_id))


@hospital_bp.route("/issues")
@portal_required
def issues():
    pagination = paginate(_my_issues().order_by(BloodIssue.issue_date.desc(), BloodIssue.id.desc()))
    total_units = (_my_issues().with_entities(db.func.coalesce(db.func.sum(BloodIssue.units), 0)).scalar() or 0)
    return render_template("hospital/issues.html", hospital=my_hospital(), issues=pagination.items,
                           pagination=pagination, total_units=total_units)


@hospital_bp.route("/issues/<int:id>/slip")
@portal_required
def issue_slip(id):
    issue = _my_issues().filter(BloodIssue.id == id).first_or_404()
    return render_template("blood_issue/print_report.html", issue=issue)


@hospital_bp.route("/profile", methods=["GET", "POST"])
@portal_required
def profile():
    hospital = my_hospital()
    form = HospitalProfileForm(obj=hospital)
    if form.validate_on_submit():
        hospital.contact_person = form.contact_person.data.strip()
        hospital.contact_number = form.contact_number.data.strip()
        hospital.emergency_contact = (form.emergency_contact.data or "").strip() or None
        hospital.email = form.email.data.strip()
        hospital.city = form.city.data.strip()
        hospital.address = (form.address.data or "").strip() or None
        audit("hospital_profile_updated", "hospital", hospital.id)
        db.session.commit()
        flash("Hospital profile updated.", "success")
        return redirect(url_for("hospital.profile"))
    if request.method == "POST":
        flash_form_errors(form)
    team = User.query.filter_by(hospital_id=hospital.id).order_by(User.full_name).all()
    return render_template("hospital/profile.html", hospital=hospital, form=form, team=team)


# --------------------------------------------------------------------------- registry management (staff)
def _blank_to_none(form):
    for name in ("registration_no", "address", "city", "contact_person", "contact_number", "emergency_contact", "email"):
        field = getattr(form, name)
        field.data = (field.data or "").strip() or None


@hospital_bp.route("/")
@roles_required(*MANAGE_ROLES)
def index():
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    query = Hospital.query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(Hospital.name.ilike(like), Hospital.city.ilike(like), Hospital.registration_no.ilike(like)))
    if status in HOSPITAL_STATUSES:
        query = query.filter(Hospital.status == status)
    # hospitals waiting for verification first
    pending_first = db.case((Hospital.status == HOSPITAL_PENDING, 0), else_=1)
    pagination = paginate(query.order_by(pending_first, Hospital.name))
    stats = {
        "total": Hospital.query.count(),
        "active": Hospital.query.filter(Hospital.status == HOSPITAL_ACTIVE).count(),
        "pending": Hospital.query.filter(Hospital.status == HOSPITAL_PENDING).count(),
        "suspended": Hospital.query.filter(Hospital.status == HOSPITAL_SUSPENDED).count(),
    }
    return render_template("hospital/list.html", hospitals=pagination.items, pagination=pagination, stats=stats,
                           q=q, status=status, statuses=HOSPITAL_STATUSES)


@hospital_bp.route("/add", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def add():
    form = HospitalForm()
    if form.validate_on_submit():
        _blank_to_none(form)
        hospital = Hospital(status=HOSPITAL_ACTIVE, verified_at=utcnow())  # created by staff => verified
        form.populate_obj(hospital)
        hospital.name = hospital.name.strip()
        db.session.add(hospital)
        try:
            db.session.flush()
            audit("hospital_created", "hospital", hospital.id, hospital.name)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Unable to save hospital. Registration number may already exist.", "danger")
            return render_template("hospital/add.html", form=form)
        flash("Hospital added successfully.", "success")
        return redirect(url_for("hospital.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("hospital/add.html", form=form)


@hospital_bp.route("/view/<int:id>")
@roles_required(*MANAGE_ROLES)
def view(id):
    hospital = Hospital.query.get_or_404(id)
    counts = dict(db.session.query(BloodRequest.status, db.func.count(BloodRequest.id))
                  .filter(BloodRequest.hospital_id == id).group_by(BloodRequest.status).all())
    recent = BloodRequest.query.filter_by(hospital_id=id).order_by(BloodRequest.created_at.desc()).limit(8).all()
    return render_template("hospital/view.html", hospital=hospital, counts=counts, recent=recent,
                           team=User.query.filter_by(hospital_id=id).order_by(User.full_name).all())


@hospital_bp.route("/edit/<int:id>", methods=["GET", "POST"])
@roles_required(*MANAGE_ROLES)
def edit(id):
    hospital = Hospital.query.get_or_404(id)
    form = HospitalForm(obj=hospital)
    if form.validate_on_submit():
        _blank_to_none(form)
        form.populate_obj(hospital)
        try:
            audit("hospital_updated", "hospital", hospital.id, hospital.name)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Unable to update hospital. Registration number may already exist.", "danger")
            return render_template("hospital/edit.html", form=form, hospital=hospital)
        flash("Hospital updated successfully.", "success")
        return redirect(url_for("hospital.view", id=id))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("hospital/edit.html", form=form, hospital=hospital)


@hospital_bp.route("/<int:id>/status", methods=["POST"])
@roles_required(*MANAGE_ROLES)
def set_status(id):
    """Verify / suspend / reactivate a hospital. Suspended hospitals cannot raise requests."""
    hospital = Hospital.query.get_or_404(id)
    new_status = request.form.get("status", "")
    if new_status not in (HOSPITAL_ACTIVE, HOSPITAL_SUSPENDED):
        abort(400)
    if hospital.status == new_status:
        return redirect(url_for("hospital.view", id=id))
    old = hospital.status
    hospital.status = new_status
    if new_status == HOSPITAL_ACTIVE and not hospital.verified_at:
        hospital.verified_at = utcnow()
    audit("hospital_status_changed", "hospital", hospital.id, f"{old} -> {new_status}")
    title = {"Active": "Hospital verified", "Suspended": "Hospital suspended"}[new_status]
    message = ("Your hospital has been verified. You can now raise blood requests."
               if new_status == HOSPITAL_ACTIVE and old == HOSPITAL_PENDING else
               f"Your hospital status is now {new_status}.")
    for user in User.query.filter_by(hospital_id=hospital.id).all():
        notify(user.id, title, message)
    db.session.commit()
    flash(f"{hospital.name} is now {new_status}.", "success")
    return redirect(request.referrer or url_for("hospital.view", id=id))


@hospital_bp.route("/delete/<int:id>", methods=["POST"])
@roles_required("admin")
def delete(id):
    hospital = Hospital.query.get_or_404(id)
    if hospital.requests:
        flash("This hospital has blood requests linked to it and cannot be deleted. Suspend it instead.", "warning")
        return redirect(url_for("hospital.index"))
    try:
        audit("hospital_deleted", "hospital", hospital.id, hospital.name)
        db.session.delete(hospital)
        db.session.commit()
        flash("Hospital deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Hospital could not be deleted because other records depend on it.", "danger")
    return redirect(url_for("hospital.index"))
