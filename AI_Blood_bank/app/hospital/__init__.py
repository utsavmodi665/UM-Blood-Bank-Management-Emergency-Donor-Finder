from flask import Blueprint


hospital_bp = Blueprint(
    "hospital",
    __name__,
    url_prefix="/hospital",
    template_folder="templates"
)

from . import routes
