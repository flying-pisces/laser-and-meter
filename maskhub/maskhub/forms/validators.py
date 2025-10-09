"""
Shared custom validators for forms
"""
from wtforms import ValidationError


def validate_comma_separated_floats(form, field):
    try:
        if field.data and isinstance(field.data, str):
            for x in field.data.split(","):
                float(x)
    except ValueError:
        raise ValidationError(
            "Not a valid text of comma-separated floats (example: 1.0, 2.0, 3)"
        )


def validate_comma_separated_integers(form, field):
    try:
        _ = [int(x) for x in field.data.split(",")]
    except ValueError:
        raise ValidationError(
            "Not a valid text of comma-separated integers (example: 1, 2, 3)"
        )


def validate_comma_separated_strings(form, field):
    try:
        if isinstance(field.data, str):
            _ = [str(x) for x in field.data.split(",")]
    except ValueError:
        raise ValidationError(
            "Not a valid text of comma-separated strings (example: DC_CB_40_1560, DC_CB_160_1560, DC_CB_520_1560)"
        )


def validate_positive(form, field):
    if field.data < 0:
        raise ValidationError("Value must be positive")
