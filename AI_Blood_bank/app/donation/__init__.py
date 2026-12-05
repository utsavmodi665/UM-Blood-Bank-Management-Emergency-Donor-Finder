from flask import Blueprint

donation_bp = Blueprint("donation", __name__, url_prefix="/donations", template_folder="templates")

from app.donation import routes  # noqa: E402,F401
