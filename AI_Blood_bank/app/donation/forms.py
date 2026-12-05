from datetime import date

from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, ValidationError

COMPONENTS = ["Whole Blood", "Plasma", "Platelets", "RBC"]


class DonationForm(FlaskForm):
    donor_id = SelectField("Donor", coerce=int, validators=[DataRequired()])
    donation_date = DateField("Donation Date", format="%Y-%m-%d", validators=[DataRequired()], default=date.today)
    units = IntegerField("Units collected", validators=[DataRequired(), NumberRange(min=1, max=2)], default=1)
    component = SelectField("Component", choices=[(c, c) for c in COMPONENTS], default="Whole Blood")
    notes = StringField("Notes", validators=[Optional(), Length(max=300)])
    submit = SubmitField("Record Donation")

    def validate_donation_date(self, field):
        if field.data and field.data > date.today():
            raise ValidationError("Donation date cannot be in the future.")
