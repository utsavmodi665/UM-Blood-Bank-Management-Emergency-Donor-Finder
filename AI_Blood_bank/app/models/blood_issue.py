from app.extensions import db
from app.utils.timeutil import utcnow


class BloodIssue(db.Model):
    __tablename__ = "blood_issue"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(
        db.Integer, db.ForeignKey("blood_requests.id", ondelete="SET NULL"), nullable=True, index=True
    )
    patient_name = db.Column(db.String(120), nullable=False)
    hospital_name = db.Column(db.String(150))
    blood_group = db.Column(db.String(5), nullable=False)
    component = db.Column(db.String(50), nullable=False, default="Whole Blood")
    units = db.Column(db.Integer, nullable=False)
    issued_by = db.Column(db.String(100))
    issue_date = db.Column(db.DateTime, default=utcnow, index=True)
    status = db.Column(db.String(30), default="Issued")

    def __repr__(self):
        return self.patient_name
