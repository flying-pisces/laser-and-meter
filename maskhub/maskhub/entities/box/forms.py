from maskhub import forms
from maskhub.models import Box, Subassembly
from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from wtforms.fields import Label


GeneratedBoxForm = forms.get_form(Box, additional_excludes={"maskhub_user_id", "updated_maskhub_user_id"})


class BoxForm(GeneratedBoxForm):
    subassemblys = SelectFieldDropdown("Subassemblies", multiple=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.subassemblys.choices = [(str(sa.id), sa.name) for sa in Subassembly.query.all()]
        self.assembled.checked = True
        self.description.label = Label(self.description.label.field_id, "Purpose")
        if box := kwargs.get("obj"):
            self.subassemblys.data = [str(sa.id) for sa in box.subassemblies]
