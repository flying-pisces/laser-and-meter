from flask_wtf import FlaskForm
from wtforms import validators
from wtforms import SubmitField, SelectField, StringField


class DataSetAddRunForm(FlaskForm):
    """Add a run to a dataset"""

    run = SelectField("Run", [validators.InputRequired()])
    submit = SubmitField("Add to dataset")


class DataSetAddArbitraryForm(FlaskForm):
    """Add measurements matching a search string to a dataset"""

    search = StringField(
        "Search",
        [validators.InputRequired()],
        render_kw={"placeholder": "e.g. wafer.id=1", "style": "font-family: monospace"},
    )
    submit = SubmitField("Add to dataset")
