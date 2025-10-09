from maskhub import models, forms, analysis_functions
from maskhub.models import BinListStrategies
from maskhub.forms import NoCsrfForm, JSONField
from maskhub.forms.custom_fields.select_field_dropdown import NestedSelectField, SelectField, SelectFieldDropdown
from wtforms import HiddenField, SubmitField
from wtforms.validators import DataRequired
from flask_wtf import FlaskForm


GeneratedSpecLimitForm = forms.get_form(
    models.SpecLimit,
    additional_excludes={
        "user_id",
        "maskhub_version",
        "analysis_function",
        "bin_limits",
        "thread_number",
        "hash",
        "bin_list_strategy",
        "revision",
        "is_latest",
    }
)


class SpecLimitNewForm(GeneratedSpecLimitForm):
    bin_list_strategy = SelectFieldDropdown("List Strategy", choices=[(s.value, s.value) for s in BinListStrategies])
    analysis_function_type = NestedSelectField(
        "Analysis Function Type", "/speclimits/nested/analysis_function_type", forms={}, validators=[DataRequired()]
    )
    analysis_function = HiddenField()
    bin_limits = JSONField("Bin Limits", default=[])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        analysis_function_forms = {
            type: self._get_analysis_function_form(choices)
            for type, choices in analysis_functions.MODEL_FUNCTION_MAPPING.items()
        }
        self.analysis_function_type.update_forms(analysis_function_forms)
        # forms.get_form seems to pack InputRequired on this field which fails validation, so we removed it
        self.analysis_key.validators = self.analysis_key.validators[1:]
        if obj := kwargs.get("obj"):
            functions = {k: list(v.keys()) for k, v in analysis_functions.MODEL_FUNCTION_MAPPING.items()}
            for type, functions in functions.items():
                if obj.analysis_function in functions:
                    self.analysis_function_type.data = type
        if kwargs.get("bin_limits") and isinstance(kwargs.get("bin_limits"), list):
            self.bin_limits.data = kwargs.get("bin_limits")
        if kwargs.get("criteria") and isinstance(kwargs.get("criteria"), dict):
            self.criteria.data = kwargs.get("criteria")

    def validate_analysis_function(form, field):
        for choices in analysis_functions.MODEL_FUNCTION_MAPPING.values():
            if field.data in choices:
                return field.data
        raise ValueError(f"Analysis Function must be a valid function name not: {field.data}")

    def validate_bin_limits(form, field):
        bin_limits = field.data
        if not isinstance(bin_limits, list):
            raise TypeError("Bin limits must be a valid list")
        if len(bin_limits) < 2:
            raise ValueError("Bin limit length must be at least 2 in order to specify a passing and a failing bin.")
        if len(bin_limits) != len(set(bin_limits)):
            raise ValueError("Bin limits cannot have repeated values because it creates ambiguity.")
        if bin_limits[0] == '+':
            end = 2 if bin_limits[-1] == '-' else 1
            if any(not isinstance(bl, float | int) for bl in bin_limits[1:len(bin_limits) - (end - 1)]):
                raise TypeError("Bin limits must be a list of floats or ints.")
            if not all(bin_limits[i] > bin_limits[i+1] for i in range(1, len(bin_limits) - end)):
                raise ValueError("If bin limits start with '+' then the bin limits must be monotonically decreasing")
        elif bin_limits[0] == '-':
            end = 2 if bin_limits[-1] == '+' else 1
            if any(not isinstance(bl, float | int) for bl in bin_limits[1:len(bin_limits) - (end - 1)]):
                raise TypeError("Bin limits must be a list of floats or ints.")
            if not all(bin_limits[i] < bin_limits[i+1] for i in range(1, len(bin_limits) - end)):
                raise ValueError("If bin limits start with '-' then the bin limits must be monotonically increasing")
        else:
            if any(not isinstance(bl, float | int) for bl in bin_limits):
                raise TypeError("Bin limits must be a list of floats or ints.")
            if not all(bin_limits[i] > bin_limits[i+1] for i in range(1, len(bin_limits) - 1)) and not all(bin_limits[i] < bin_limits[i+1] for i in range(1, len(bin_limits) - 1)): # noqa
                raise ValueError("Bin limit values must be monotonic")

    def _get_analysis_function_form(self, choices):
        class AnalysisFunctionForm(NoCsrfForm):
            analysis_function = SelectField(
                "Analysis Function",
                choices=[(c, c) for c in choices],
                validators=[DataRequired()],
            )

        return AnalysisFunctionForm

    def _field_ordering(self, field):
        """Sets the default ordering of fields"""
        return dict(
            name=10,
            description=9,
            spec_id=8,
            analysis_function_type=7,
            analysis_key=6,
            submit=-1
        ).get(field.id, 0)


class NewRevisionForm(FlaskForm):
    bin_limits = JSONField(
        "Bin Limits",
        description="List = [A', A, B, C, ...] bin values with the same units as the analysis key output. Comparisons at bin limit boundaries choose the higher bin (So a value equal to A' will return an F grading). List must be monotonically increasing or decreasing.", # noqa
        validators=[DataRequired()]
    )
    criteria = JSONField("Critieria")
    submit = SubmitField()


class ListStrategyForm(NoCsrfForm):
    bin_list_strategy = SelectFieldDropdown(
        "List Strategy",
        choices=[(s.value, s.value) for s in BinListStrategies], validators=[DataRequired()]
    )
    submit = SubmitField()
