from datetime import timedelta

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.donation import donation_bp
from app.donation.forms import DonationForm
from app.extensions import db
from app.models.blood_bank import BloodBank
from app.models.donation import Donation
from app.models.donor import Donor
from app.models.user import User
from app.services.donor_service import eligibility
from app.services.inventory_service import InventoryService
from app.services.notification_service import notify
from app.utils.audit import audit
from app.utils.auth import roles_required
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate

# Approximate shelf life in days per component (whole blood is configurable).
SHELF_LIFE = {"Plasma": 365, "Platelets": 5, "RBC": 42}


def _expiry_for(component, donated_on, app_config):
    days = app_config["WHOLE_BLOOD_SHELF_LIFE_DAYS"] if component == "Whole Blood" else SHELF_LIFE.get(component, 35)
    return donated_on + timedelta(days=days)


@donation_bp.route("/")
@roles_required("admin", "blood bank")
def index():
    q = request.args.get("q", "").strip()
    query = Donation.query.join(Donor).join(User, Donor.user_id == User.id)
    if q:
        query = query.filter(User.full_name.ilike(f"%{q}%"))
    pagination = paginate(query.order_by(Donation.donation_date.desc(), Donation.id.desc()))
    return render_template("donation/list.html", donations=pagination.items, pagination=pagination, q=q)


@donation_bp.route("/add", methods=["GET", "POST"])
@roles_required("admin", "blood bank")
def add():
    form = DonationForm()
    donors = Donor.query.join(User, Donor.user_id == User.id).filter(User.is_active.is_(True)).order_by(User.full_name).all()
    form.donor_id.choices = [(d.id, f"{d.user.full_name} ({d.blood_group})") for d in donors]
    preselect = request.args.get("donor_id", type=int)
    if request.method == "GET" and preselect:
        form.donor_id.data = preselect

    if form.validate_on_submit():
        donor = db.session.get(Donor, form.donor_id.data)
        bank = BloodBank.query.filter_by(is_active=True).order_by(BloodBank.id).first()
        if donor is None:
            flash("Selected donor does not exist.", "danger")
        elif bank is None:
            flash("No active blood bank is configured.", "danger")
        else:
            ok, reason, _ = eligibility(donor, form.donation_date.data)
            if not ok:
                flash(f"Donor is not eligible: {reason}", "danger")
            else:
                from flask import current_app
                donation = Donation(donor_id=donor.id, blood_bank_id=bank.id, donation_date=form.donation_date.data,
                                    units=form.units.data, component=form.component.data,
                                    notes=(form.notes.data or "").strip() or None, recorded_by_id=current_user.id)
                db.session.add(donation)
                InventoryService.add_stock(
                    bank.id, donor.blood_group, form.units.data, form.component.data,
                    _expiry_for(form.component.data, form.donation_date.data, current_app.config), commit=False)
                if not donor.last_donation or form.donation_date.data > donor.last_donation:
                    donor.last_donation = form.donation_date.data
                db.session.flush()
                audit("donation_recorded", "donation", donation.id,
                      f"donor={donor.id} {form.units.data}u {donor.blood_group} {form.component.data}")
                notify(donor.user_id, "Thank you for donating",
                       f"Your donation on {form.donation_date.data:%d %b %Y} was recorded. Thank you!")
                db.session.commit()
                flash("Donation recorded and stock updated.", "success")
                return redirect(url_for("donation.index"))
    elif request.method == "POST":
        flash_form_errors(form)
    return render_template("donation/add.html", form=form)
