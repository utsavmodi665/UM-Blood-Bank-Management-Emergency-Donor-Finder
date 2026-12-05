from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.base import BaseModel
from app.utils.timeutil import utcnow


class User(UserMixin, BaseModel):
    __tablename__ = "users"

    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(15), unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False, index=True)

    # Added for login throttling / account review
    failed_login_count = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    locked_until = db.Column(db.DateTime)
    last_login_at = db.Column(db.DateTime)

    # Hospital staff accounts belong to exactly one hospital (None for every other role)
    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id", ondelete="SET NULL"), index=True)

    role = db.relationship("Role", back_populates="users")
    hospital = db.relationship("Hospital", back_populates="users", foreign_keys=[hospital_id])

    def __repr__(self):
        return f"<User {self.email}>"

    def get_id(self):
        return str(self.id)

    # --- passwords -------------------------------------------------------
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    # --- throttling ------------------------------------------------------
    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > utcnow())

    @property
    def role_name(self) -> str:
        return (self.role.name if self.role else "").lower()
