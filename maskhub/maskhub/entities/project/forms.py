from flask import url_for
from flask_wtf import FlaskForm
from markupsafe import Markup
from maskhub import models
from sqlalchemy.exc import NoResultFound
from wtforms import (
    IntegerField,
    HiddenField,
    StringField,
    SubmitField,
    TextAreaField,
    validators,
)
from wtforms.widgets import Input


def _validate_maskhub_user(form, field):
    try:
        models.MaskhubUser.query.filter(models.MaskhubUser.id == field.data).one()
    except NoResultFound:
        error_message = Markup(
            'Must be a valid maskhub user ID. Need help? '
            f'<a target="_blank" href="{url_for("frontend.maskhubuser_search")}">'
            'Find the ID corresponding to a user.'
            '</a>'
        )
        raise validators.ValidationError(error_message)


class NewProjectForm(FlaskForm):
    """Project settings"""

    name = StringField(
        "Name", validators=[validators.DataRequired(message="Project name is required")]
    )
    description = TextAreaField("Description")
    owner_id = IntegerField(
        "Owner ID",
        validators=[_validate_maskhub_user],
        widget=Input(input_type="number"),
    )
    done = SubmitField("Done")


class ProtectedConfirmationForm(FlaskForm):
    approved = SubmitField("Yes")
    not_approved = SubmitField("No")
    name = HiddenField()
    description = HiddenField()
    owner_id = HiddenField()
