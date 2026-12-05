"""Business rules shared by the hospital portal, patient requests and staff screens."""
from datetime import timedelta

from flask import current_app

from app.extensions import db
from app.models.blood_request import OPEN_STATUSES, BloodRequest
from app.models.role import Role
from app.models.user import User
from app.services.notification_service import notify
from app.utils.timeutil import utcnow


def apply_form(blood_request, form, hospital=None):
    """Copy validated form data onto a request. A linked hospital always supplies the hospital name."""
    blood_request.patient_name = form.patient_name.data.strip()
    blood_request.blood_group = form.blood_group.data
    blood_request.component = form.component.data
    blood_request.units = form.units.data
    if hospital is not None:
        blood_request.hospital_id = hospital.id
        blood_request.hospital_name = hospital.name
    else:
        blood_request.hospital_name = form.hospital_name.data.strip()
    blood_request.doctor_name = (form.doctor_name.data or "").strip() or None
    blood_request.contact_number = (form.contact_number.data or "").strip() or None
    blood_request.priority = form.priority.data
    blood_request.required_date = form.required_date.data
    blood_request.remarks = (form.remarks.data or "").strip() or None


def find_duplicate(*, patient_name, blood_group, component, hospital_id=None, created_by_id=None, exclude_id=None):
    """An identical request that is still open and was raised in the last 24 h (double-submit protection)."""
    query = BloodRequest.query.filter(
        db.func.lower(BloodRequest.patient_name) == patient_name.strip().lower(),
        BloodRequest.blood_group == blood_group,
        BloodRequest.component == component,
        BloodRequest.status.in_(OPEN_STATUSES),
        BloodRequest.created_at >= utcnow() - timedelta(hours=24),
    )
    query = query.filter(BloodRequest.hospital_id == hospital_id) if hospital_id else \
        query.filter(BloodRequest.created_by_id == created_by_id)
    if exclude_id:
        query = query.filter(BloodRequest.id != exclude_id)
    return query.first()


def open_request_count(hospital_id):
    return BloodRequest.query.filter(BloodRequest.hospital_id == hospital_id,
                                     BloodRequest.status.in_(OPEN_STATUSES)).count()


def over_open_limit(hospital_id) -> bool:
    return open_request_count(hospital_id) >= current_app.config.get("MAX_OPEN_REQUESTS_PER_HOSPITAL", 50)


def blood_bank_staff_ids():
    roles = Role.query.filter(Role.name.in_(["Admin", "Blood Bank"])).all()
    if not roles:
        return []
    return [u.id for u in User.query.filter(User.role_id.in_([r.id for r in roles]), User.is_active.is_(True)).all()]


def notify_staff_new_request(blood_request):
    emergency = blood_request.priority == "Emergency"
    title = ("EMERGENCY blood request" if emergency else "New blood request")
    message = (f"{blood_request.reference}: {blood_request.units} unit(s) of {blood_request.blood_group} "
               f"{blood_request.component} for {blood_request.hospital_name or 'a patient'} "
               f"(priority {blood_request.priority}).")
    for user_id in blood_bank_staff_ids():
        notify(user_id, title, message)


def requester_user_ids(blood_request):
    """Everyone who should hear about a decision: all staff of the hospital, or the individual requester."""
    ids = set()
    if blood_request.hospital_id:
        ids.update(u.id for u in User.query.filter_by(hospital_id=blood_request.hospital_id, is_active=True).all())
    if blood_request.created_by_id:
        ids.add(blood_request.created_by_id)
    return ids


def notify_requesters(blood_request, title, message, skip_user_id=None):
    for user_id in requester_user_ids(blood_request):
        if user_id != skip_user_id:
            notify(user_id, title, message)


def record_decision(blood_request, user, note=None):
    blood_request.decided_by_id = user.id
    blood_request.decided_at = utcnow()
    blood_request.decision_note = (note or "").strip()[:300] or None
