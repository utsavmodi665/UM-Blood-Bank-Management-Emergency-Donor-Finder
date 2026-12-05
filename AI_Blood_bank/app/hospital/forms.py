from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, Optional, ValidationError

from app.auth.forms import PHONE_RE, normalize_phone


def optional_phone(_form, field):
    if (field.data or "").strip() and not PHONE_RE.match(normalize_phone(field.data)):
        raise ValidationError("Enter a valid phone number (7-14 digits, optional leading +).")


class HospitalForm(FlaskForm):
    """Staff-side form (admin / blood bank) for maintaining the hospital registry."""

    name = StringField("Hospital Name", validators=[DataRequired(), Length(max=150)])
    registration_no = StringField("Registration Number", validators=[Optional(), Length(max=100)])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    city = StringField("City", validators=[Optional(), Length(max=100)])
    contact_person = StringField("Contact Person", validators=[Optional(), Length(max=100)])
    contact_number = StringField("Contact Number", validators=[Optional(), optional_phone])
    emergency_contact = StringField("24x7 Emergency Contact", validators=[Optional(), optional_phone])
    email = StringField("Email", validators=[Optional(), Email(), Length(max=120)])
    submit = SubmitField("Save Hospital")


class HospitalProfileForm(FlaskForm):
    """Portal form: a hospital may update its contact details but not its name or registration number."""

    contact_person = StringField("Contact Person", validators=[DataRequired(), Length(max=100)])
    contact_number = StringField("Contact Number", validators=[DataRequired(), optional_phone])
    emergency_contact = StringField("24x7 Emergency Contact", validators=[Optional(), optional_phone])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    city = StringField("City", validators=[DataRequired(), Length(max=100)])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save Profile")


class HospitalSetupForm(FlaskForm):
    """First-time onboarding for a hospital login that is not yet linked to a hospital record."""

    name = StringField("Hospital Name", validators=[DataRequired(), Length(max=150)])
    registration_no = StringField("Registration Number", validators=[DataRequired(), Length(max=100)])
    city = StringField("City", validators=[DataRequired(), Length(max=100)])
    address = TextAreaField("Address", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Submit for verification")
