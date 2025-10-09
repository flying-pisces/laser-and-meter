from json import JSONDecodeError
from wtforms import fields
import json
from flask import render_template
from maskhub.frontend.formats import convert_to_json_compatible


class JSONWidget:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, field, **kwargs):
        return render_template(
            "crud/json_field.html",
            field=field,
            **kwargs,
        )


class JSONField(fields.TextAreaField):
    widget = JSONWidget()

    def _value(self):
        return self.data if self.data else {}

    def process_formdata(self, valuelist):
        if valuelist:
            try:
                self.data = json.loads(convert_to_json_compatible(str(valuelist[0])))
            except JSONDecodeError:
                self.data = json.loads(json.dumps(convert_to_json_compatible(valuelist[0])))
            except Exception as e:
                raise JSONDecodeError(str(e))
        else:
            self.data = None

    def pre_validate(self, form):
        super().pre_validate(form)
        if self.data:
            try:
                json.dumps(self.data)
            except Exception as e:
                raise JSONDecodeError(str(e))

    def wrap_formdata(self, *form, **formdata):
        """Wtforms has a meta attribute. Avoids AttributeError when pushing 'meta' fields to wtforms"""
        if self.name == "meta":
            return form[0]._wtforms_meta.wrap_formdata(form[0], *form, **formdata)
