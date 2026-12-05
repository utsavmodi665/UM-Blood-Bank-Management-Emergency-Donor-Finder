from datetime import date, timedelta

from flask import current_app
from sqlalchemy import func

from app.extensions import db
from app.models.inventory import Inventory

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
COMPONENTS = ["Whole Blood", "Plasma", "Platelets", "RBC"]


def _usable(query_cols_filter=None):
    """Filter for stock that has units and has not expired."""
    return (Inventory.units > 0) & ((Inventory.expiry_date.is_(None)) | (Inventory.expiry_date >= date.today()))


class InventoryService:
    @staticmethod
    def get_available_units(blood_group, component="Whole Blood"):
        value = db.session.query(func.coalesce(func.sum(Inventory.units), 0)).filter(
            Inventory.blood_group == blood_group,
            Inventory.component == component,
            _usable(),
        ).scalar()
        return int(value or 0)

    @staticmethod
    def check_stock(blood_group, units, component="Whole Blood"):
        return InventoryService.get_available_units(blood_group, component) >= units

    @staticmethod
    def deduct_stock(blood_group, units, component="Whole Blood", commit=True):
        """FIFO (earliest expiry first) deduction. All-or-nothing; never drives a row negative."""
        if units is None or units < 1:
            return False
        rows = (
            Inventory.query.filter(Inventory.blood_group == blood_group, Inventory.component == component, _usable())
            .order_by(Inventory.expiry_date.is_(None), Inventory.expiry_date, Inventory.id)
            .with_for_update()  # no-op on SQLite, row locks on PostgreSQL/MySQL
            .all()
        )
        if sum(row.units for row in rows) < units:
            return False
        remaining = units
        for row in rows:
            take = min(row.units, remaining)
            row.units -= take
            remaining -= take
            if remaining == 0:
                break
        if commit:
            db.session.commit()
        return True

    @staticmethod
    def add_stock(blood_bank_id, blood_group, units, component="Whole Blood", expiry_date=None, commit=True):
        inventory = Inventory.query.filter_by(
            blood_bank_id=blood_bank_id, blood_group=blood_group, component=component, expiry_date=expiry_date
        ).first()
        if inventory:
            inventory.units = (inventory.units or 0) + units
        else:
            inventory = Inventory(blood_bank_id=blood_bank_id, blood_group=blood_group, units=units,
                                  component=component, expiry_date=expiry_date)
            db.session.add(inventory)
        if commit:
            db.session.commit()
        return inventory

    # ----- reporting helpers ---------------------------------------------
    @staticmethod
    def totals_by_group(component=None):
        """Usable (non-expired) units per blood group -> {group: units} (all 8 groups present)."""
        q = db.session.query(Inventory.blood_group, func.coalesce(func.sum(Inventory.units), 0)).filter(_usable())
        if component:
            q = q.filter(Inventory.component == component)
        data = {g: 0 for g in BLOOD_GROUPS}
        for group, total in q.group_by(Inventory.blood_group).all():
            data[group] = int(total or 0)
        return data

    @staticmethod
    def low_stock_groups(component="Whole Blood"):
        threshold = current_app.config.get("LOW_STOCK_THRESHOLD", 5)
        totals = InventoryService.totals_by_group(component)
        return [(g, n) for g, n in totals.items() if n <= threshold]

    @staticmethod
    def expiring_soon(days=None):
        days = days if days is not None else current_app.config.get("EXPIRY_WARNING_DAYS", 7)
        today = date.today()
        return (
            Inventory.query.filter(Inventory.units > 0, Inventory.expiry_date.isnot(None),
                                   Inventory.expiry_date >= today, Inventory.expiry_date <= today + timedelta(days=days))
            .order_by(Inventory.expiry_date).all()
        )

    @staticmethod
    def expired_units():
        return int(db.session.query(func.coalesce(func.sum(Inventory.units), 0)).filter(
            Inventory.units > 0, Inventory.expiry_date.isnot(None), Inventory.expiry_date < date.today()).scalar() or 0)


    @staticmethod
    def availability_matrix():
        """Hospital-facing view: {component: {group: 'Available'|'Limited'|'Out of stock'}} (no exact counts)."""
        threshold = current_app.config.get("LOW_STOCK_THRESHOLD", 5)
        matrix = {}
        for component in COMPONENTS:
            totals = InventoryService.totals_by_group(component)
            matrix[component] = {
                g: ("Out of stock" if n <= 0 else "Limited" if n <= threshold else "Available")
                for g, n in totals.items()
            }
        return matrix
