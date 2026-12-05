from datetime import date

from flask_wtf import FlaskForm

from wtforms import (
    SelectField,
    IntegerField,
    FloatField,
    StringField,
    TextAreaField,
    BooleanField,
    DateField,
    SubmitField
)

from wtforms.validators import (
    DataRequired,
    NumberRange,
    Optional,
    Length,
    ValidationError
)


class DonorForm(FlaskForm):

    user_id = SelectField("Donor Account", coerce=int, validators=[DataRequired()])

    blood_group = SelectField(
        "Blood Group",
        choices=[
            ("A+", "A+"),
            ("A-", "A-"),
            ("B+", "B+"),
            ("B-", "B-"),
            ("AB+", "AB+"),
            ("AB-", "AB-"),
            ("O+", "O+"),
            ("O-", "O-")
        ],
        validators=[DataRequired()]
    )

    gender = SelectField(
        "Gender",
        choices=[
            ("Male", "Male"),
            ("Female", "Female"),
            ("Other", "Other")
        ]
    )

    age = IntegerField(
        "Age",
        validators=[
            DataRequired(),
            NumberRange(min=18, max=65)
        ]
    )

    weight = FloatField(
        "Weight (kg)",
        validators=[
            DataRequired(),
            NumberRange(min=45)
        ]
    )

    city = StringField(
        "City",
        validators=[DataRequired(), Length(max=100)]
    )

    address = TextAreaField(
        "Address"
    )

    available = BooleanField(
        "Available for Donation",
        default=True
    )

    last_donation = DateField(
        "Last Donation Date",
        format="%Y-%m-%d",
        validators=[Optional()]
    )

    submit = SubmitField("Save Donor")

    def validate_last_donation(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("Last donation date cannot be in the future.")