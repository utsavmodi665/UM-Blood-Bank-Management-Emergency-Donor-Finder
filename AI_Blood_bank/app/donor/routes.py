from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import IntegrityError

from app.donor import donor_bp
from app.donor.forms import DonorForm
from app.extensions import db
from app.models.donor import Donor
from app.models.role import Role
from app.models.user import User
from app.services.donor_service import eligibility
from app.services.inventory_service import BLOOD_GROUPS
from app.utils.audit import audit
from app.utils.auth import role_name, roles_required
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate


def _clean(value):
    value = (value or "").strip()
    return value or None


@donor_bp.route("/")
@roles_required("admin", "blood bank", "donor")
def index():
    q = request.args.get("q", "").strip()
    group = request.args.get("blood_group", "")
    avail = request.args.get("available", "")

    query = Donor.query.join(User, Donor.user_id == User.id)
    if role_name() == "donor":
        query = query.filter(Donor.user_id == current_user.id)
    base = query
    if q:
        like = f"%{q}%"
        query = query.filter(db.or_(User.full_name.ilike(like), Donor.city.ilike(like)))
    if group in BLOOD_GROUPS:
        query = query.filter(Donor.blood_group == group)
    if avail in ("yes", "no"):
        query = query.filter(Donor.available.is_(avail == "yes"))

    pagination = paginate(query.order_by(Donor.created_at.desc()))
    stats = {
        "total": base.count(),
        "available": base.filter(Donor.available.is_(True)).count(),
        "unavailable": base.filter(Donor.available.isnot(True)).count(),
        "groups": base.with_entities(db.func.count(db.func.distinct(Donor.blood_group))).scalar() or 0,
    }
    return render_template("donor/list.html", donors=pagination.items, pagination=pagination, stats=stats,
                           filters={"q": q, "blood_group": group, "available": avail}, blood_groups=BLOOD_GROUPS)


@donor_bp.route("/add", methods=["GET", "POST"])
@roles_required("admin", "donor")
def add():
    is_admin = role_name() == "admin"
    if not is_admin and Donor.query.filter_by(user_id=current_user.id).first():
        flash("Your donor profile already exists.", "warning")
        return redirect(url_for("donor.index"))

    form = DonorForm()
    if is_admin:
        donor_role = Role.query.filter_by(name="Donor").first()
        taken = db.session.query(Donor.user_id)
        candidates = (User.query.filter(User.role_id == donor_role.id, User.is_active.is_(True), ~User.id.in_(taken))
                      .order_by(User.full_name).all()) if donor_role else []
        form.user_id.choices = [(u.id, f"{u.full_name} — {u.email}") for u in candidates]
    else:
        form.user_id.choices = [(current_user.id, current_user.full_name)]
        if request.method == "GET":
            form.user_id.data = current_user.id

    if form.validate_on_submit():
        user_id = form.user_id.data if is_admin else current_user.id
        if Donor.query.filter_by(user_id=user_id).first():
            flash("A donor profile already exists for this account.", "warning")
            return redirect(url_for("donor.index"))
        donor = Donor(user_id=user_id, blood_group=form.blood_group.data, gender=form.gender.data, age=form.age.data,
                      weight=form.weight.data, city=form.city.data.strip(), address=_clean(form.address.data),
                      available=form.available.data, last_donation=form.last_donation.data)
        db.session.add(donor)
        db.session.flush()
        audit("donor_created", "donor", donor.id)
        db.session.commit()
        flash("Donor profile saved successfully.", "success")
        return redirect(url_for("donor.index"))

    if request.method == "POST":
        flash_form_errors(form)
    return render_template("donor/add.html", form=form)


@donor_bp.route("/edit/<int:id>", methods=["GET", "POST"])
@roles_required("admin", "donor")
def edit(id):
    donor = Donor.query.get_or_404(id)
    if role_name() == "donor" and donor.user_id != current_user.id:
        abort(403)

    form = DonorForm(obj=donor)
    form.user_id.choices = [(donor.user_id, donor.user.full_name)]
    if form.validate_on_submit():
        donor.blood_group = form.blood_group.data
        donor.gender = form.gender.data
        donor.age = form.age.data
        donor.weight = form.weight.data
        donor.city = form.city.data.strip()
        donor.address = _clean(form.address.data)
        donor.available = form.available.data
        donor.last_donation = form.last_donation.data
        audit("donor_updated", "donor", donor.id)
        db.session.commit()
        flash("Donor updated successfully.", "success")
        return redirect(url_for("donor.index"))

    if request.method == "POST":
        flash_form_errors(form)
    return render_template("donor/edit.html", form=form, donor=donor)


@donor_bp.route("/delete/<int:id>", methods=["POST"])
@roles_required("admin")
def delete(id):
    donor = Donor.query.get_or_404(id)
    if donor.donations:
        flash("This donor has recorded donations. Mark them as unavailable instead of deleting.", "warning")
        return redirect(url_for("donor.index"))
    try:
        audit("donor_deleted", "donor", donor.id)
        db.session.delete(donor)
        db.session.commit()
        flash("Donor deleted successfully.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Donor could not be deleted because other records depend on it.", "danger")
    return redirect(url_for("donor.index"))
