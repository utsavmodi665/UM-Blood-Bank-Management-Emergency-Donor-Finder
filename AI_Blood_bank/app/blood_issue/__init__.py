from flask import Blueprint


blood_issue_bp = Blueprint(
    "blood_issue",
    __name__,
    url_prefix="/blood-issue"
)


from app.blood_issue import routes
