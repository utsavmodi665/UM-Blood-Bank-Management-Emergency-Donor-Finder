from app.extensions import db
from app.models.base import BaseModel

class Feedback(BaseModel):

    __tablename__ = "feedback"

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    rating = db.Column(db.Integer)

    comments = db.Column(db.Text)

    user = db.relationship("User")