from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.blood_issue import blood_issue_bp
from app.extensions import db
from app.models.blood_issue import BloodIssue
from app.models.blood_request import BloodRequest
from app.services.inventory_service import BLOOD_GROUPS, COMPONENTS, InventoryService
from app.utils.audit import audit
from app.utils.auth import STAFF_ROLES, role_name, roles_required
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate

from .forms import BloodIssueForm


def visible_issues():
    """Only blood-bank staff/admin use this module; hospitals get their own scoped views in the portal."""
    return BloodIssue.query


@blood_issue_bp.route("/")
@roles_required("admin", "blood bank")
def index():
    base = visible_issues()
    q = request.args.get("q", "").strip()
    group = request.args.get("blood_group", "")
    component = request.args.get("component", "")
    query = base
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(BloodIssue.patient_name.ilike(like), BloodIssue.hospital_name.ilike(like),
                                    BloodIssue.issued_by.ilike(like)))
    if group in BLOOD_GROUPS:
        query = query.filter(BloodIssue.blood_group == group)
    if component in COMPONENTS:
        query = query.filter(BloodIssue.component == component)
    pagination = paginate(query.order_by(BloodIssue.issue_date.desc(), BloodIssue.id.desc()))
    stats = {
        "total": base.count(),
        "units": base.with_entities(db.func.coalesce(db.func.sum(BloodIssue.units), 0)).scalar() or 0,
        "patients": base.with_entities(db.func.count(db.func.distinct(BloodIssue.patient_name))).scalar() or 0,
    }
    return render_template("blood_issue/list.html", issues=pagination.items, pagination=pagination, stats=stats,
                           filters={"q": q, "blood_group": group, "component": component},
                           blood_groups=BLOOD_GROUPS, components=COMPONENTS)


@blood_issue_bp.route("/add", methods=["GET", "POST"])
@roles_required("admin", "blood bank")
def add():
    form = BloodIssueForm()
    if form.validate_on_submit():
        group, units, component = form.blood_group.data, form.units.data, form.component.data
        if not InventoryService.check_stock(group, units, component):
            flash("Insufficient (unexpired) inventory for this blood group/component.", "danger")
            return render_template("blood_issue/add.html", form=form)
        try:
            if not InventoryService.deduct_stock(group, units, component, commit=False):
                db.session.rollback()
                flash("Inventory could not be updated. Please try again.", "danger")
                return render_template("blood_issue/add.html", form=form)
            issue = BloodIssue(patient_name=form.patient_name.data.strip(), hospital_name=form.hospital_name.data.strip(),
                               blood_group=group, component=component, units=units,
                               issued_by=current_user.full_name)  # never trust a client-supplied issuer
            db.session.add(issue)
            db.session.flush()
            audit("blood_issued_manual", "blood_issue", issue.id, f"{units}u {group} {component}")
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        flash("Blood issued successfully.", "success")
        return redirect(url_for("blood_issue.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("blood_issue/add.html", form=form)


def _get_visible(id):
    return visible_issues().filter(BloodIssue.id == id).first_or_404()


@blood_issue_bp.route("/view/<int:id>")
@roles_required("admin", "blood bank")
def view(id):
    return render_template("blood_issue/view.html", issue=_get_visible(id))


@blood_issue_bp.route("/print/<int:id>")
@roles_required("admin", "blood bank")
def print_report(id):
    return render_template("blood_issue/print_report.html", issue=_get_visible(id))
