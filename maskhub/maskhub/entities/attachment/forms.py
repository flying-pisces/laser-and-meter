from maskhub.forms import FlaskForm
from maskhub.forms.json_field import JSONField
from wtforms.validators import DataRequired
from wtforms.fields import StringField, FileField, IntegerField, SubmitField, MultipleFileField
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub import models


class AttachmentUploadForm(FlaskForm):
    target_model_name = SelectFieldDropdown("Target Model Name",
                                            validators=[DataRequired()],
                                            choices=[(key, key) for key in models.LOOKUP
                                                     if key != models.Attachment.model_name])
    target_model_id = IntegerField("Target Model ID", validators=[DataRequired()])
    name = StringField("Name",
                       description="If left empty, will inherit provided file names - shared for all files provided.")
    files = MultipleFileField("Files", validators=[DataRequired()], description="You can provide one or many files.")
    description = StringField("Description", description="Shared for all files provided.")
    meta = JSONField("Meta", description="Shared for all files provided.")
    submit = SubmitField("Done")


class AttachmentEditForm(FlaskForm):
    target_model_name = SelectFieldDropdown("Target Model Name",
                                            validators=[DataRequired()],
                                            choices=[(key, key) for key in models.LOOKUP
                                                     if key != models.Attachment.model_name])
    target_model_id = IntegerField("Target Model ID", validators=[DataRequired()])
    name = StringField("Name", validators=[DataRequired()])
    file_ = FileField("File", description="Leave this blank if you wish to keep the same file.")
    description = StringField("Description")
    meta = JSONField("Meta")
    submit = SubmitField("Done")
