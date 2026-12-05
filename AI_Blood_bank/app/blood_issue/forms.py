from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    SelectField,
    IntegerField,
    SubmitField
)

from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange
)



class BloodIssueForm(FlaskForm):


    patient_name = StringField(
        "Patient Name",
        validators=[
            DataRequired(),
            Length(max=120)
        ]
    )


    hospital_name = StringField(
        "Hospital Name",
        validators=[
            DataRequired(),
            Length(max=150)
        ]
    )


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

        ]

    )


    units = IntegerField(

        "Units",

        validators=[

            DataRequired(),

            NumberRange(
                min=1,
                max=50
            )

        ]

    )


    submit = SubmitField(
        "Issue Blood"
    )