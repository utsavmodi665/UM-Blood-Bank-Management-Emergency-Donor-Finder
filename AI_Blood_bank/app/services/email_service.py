from flask import current_app
from flask_mail import Message

from app.extensions import mail
from app.models.blood_bank import BloodBank


class EmailNotConfigured(Exception):
    """Raised when no usable mail configuration exists - nothing was sent."""


class EmailService:
    @staticmethod
    def is_configured() -> bool:
        cfg = current_app.config
        if cfg.get("MAIL_SUPPRESS_SEND"):
            return False
        return bool(cfg.get("MAIL_USERNAME") and cfg.get("MAIL_PASSWORD"))

    @staticmethod
    def send_donor_email(donor, blood_request):
        """Send an urgent-donation e-mail. Raises EmailNotConfigured rather than faking success.

        The patient's name is intentionally not included (donors do not need it).
        """
        if not EmailService.is_configured():
            raise EmailNotConfigured("Email is not configured (set MAIL_USERNAME/MAIL_PASSWORD, MAIL_SUPPRESS_SEND=false).")

        bank = BloodBank.query.filter_by(is_active=True).order_by(BloodBank.id).first()
        contact = bank.name if bank else "the nearest blood bank"
        if bank and bank.phone:
            contact += f" ({bank.phone})"
        hospital = blood_request.hospital_name or "a nearby hospital"

        msg = Message(subject="Urgent blood donation request", recipients=[donor.user.email])
        msg.body = (
            f"Dear {donor.user.full_name},\n\n"
            "A patient urgently needs blood that you may be able to donate.\n\n"
            f"  Blood group needed : {blood_request.blood_group}\n"
            f"  Units required     : {blood_request.units}\n"
            f"  Priority           : {blood_request.priority}\n"
            f"  Hospital           : {hospital}\n\n"
            f"If you are healthy and available, please contact {contact}.\n"
            "If you cannot donate right now, you can ignore this message.\n\n"
            "Thank you,\nUM Blood Bank\n"
        )
        mail.send(msg)
