from app.extensions import db
from app.models.base import BaseModel


class BloodBank(BaseModel):

    __tablename__ = "blood_banks"

    name = db.Column(
        db.String(150),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True
    )

    phone = db.Column(
        db.String(15)
    )

    city = db.Column(
        db.String(100)
    )

    address = db.Column(
        db.Text
    )

    license_number = db.Column(
        db.String(100),
        unique=True
    )

    is_active = db.Column(
        db.Boolean,
        default=True
    )