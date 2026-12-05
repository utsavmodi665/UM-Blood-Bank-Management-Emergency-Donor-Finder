from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    IntegerField,
    SelectField,
    DateField,
    TextAreaField,
    SubmitField
)

from wtforms.validators import (
    DataRequired,
    NumberRange,
    Length,
    Optional,
    ValidationError
)


class BloodRequestForm(FlaskForm):

    patient_name = StringField(
        "Patient Name",
        validators=[
            DataRequired(),
            Length(min=3, max=120)
        ]
    )

    blood_group = SelectField(
        "Blood Group",
        validators=[DataRequired()],
        choices=[
            ("A+", "A+"),
            ("A-", "A-"),
            ("B+", "B+"),
            ("B-", "B-"),
            ("AB+", "AB+"),
            ("AB-", "AB-"),
            ("O+", "O+"),
            ("O-", "O-")
        ]
    )

    component = SelectField(
        "Blood Component",
        choices=[("Whole Blood", "Whole Blood"), ("RBC", "Red Blood Cells (RBC)"),
                 ("Platelets", "Platelets"), ("Plasma", "Plasma")],
        default="Whole Blood"
    )

    units = IntegerField(
        "Required Units",
        validators=[
            DataRequired(),
            NumberRange(min=1, max=20)
        ]
    )

    hospital_name = StringField(
        "Hospital Name",
        validators=[
            DataRequired(),
            Length(max=150)
        ]
    )

    doctor_name = StringField(
        "Doctor Name",
        validators=[
            Optional(),
            Length(max=120)
        ]
    )

    contact_number = StringField(
        "Contact Number",
        validators=[
            Optional(),
            Length(max=20)
        ]
    )

    priority = SelectField(
        "Priority",
        validators=[DataRequired()],
        choices=[
            ("Low", "Low"),
            ("Normal", "Normal"),
            ("High", "High"),
            ("Emergency", "Emergency")
        ],
        default="Normal"
    )

    required_date = DateField(
        "Required Date",
        format="%Y-%m-%d",
        validators=[Optional()]
    )

    remarks = TextAreaField(
        "Remarks",
        validators=[
            Optional(),
            Length(max=500)
        ]
    )

    submit = SubmitField("Save Blood Request")

    def validate_required_date(self, field):
        if field.data and field.data < date.today():
            raise ValidationError("Required date cannot be in the past.")


class HospitalRequestForm(BloodRequestForm):
    """Hospital portal form: the hospital name comes from the signed-in hospital, not the form."""

    hospital_name = None
