from app.extensions import db
from app.models.base import BaseModel

STATUS_PENDING = "Pending"
STATUS_WAITING = "Waiting for Donor"
STATUS_ISSUED = "Issued"
STATUS_REJECTED = "Rejected"
STATUS_CANCELLED = "Cancelled"
REQUEST_STATUSES = [STATUS_PENDING, STATUS_WAITING, STATUS_ISSUED, STATUS_REJECTED, STATUS_CANCELLED]
OPEN_STATUSES = (STATUS_PENDING, STATUS_WAITING)


class BloodRequest(BaseModel):
    __tablename__ = "blood_requests"

    hospital_id = db.Column(db.Integer, db.ForeignKey("hospitals.id"), nullable=True, index=True)
    patient_name = db.Column(db.String(120), nullable=False)
    blood_group = db.Column(db.String(5), nullable=False, index=True)
    units = db.Column(db.Integer, nullable=False)
    hospital_name = db.Column(db.String(150), nullable=True)
    doctor_name = db.Column(db.String(120), nullable=True)
    contact_number = db.Column(db.String(20), nullable=True)
    priority = db.Column(db.String(20), default="Normal")
    status = db.Column(db.String(20), default=STATUS_PENDING, index=True)
    required_date = db.Column(db.Date)
    remarks = db.Column(db.Text)
    # Added: who raised the request (used for ownership scoping and notifications)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    # Added: component requested, and the blood bank's decision
    component = db.Column(db.String(30), nullable=False, default="Whole Blood", server_default="Whole Blood")
    decision_note = db.Column(db.String(300))
    decided_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    decided_at = db.Column(db.DateTime)

    hospital = db.relationship("Hospital", backref="requests")
    decided_by = db.relationship("User", foreign_keys=[decided_by_id])

    @property
    def reference(self) -> str:
        return f"REQ-{self.id:06d}"
    created_by = db.relationship("User", foreign_keys=[created_by_id])
