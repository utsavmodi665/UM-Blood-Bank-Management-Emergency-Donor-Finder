from datetime import date, timedelta

from flask import Blueprint, abort, current_app, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.blood_request import STATUS_PENDING, STATUS_WAITING, BloodRequest
from app.models.blood_issue import BloodIssue
from app.models.donor import Donor
from app.services.donor_service import eligibility
from app.services.inventory_service import InventoryService
from app.utils.auth import roles_required

dashboard_bp = Blueprint("dashboard", __name__)

ENDPOINTS = {
    "admin": "admin.dashboard",
    "donor": "dashboard.donor",
    "hospital": "hospital.dashboard",
    "blood bank": "dashboard.blood_bank",
    "patient": "dashboard.patient",
}


@dashboard_bp.route("/dashboard")
@login_required
def dashboard():
    endpoint = ENDPOINTS.get(current_user.role_name)
    if endpoint is None:
        abort(403)
    return redirect(url_for(endpoint))


@dashboard_bp.route("/dashboard/patient")
@roles_required("patient")
def patient():
    mine = BloodRequest.query.filter_by(created_by_id=current_user.id)
    counts = dict(db.session.query(BloodRequest.status, db.func.count(BloodRequest.id))
                  .filter(BloodRequest.created_by_id == current_user.id).group_by(BloodRequest.status).all())
    return render_template(
        "dashboard/patient.html",
        requests=mine.order_by(BloodRequest.created_at.desc()).limit(10).all(),
        counts=counts, total=sum(counts.values()),
    )


@dashboard_bp.route("/dashboard/donor")
@roles_required("donor")
def donor():
    profile = Donor.query.filter_by(user_id=current_user.id).first()
    eligible, reason, next_date = (None, None, None)
    history = []
    if profile:
        eligible, reason, next_date = eligibility(profile)
        history = sorted(profile.donations, key=lambda d: d.donation_date or date.min, reverse=True)[:10]
    return render_template("dashboard/donor.html", profile=profile, eligible=eligible, reason=reason,
                           next_date=next_date, history=history)


@dashboard_bp.route("/dashboard/blood-bank")
@roles_required("blood bank")
def blood_bank():
    totals = InventoryService.totals_by_group("Whole Blood")
    low = current_app.config["LOW_STOCK_THRESHOLD"]
    open_requests = BloodRequest.query.filter(BloodRequest.status.in_([STATUS_PENDING, STATUS_WAITING]))
    today_start = date.today()
    return render_template(
        "dashboard/blood_bank.html",
        totals=totals, low_threshold=low,
        pending=BloodRequest.query.filter_by(status=STATUS_PENDING).count(),
        waiting=BloodRequest.query.filter_by(status=STATUS_WAITING).count(),
        emergencies=open_requests.filter(BloodRequest.priority == "Emergency").count(),
        expiring=InventoryService.expiring_soon(),
        expired_units=InventoryService.expired_units(),
        recent=open_requests.order_by(BloodRequest.created_at.desc()).limit(6).all(),
        issues_today=BloodIssue.query.filter(BloodIssue.issue_date >= today_start).count(),
        available_donors=Donor.query.filter_by(available=True).count(),
    )
