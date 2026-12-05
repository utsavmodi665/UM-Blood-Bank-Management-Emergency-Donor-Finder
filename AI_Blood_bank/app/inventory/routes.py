from datetime import date, timedelta

from flask import flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.inventory import inventory_bp
from app.inventory.forms import InventoryEditForm, InventoryForm
from app.models.blood_bank import BloodBank
from app.models.inventory import Inventory
from app.services.inventory_service import BLOOD_GROUPS, COMPONENTS, InventoryService
from app.utils.audit import audit
from app.utils.auth import roles_required
from app.utils.forms import flash_form_errors
from app.utils.pagination import paginate


@inventory_bp.route("/")
@roles_required("admin", "blood bank")
def index():
    from flask import current_app
    threshold = current_app.config["LOW_STOCK_THRESHOLD"]
    warn_days = current_app.config["EXPIRY_WARNING_DAYS"]
    group = request.args.get("blood_group", "")
    component = request.args.get("component", "")
    state = request.args.get("state", "")
    today = date.today()

    query = Inventory.query
    if group in BLOOD_GROUPS:
        query = query.filter(Inventory.blood_group == group)
    if component in COMPONENTS:
        query = query.filter(Inventory.component == component)
    if state == "expired":
        query = query.filter(Inventory.expiry_date < today, Inventory.units > 0)
    elif state == "expiring":
        query = query.filter(Inventory.expiry_date >= today, Inventory.expiry_date <= today + timedelta(days=warn_days), Inventory.units > 0)
    elif state == "low":
        query = query.filter(Inventory.units < threshold)
    elif state == "ok":
        query = query.filter(Inventory.units >= threshold, db.or_(Inventory.expiry_date.is_(None), Inventory.expiry_date >= today))

    pagination = paginate(query.order_by(Inventory.expiry_date.is_(None), Inventory.expiry_date, Inventory.blood_group))
    stats = {
        "records": Inventory.query.count(),
        "units": sum(InventoryService.totals_by_group().values()),
        "low_groups": len(InventoryService.low_stock_groups()),
        "expired_units": InventoryService.expired_units(),
    }
    return render_template("inventory/list.html", inventories=pagination.items, pagination=pagination, stats=stats,
                           totals=InventoryService.totals_by_group("Whole Blood"), threshold=threshold, today=today,
                           warn_until=today + timedelta(days=warn_days),
                           filters={"blood_group": group, "component": component, "state": state},
                           blood_groups=BLOOD_GROUPS, components=COMPONENTS)


@inventory_bp.route("/add", methods=["GET", "POST"])
@roles_required("admin", "blood bank")
def add():
    form = InventoryForm()
    if form.validate_on_submit():
        bank = BloodBank.query.filter_by(is_active=True).order_by(BloodBank.id).first()
        if not bank:
            flash("No active blood bank is configured. Create one first.", "danger")
            return render_template("inventory/add.html", form=form)
        item = InventoryService.add_stock(bank.id, form.blood_group.data, form.units.data, form.component.data,
                                          form.expiry_date.data, commit=False)
        db.session.flush()
        audit("stock_added", "inventory", item.id, f"+{form.units.data}u {form.blood_group.data} {form.component.data}")
        db.session.commit()
        flash("Blood stock added successfully.", "success")
        return redirect(url_for("inventory.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("inventory/add.html", form=form)


@inventory_bp.route("/edit/<int:id>", methods=["GET", "POST"])
@roles_required("admin", "blood bank")
def edit(id):
    item = Inventory.query.get_or_404(id)
    form = InventoryEditForm(obj=item)
    if form.validate_on_submit():
        before = f"{item.units}u exp={item.expiry_date}"
        item.units = form.units.data
        item.expiry_date = form.expiry_date.data
        audit("stock_corrected", "inventory", item.id, f"{before} -> {item.units}u exp={item.expiry_date}")
        db.session.commit()
        flash("Stock record updated.", "success")
        return redirect(url_for("inventory.index"))
    if request.method == "POST":
        flash_form_errors(form)
    return render_template("inventory/edit.html", form=form, inventory=item)


@inventory_bp.route("/delete/<int:id>", methods=["POST"])
@roles_required("admin", "blood bank")
def delete(id):
    item = Inventory.query.get_or_404(id)
    try:
        audit("stock_deleted", "inventory", item.id, f"{item.units}u {item.blood_group} {item.component}")
        db.session.delete(item)
        db.session.commit()
        flash("Inventory record deleted.", "success")
    except IntegrityError:
        db.session.rollback()
        flash("Inventory record could not be deleted.", "danger")
    return redirect(url_for("inventory.index"))


@inventory_bp.route("/view/<int:id>")
@roles_required("admin", "blood bank")
def view(id):
    return render_template("inventory/view.html", inventory=Inventory.query.get_or_404(id))
