from app.extensions import db
from app.models.base import BaseModel


class Donor(BaseModel):

    __tablename__ = "donors"

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    blood_group = db.Column(db.String(5), nullable=False)

    gender = db.Column(db.String(10))

    age = db.Column(db.Integer)

    weight = db.Column(db.Float)

    city = db.Column(db.String(100))

    address = db.Column(db.Text)

    available = db.Column(db.Boolean, default=True)

    last_donation = db.Column(db.Date)

    user = db.relationship("User")