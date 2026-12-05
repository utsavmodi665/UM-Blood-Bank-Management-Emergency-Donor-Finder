from app.extensions import db
from app.models.base import BaseModel

class Patient(BaseModel):
    __tablename__ = "patients"

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        unique=True
    )

    blood_group = db.Column(db.String(5), nullable=False)

    age = db.Column(db.Integer)

    gender = db.Column(db.String(10))

    address = db.Column(db.Text)

    city = db.Column(db.String(100))

    user = db.relationship("User")