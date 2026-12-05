from flask import Blueprint

donor_bp = Blueprint(
    "donor",
    __name__,
    url_prefix="/donors",
    template_folder="templates"
)

from app.donor import routes