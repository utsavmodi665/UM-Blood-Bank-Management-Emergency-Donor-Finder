from app.extensions import db
from app.models.base import BaseModel


class Notification(BaseModel):
    __tablename__ = "notifications"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(150))
    message = db.Column(db.Text)
    is_read = db.Column(db.Boolean, default=False)

    user = db.relationship("User")
