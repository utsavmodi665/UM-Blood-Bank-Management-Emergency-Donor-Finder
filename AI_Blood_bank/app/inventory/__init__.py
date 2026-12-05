from flask import Blueprint


inventory_bp = Blueprint(
    "inventory",
    __name__,
    url_prefix="/inventory",
    template_folder="templates"
)


from app.inventory import routes