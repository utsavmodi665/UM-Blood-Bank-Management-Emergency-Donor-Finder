from datetime import date

from flask_wtf import FlaskForm

from wtforms import (
    SelectField,
    IntegerField,
    DateField,
    SubmitField
)

from wtforms.validators import (
    DataRequired,
    InputRequired,
    NumberRange,
    Optional,
    ValidationError
)



class InventoryForm(FlaskForm):


    blood_group = SelectField(

        "Blood Group",

        choices=[

            ("A+","A+"),
            ("A-","A-"),
            ("B+","B+"),
            ("B-","B-"),
            ("AB+","AB+"),
            ("AB-","AB-"),
            ("O+","O+"),
            ("O-","O-")

        ],

        validators=[
            DataRequired()
        ]

    )


    component = SelectField(

        "Component",

        choices=[

            ("Whole Blood","Whole Blood"),
            ("Plasma","Plasma"),
            ("Platelets","Platelets"),
            ("RBC","RBC")

        ],

        default="Whole Blood"

    )


    units = IntegerField(

        "Units",

        validators=[

            DataRequired(),

            NumberRange(
                min=1,
                max=1000
            )

        ]

    )


    expiry_date = DateField(

        "Expiry Date",

        format="%Y-%m-%d",

        validators=[
            Optional()
        ]

    )


    submit = SubmitField(
        "Save Stock"
    )

    def validate_expiry_date(self, field):
        if field.data and field.data < date.today():
            raise ValidationError("Expiry date cannot be in the past for new stock.")


class InventoryEditForm(FlaskForm):
    """Correct quantity/expiry of an existing record (blood group/component are fixed)."""

    units = IntegerField("Units", validators=[InputRequired(message="Enter the units (0 or more)."), NumberRange(min=0, max=1000)])
    expiry_date = DateField("Expiry Date", format="%Y-%m-%d", validators=[Optional()])
    submit = SubmitField("Update Stock")