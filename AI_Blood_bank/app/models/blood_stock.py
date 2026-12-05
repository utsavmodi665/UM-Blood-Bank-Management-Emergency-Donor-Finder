from app.extensions import db
from app.models.base import BaseModel

class BloodStock(BaseModel):

    __tablename__ = "blood_stock"

    blood_bank_id = db.Column(
        db.Integer,
        db.ForeignKey("blood_banks.id"),
        nullable=False
    )

    blood_group = db.Column(db.String(5), nullable=False)

    units = db.Column(db.Integer, default=0)

    expiry_date = db.Column(db.Date)

    blood_bank = db.relationship("BloodBank")