from flask import Blueprint

blood_request_bp = Blueprint(
    "blood_request",
    __name__,
    url_prefix="/blood-requests"
)

from app.blood_request import routes
