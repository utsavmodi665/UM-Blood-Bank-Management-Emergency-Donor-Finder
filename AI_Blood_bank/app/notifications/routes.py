from flask import flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.notification import Notification
from app.notifications import notifications_bp
from app.utils.pagination import paginate


@notifications_bp.route("/")
@login_required
def index():
    query = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc())
    pagination = paginate(query, per_page=20)
    return render_template("notifications/list.html", notifications=pagination.items, pagination=pagination)


@notifications_bp.route("/read/<int:id>", methods=["POST"])
@login_required
def mark_read(id):
    note = Notification.query.filter_by(id=id, user_id=current_user.id).first_or_404()
    note.is_read = True
    db.session.commit()
    return redirect(url_for("notifications.index"))


@notifications_bp.route("/read-all", methods=["POST"])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("notifications.index"))
