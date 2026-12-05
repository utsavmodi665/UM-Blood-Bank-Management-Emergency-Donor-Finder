"""Blood requests for blood-bank staff/admin (full workflow) and patients (own requests).

Hospitals use their dedicated portal (app.hospital); they are intentionally not allowed here.
"""
from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.blood_request import blood_request_bp
from app.blood_request.forms import BloodRequestForm
from app.extensions import db
from app.models.blood_request import (
    OPEN_STATUSES, REQUEST_STATUSES, STATUS_CANCELLED, STATUS_ISSUED, STATUS_PENDING, STATUS_REJECTED,
    STATUS_WAITING, BloodRequest,
)
from app.services.blood_issue_service import BloodIssueService
from app.services.inventory_service import BLOOD_GROUPS, InventoryService
from app.services.request_service import (
    apply_form, find_duplicate, notify_requesters, notify_staff_new_request, record_decision,
)
from app.utils.audit import audit
from app.utils.auth import STAFF_ROLES, role_name, roles_required
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate

REQUEST_ROLES = ("admin", "blood bank", "patient")


def visible_requests():
    """Staff see every request; patients see only their own."""
    query = BloodRequest.query
    if role_name() not in STAFF_ROLES:
        query = query.filter(BloodRequest.created_by_id == current_user.id)
    return query


def get_visible_or_404(id):
    return visible_requests().filter(BloodRequest.id == id).first_or_404()


@blood_request_bp.route("/")
@roles_required(*REQUEST_ROLES)
def index():
    base = visible_requests()
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    group = request.args.get("blood_group", "")
    priority = request.args.get("priority", "")

    query = base
    if q:
        like = f"%{q}%"
        query = query.filter(or_(BloodRequest.patient_name.ilike(like), BloodRequest.hospital_name.ilike(like),
                                 BloodRequest.doctor_name.ilike(like)))
    if status in REQUEST_STATUSES:
        query = query.filter(BloodRequest.status == status)
    if group in BLOOD_GROUPS:
        query = query.filter(BloodRequest.blood_group == group)
    if priority:
        query = query.filter(BloodRequest.priority == priority)

    priority_rank = db.case((BloodRequest.priority == "Emergency", 0), (BloodRequest.priority == "High", 1),
                            (BloodRequest.priority == "Normal", 2), else_=3)
    pagination = paginate(query.order_by(priority_rank, BloodRequest.created_at.desc()))

    counts = dict(db.session.query(BloodRequest.status, db.func.count(BloodRequest.id))
                  .filter(BloodRequest.id.in_(base.with_entities(BloodRequest.id))).group_by(BloodRequest.status).all())
    stats = {"total": sum(counts.values()), "pending": counts.get(STATUS_PENDING, 0),
             "issued": counts.get(STATUS_ISSUED, 0), "waiting": counts.get(STATUS_WAITING, 0)}
    return render_template("blood_request/list.html", requests=pagination.items, pagination=pagination, stats=stats,
                           filters={"q": q, "status": status, "blood_group": group, "priority": priority},
                           statuses=REQUEST_STATUSES, blood_groups=BLOOD_GROUPS)


@blood_request_bp.route("/add", methods=["GET", "POST"])
@roles_required(*REQUEST_ROLES)
def add():
    form = BloodRequestForm()
    if form.validate_on_submit():
        dup = find_duplicate(patient_name=form.patient_name.data, blood_group=form.blood_group.data,
                             component=form.component.data, created_by_id=current_user.id)
        if dup:
            flash(f"An identical open request already exists ({dup.reference}). Duplicate not created.", "warning")
            return redirect(url_for("blood_request.view", id=dup.id))
        blood_request = BloodRequest(status=STATUS_PENDING, created_by_id=current_user.id)
        apply_form(blood_request, form)
        db.session.add(blood_request)
        db.session.flush()
        audit("request_created", "blood_request", blood_request.id,
              f"{blood_request.units}u {blood_request.blood_group} {blood_request.component} priority={blood_request.priority}")
        notify_staff_new_request(blood_request)
        db.session.commit()
        flash("Blood request created successfully.", "success")
        return redirect(url_for("blood_request.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("blood_request/add.html", form=form)


@blood_request_bp.route("/edit/<int:id>", methods=["GET", "POST"])
@roles_required(*REQUEST_ROLES)
def edit(id):
    blood_request = get_visible_or_404(id)
    if blood_request.status not in OPEN_STATUSES:
        flash(f"{blood_request.status} requests cannot be edited.", "warning")
        return redirect(url_for("blood_request.index"))

    form = BloodRequestForm(obj=blood_request)
    if form.validate_on_submit():
        apply_form(blood_request, form, hospital=blood_request.hospital)
        audit("request_updated", "blood_request", blood_request.id)
        db.session.commit()
        flash("Blood request updated successfully.", "success")
        return redirect(url_for("blood_request.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("blood_request/edit.html", form=form, blood_request=blood_request)


@blood_request_bp.route("/delete/<int:id>", methods=["POST"])
@roles_required("admin")
def delete(id):
    blood_request = BloodRequest.query.get_or_404(id)
    if blood_request.status == STATUS_ISSUED:
        flash("Issued requests are part of the dispensing record and cannot be deleted.", "warning")
        return redirect(url_for("blood_request.index"))
    try:
        audit("request_deleted", "blood_request", blood_request.id, f"patient={blood_request.patient_name}")
        db.session.delete(blood_request)
        db.session.commit()
        flash("Blood request deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("This request is referenced by other records and cannot be deleted.", "danger")
    return redirect(url_for("blood_request.index"))


@blood_request_bp.route("/approve/<int:id>", methods=["POST"])
@roles_required("admin", "blood bank")
def approve(id):
    blood_request = BloodRequest.query.filter_by(id=id).with_for_update().first_or_404()
    note = request.form.get("note", "")

    if blood_request.status not in OPEN_STATUSES:
        flash(f"Requests with status '{blood_request.status}' cannot be approved.", "warning")
        return redirect(url_for("blood_request.index"))

    component = blood_request.component or "Whole Blood"
    if not InventoryService.check_stock(blood_request.blood_group, blood_request.units, component):
        blood_request.status = STATUS_WAITING
        record_decision(blood_request, current_user, "Stock currently insufficient; searching for donors.")
        audit("request_waiting", "blood_request", blood_request.id, "insufficient stock")
        notify_requesters(blood_request, "Request waiting for stock",
                          f"{blood_request.reference} ({blood_request.units}u {blood_request.blood_group} {component}) is "
                          "waiting: stock is currently insufficient. The blood bank is arranging donors.")
        db.session.commit()
        flash("Insufficient inventory. Showing compatible donor recommendations.", "warning")
        return redirect(url_for("ai.recommend", id=blood_request.id))

    try:
        if not InventoryService.deduct_stock(blood_request.blood_group, blood_request.units, component, commit=False):
            db.session.rollback()
            flash("Stock deduction failed. Check inventory levels.", "danger")
            return redirect(url_for("blood_request.index"))
        issue = BloodIssueService.create_issue(blood_request, issued_by=current_user.full_name)
        blood_request.status = STATUS_ISSUED
        record_decision(blood_request, current_user, note)
        db.session.flush()
        audit("request_issued", "blood_request", blood_request.id,
              f"{blood_request.units}u {blood_request.blood_group} {component} issue#{issue.id}")
        notify_requesters(blood_request, "Blood issued",
                          f"{blood_request.reference}: {blood_request.units} unit(s) of {blood_request.blood_group} "
                          f"{component} issued. You can print the issue slip from your portal.")
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    flash("Stock allocated and blood issued successfully.", "success")
    return redirect(url_for("blood_request.index"))


@blood_request_bp.route("/reject/<int:id>", methods=["POST"])
@roles_required(*REQUEST_ROLES)
def reject(id):
    """Staff reject (reason required, shown to the requester). Patients cancel their own request."""
    blood_request = get_visible_or_404(id)
    if blood_request.status not in OPEN_STATUSES:
        flash("This request has already been finalized and cannot be changed.", "warning")
        return redirect(url_for("blood_request.index"))

    if role_name() in STAFF_ROLES:
        note = request.form.get("note", "").strip()
        if len(note) < 3:
            flash("Please give a reason for rejecting the request.", "warning")
            return redirect(url_for("blood_request.view", id=blood_request.id))
        blood_request.status = STATUS_REJECTED
        record_decision(blood_request, current_user, note)
        audit("request_rejected", "blood_request", blood_request.id, note[:200])
        notify_requesters(blood_request, "Request rejected",
                          f"{blood_request.reference} ({blood_request.units}u {blood_request.blood_group}) was rejected: {note[:200]}")
        flash("Blood request rejected.", "success")
    else:
        blood_request.status = STATUS_CANCELLED
        record_decision(blood_request, current_user, "Cancelled by requester")
        audit("request_cancelled", "blood_request", blood_request.id)
        flash("Blood request cancelled.", "success")
    db.session.commit()
    return redirect(url_for("blood_request.index"))


@blood_request_bp.route("/view/<int:id>")
@roles_required(*REQUEST_ROLES)
def view(id):
    return render_template("blood_request/view.html", request=get_visible_or_404(id))
