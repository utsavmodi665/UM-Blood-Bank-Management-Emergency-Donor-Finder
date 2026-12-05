from datetime import timedelta

from flask import flash, redirect, render_template, url_for

from app.ai import ai_bp
from app.ai.services import AIService
from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.blood_request import BloodRequest
from app.models.donor import Donor
from app.services.email_service import EmailNotConfigured, EmailService
from app.utils.audit import audit
from app.utils.auth import roles_required
from app.utils.timeutil import utcnow

# AI matching exposes donor details, so it is limited to staff who run the blood bank.
STAFF = ("admin", "blood bank")
CONTACT_COOLDOWN_HOURS = 24


@ai_bp.route("/recommend/<int:id>")
@roles_required(*STAFF)
def recommend(id):
    blood_request = BloodRequest.query.get_or_404(id)
    return render_template(
        "ai/recommendations.html",
        request=blood_request,
        recommendations=AIService.get_recommendations(blood_request),
        email_ready=EmailService.is_configured(),
    )


@ai_bp.route("/send-email/<int:donor_id>/<int:request_id>", methods=["POST"])
@roles_required(*STAFF)
def send_email(donor_id, request_id):
    donor = Donor.query.get_or_404(donor_id)
    blood_request = BloodRequest.query.get_or_404(request_id)
    entity_id = f"{donor.id}:{blood_request.id}"

    recent = AuditLog.query.filter(
        AuditLog.action == "donor_contacted", AuditLog.entity_id == entity_id,
        AuditLog.created_at >= utcnow() - timedelta(hours=CONTACT_COOLDOWN_HOURS)).first()
    if recent:
        flash("This donor was already contacted about this request in the last 24 hours.", "warning")
        return redirect(url_for("ai.recommend", id=request_id))

    try:
        EmailService.send_donor_email(donor, blood_request)
    except EmailNotConfigured as exc:
        flash(f"Email NOT sent: {exc}", "warning")
    except Exception:
        db.session.rollback()
        from flask import current_app
        current_app.logger.exception("Failed to send donor e-mail (donor=%s request=%s)", donor.id, blood_request.id)
        flash("Email could not be sent. Check the mail settings and server log.", "danger")
    else:
        audit("donor_contacted", "donor_request", entity_id, f"emailed donor {donor.id}")
        db.session.commit()
        flash("Email sent to the donor.", "success")
    return redirect(url_for("ai.recommend", id=request_id))
