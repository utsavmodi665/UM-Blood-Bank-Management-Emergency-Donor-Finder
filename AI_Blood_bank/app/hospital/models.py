from app.extensions import db
from app.utils.timeutil import utcnow

HOSPITAL_PENDING = "Pending"
HOSPITAL_ACTIVE = "Active"
HOSPITAL_SUSPENDED = "Suspended"
HOSPITAL_STATUSES = [HOSPITAL_PENDING, HOSPITAL_ACTIVE, HOSPITAL_SUSPENDED]


class Hospital(db.Model):
    __tablename__ = "hospitals"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    registration_no = db.Column(db.String(100), unique=True)
    address = db.Column(db.Text)
    city = db.Column(db.String(100))
    contact_number = db.Column(db.String(20))
    email = db.Column(db.String(120))
    status = db.Column(db.String(20), default=HOSPITAL_PENDING)
    created_at = db.Column(db.DateTime, default=utcnow)
    # Added for real-world onboarding
    contact_person = db.Column(db.String(100))
    emergency_contact = db.Column(db.String(20))
    verified_at = db.Column(db.DateTime)

    users = db.relationship("User", back_populates="hospital", foreign_keys="User.hospital_id")

    @property
    def is_active_hospital(self) -> bool:
        return self.status == HOSPITAL_ACTIVE

    def __repr__(self):
        return self.name
