from flask_wtf import FlaskForm
from maskhub.forms.validators import validate_comma_separated_integers
from wtforms import (
    BooleanField,
    IntegerField,
    HiddenField,
    StringField,
    SubmitField,
)
from wtforms.validators import DataRequired, InputRequired


class MergeRunsForm(FlaskForm):
    """Form for merging runs"""

    source = StringField(
        "Source Run(s)", validators=[DataRequired(), validate_comma_separated_integers]
    )
    target = IntegerField("Target Run", validators=[InputRequired()])
    submit = SubmitField("Merge")


class ConfirmMergeRunsForm(FlaskForm):
    """Form for confirming the merging of runs"""

    cancel = SubmitField("Cancel")
    confirm = SubmitField("Confirm")
    target = HiddenField()
    source = HiddenField()
    source_measurements = HiddenField()


def get_quality_flag_form(run, QUALITY_FLAGS):
    """Constructs a form with a lot of checkboxes"""

    class QualityFlagForm(FlaskForm):
        pass

    for k, v in QUALITY_FLAGS.items():
        setattr(QualityFlagForm, k, BooleanField(label=v))

    QualityFlagForm.submit = SubmitField("Done")
    return QualityFlagForm
