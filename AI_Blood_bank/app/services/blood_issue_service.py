from app.extensions import db
from app.models.blood_issue import BloodIssue


class BloodIssueService:
    @staticmethod
    def create_issue(blood_request, issued_by="Admin"):
        issue = BloodIssue(
            request_id=blood_request.id,
            patient_name=blood_request.patient_name,
            hospital_name=blood_request.hospital_name,
            blood_group=blood_request.blood_group,
            component=blood_request.component or "Whole Blood",
            units=blood_request.units,
            issued_by=issued_by,
            status="Issued",
        )
        db.session.add(issue)
        return issue
