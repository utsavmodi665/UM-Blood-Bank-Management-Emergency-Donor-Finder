from app.extensions import db
from app.models.base import BaseModel


class Donation(BaseModel):
    __tablename__ = "donations"

    donor_id = db.Column(db.Integer, db.ForeignKey("donors.id"), nullable=False, index=True)
    blood_bank_id = db.Column(db.Integer, db.ForeignKey("blood_banks.id"), nullable=False)
    donation_date = db.Column(db.Date, index=True)
    units = db.Column(db.Integer)
    # Added
    component = db.Column(db.String(30), default="Whole Blood", server_default="Whole Blood")
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    notes = db.Column(db.String(300))

    donor = db.relationship("Donor", backref="donations")
    blood_bank = db.relationship("BloodBank")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])
