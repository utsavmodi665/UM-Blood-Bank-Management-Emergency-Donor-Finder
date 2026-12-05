from datetime import date, datetime, timedelta

from flask import render_template, request

from app.extensions import db
from app.hospital.models import Hospital
from app.models.blood_issue import BloodIssue
from app.models.blood_request import STATUS_ISSUED, STATUS_PENDING, STATUS_REJECTED, STATUS_WAITING, BloodRequest
from app.models.donation import Donation
from app.models.donor import Donor
from app.models.inventory import Inventory
from app.models.user import User
from app.services.inventory_service import InventoryService
from app.utils.audit import audit
from app.utils.auth import roles_required
from app.utils.csvutil import csv_response

from . import reports_bp

REPORT_ROLES = ("admin", "blood bank")


def _parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date() if value else None
    except ValueError:
        return None


def _range():
    start = _parse_date(request.args.get("from"))
    end = _parse_date(request.args.get("to"))
    return start, end


def _between(query, column, start, end):
    if start:
        query = query.filter(column >= datetime.combine(start, datetime.min.time()))
    if end:
        query = query.filter(column < datetime.combine(end + timedelta(days=1), datetime.min.time()))
    return query


@reports_bp.route("/")
@roles_required(*REPORT_ROLES)
def index():
    start, end = _range()
    requests_q = _between(BloodRequest.query, BloodRequest.created_at, start, end)
    issues_q = _between(BloodIssue.query, BloodIssue.issue_date, start, end)
    donations_q = Donation.query
    if start:
        donations_q = donations_q.filter(Donation.donation_date >= start)
    if end:
        donations_q = donations_q.filter(Donation.donation_date <= end)

    totals = InventoryService.totals_by_group()
    units_issued = issues_q.with_entities(db.func.coalesce(db.func.sum(BloodIssue.units), 0)).scalar() or 0
    units_donated = donations_q.with_entities(db.func.coalesce(db.func.sum(Donation.units), 0)).scalar() or 0

    return render_template(
        "reports/index.html",
        total_donors=Donor.query.count(),
        total_requests=requests_q.count(),
        total_inventory=Inventory.query.count(),
        total_issues=issues_q.count(),
        total_hospitals=Hospital.query.count(),
        total_users=User.query.count(),
        pending_requests=requests_q.filter(BloodRequest.status.in_([STATUS_PENDING, STATUS_WAITING])).count(),
        approved_requests=requests_q.filter(BloodRequest.status == STATUS_ISSUED).count(),
        rejected_requests=requests_q.filter(BloodRequest.status == STATUS_REJECTED).count(),
        blood_group_stats=list(totals.items()),
        units_issued=units_issued,
        units_donated=units_donated,
        expired_units=InventoryService.expired_units(),
        start=start, end=end,
        date_args={k: v for k, v in (("from", start), ("to", end)) if v},
    )


@reports_bp.route("/export/<kind>.csv")
@roles_required(*REPORT_ROLES)
def export(kind):
    start, end = _range()
    if kind == "requests":
        q = _between(BloodRequest.query, BloodRequest.created_at, start, end).order_by(BloodRequest.id)
        header = ["ID", "Created", "Patient", "Hospital", "Blood group", "Units", "Priority", "Status", "Required date"]
        rows = ((r.id, r.created_at, r.patient_name, r.hospital_name, r.blood_group, r.units, r.priority, r.status,
                 r.required_date) for r in q)
    elif kind == "issues":
        q = _between(BloodIssue.query, BloodIssue.issue_date, start, end).order_by(BloodIssue.id)
        header = ["ID", "Issue date", "Patient", "Hospital", "Blood group", "Component", "Units", "Issued by", "Request ID"]
        rows = ((i.id, i.issue_date, i.patient_name, i.hospital_name, i.blood_group, i.component, i.units, i.issued_by,
                 i.request_id) for i in q)
    elif kind == "inventory":
        q = Inventory.query.order_by(Inventory.blood_group, Inventory.expiry_date)
        header = ["ID", "Blood group", "Component", "Units", "Expiry date", "Expired"]
        rows = ((i.id, i.blood_group, i.component, i.units, i.expiry_date,
                 "yes" if i.expiry_date and i.expiry_date < date.today() else "no") for i in q)
    elif kind == "donations":
        q = Donation.query.order_by(Donation.donation_date, Donation.id)
        if start:
            q = q.filter(Donation.donation_date >= start)
        if end:
            q = q.filter(Donation.donation_date <= end)
        header = ["ID", "Date", "Donor", "Blood group", "Component", "Units"]
        rows = ((d.id, d.donation_date, d.donor.user.full_name, d.donor.blood_group, d.component, d.units) for d in q)
    elif kind == "donors":
        # No phone/e-mail in exports: contact details stay inside the application.
        q = Donor.query.order_by(Donor.id)
        header = ["ID", "Name", "Blood group", "City", "Age", "Available", "Last donation"]
        rows = ((d.id, d.user.full_name, d.blood_group, d.city, d.age, "yes" if d.available else "no", d.last_donation)
                for d in q)
    else:
        from flask import abort
        abort(404)
    audit("report_exported", "report", kind)
    db.session.commit()
    return csv_response(f"{kind}_{date.today():%Y%m%d}.csv", header, rows)
