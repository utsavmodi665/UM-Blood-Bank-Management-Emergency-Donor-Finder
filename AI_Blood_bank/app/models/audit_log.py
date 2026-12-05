from app.extensions import db
from app.utils.timeutil import utcnow


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    user_email = db.Column(db.String(120))
    action = db.Column(db.String(60), nullable=False, index=True)
    entity = db.Column(db.String(60))
    entity_id = db.Column(db.String(40))
    details = db.Column(db.String(500))
    ip_address = db.Column(db.String(45))

    user = db.relationship("User")
