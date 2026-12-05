import re

from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, ValidationError

PHONE_RE = re.compile(r"^\+?[0-9]{7,14}$")


def normalize_phone(raw: str) -> str:
    return re.sub(r"[\s\-().]", "", (raw or "").strip())


def password_problem(password: str):
    """Return a human-readable problem with the password, or None if acceptable."""
    if not password or len(password) < 8:
        return "Password must be at least 8 characters."
    if len(password) > 128:
        return "Password must be at most 128 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one number."
    return None


def validate_password_strength(_form, field):
    problem = password_problem(field.data)
    if problem:
        raise ValidationError(problem)


def validate_phone(_form, field):
    if not PHONE_RE.match(normalize_phone(field.data)):
        raise ValidationError("Enter a valid phone number (7-14 digits, optional leading +).")


class RegisterForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(min=2, max=100)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField("Phone Number", validators=[DataRequired(), validate_phone])
    password = PasswordField("Password", validators=[DataRequired(), validate_password_strength])
    confirm_password = PasswordField(
        "Confirm Password", validators=[DataRequired(), EqualTo("password", message="Passwords must match.")]
    )
    role = SelectField(
        "Register As",
        choices=[("donor", "Donor"), ("patient", "Patient"), ("hospital", "Hospital"), ("blood_bank", "Blood Bank")],
    )
    # Hospital sign-up details (required only when role == hospital; enforced in the route)
    hospital_name = StringField("Hospital Name", validators=[Optional(), Length(max=150)])
    registration_no = StringField("Hospital Registration Number", validators=[Optional(), Length(max=100)])
    hospital_city = StringField("City", validators=[Optional(), Length(max=100)])
    hospital_address = StringField("Hospital Address", validators=[Optional(), Length(max=300)])
    submit = SubmitField("Create Account")

    def validate(self, extra_validators=None):
        ok = super().validate(extra_validators=extra_validators)
        if self.role.data == "hospital":
            for field, label in ((self.hospital_name, "Hospital name"), (self.registration_no, "Registration number"),
                                 (self.hospital_city, "City")):
                if not (field.data or "").strip():
                    field.errors = list(field.errors) + [f"{label} is required for hospital accounts."]
                    ok = False
        return ok


class LoginForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Login")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current Password", validators=[DataRequired()])
    new_password = PasswordField("New Password", validators=[DataRequired(), validate_password_strength])
    confirm_password = PasswordField(
        "Confirm New Password", validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")]
    )
    submit = SubmitField("Change Password")
