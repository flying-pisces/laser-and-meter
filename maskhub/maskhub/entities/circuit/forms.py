from maskhub.forms.custom_fields.select_field_dropdown import SelectFieldDropdown
from maskhub import forms
from maskhub.models import Circuit
from maskhub.entities.circuit.types import CircuitTypes
from wtforms.validators import DataRequired


# Start from the auto-generated form
GeneratedCircuitForm = forms.get_form(
    Circuit, additional_excludes={"circuit_type"}
)


class CircuitForm(GeneratedCircuitForm):
    circuit_type = SelectFieldDropdown("Circuit Type", validators=[DataRequired()])

    def __init__(self, **form_data):
        super().__init__(**form_data)
        self.circuit_type.choices = [
            (circuit_type.value, circuit_type.name) for circuit_type in CircuitTypes
        ]
