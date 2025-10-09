from wtforms import StringField
from wtforms.widgets import Input


class StaticInput(Input):
    input_type = "text"

    def __call__(self, field, **kwargs):
        return super().__call__(field, value=field.data, readonly=True, **kwargs)


class StaticField(StringField):
    widget = StaticInput()

    def __init__(self, label: str, data="", validators=None, **kwargs):
        super().__init__(label, validators, default=data, **kwargs)
        self.data = data

    def _value(self):
        return self.data

    def process_data(self, value):
        pass

    def process_formdata(self, valuelist):
        pass
