from app.extensions import db
from app.models.base import BaseModel


class Inventory(BaseModel):
    __tablename__ = "inventory"
    __table_args__ = (
        db.CheckConstraint("units >= 0", name="ck_inventory_units_nonnegative"),
        db.Index("ix_inventory_group_component_expiry", "blood_group", "component", "expiry_date"),
    )

    blood_bank_id = db.Column(db.Integer, db.ForeignKey("blood_banks.id"), nullable=False)
    blood_group = db.Column(db.String(5), nullable=False)
    component = db.Column(db.String(30), default="Whole Blood")
    units = db.Column(db.Integer, default=0)
    expiry_date = db.Column(db.Date)

    blood_bank = db.relationship("BloodBank", backref="inventory")
