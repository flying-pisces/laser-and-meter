from flask_wtf import FlaskForm
from wtforms import HiddenField, SubmitField

from maskhub import models
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown


class AssociateTestRequestsForm(FlaskForm):
    test_requests = SelectFieldDropdown("Test Requests", multiple=True)
    test_request_group_id = HiddenField()
    cancel = SubmitField("Cancel")
    associate = SubmitField("Submit")

    def __init__(self, **formdata):
        test_request_details = [
            (t.id, f"TestRequest#{t.id}")
            for t in models.TestRequest.query.with_entities(models.TestRequest.id).all()
        ]
        super().__init__(**formdata)
        self.test_requests.choices = test_request_details
        self.test_requests.data = [
            str(test_request.id)
            for test_request in models.TestRequest.query.filter(
                models.TestRequest.test_request_group_id
                == formdata.get("test_request_group_id")
            )
            .with_entities(models.TestRequest.id)
            .all()
        ]
