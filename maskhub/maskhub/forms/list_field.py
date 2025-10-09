from flask import render_template
from wtforms import ValidationError, widgets

from maskhub.core.frontend.views.validate_list import validate_list


class AddModulePathMethod:
    @classmethod
    def module_path(cls):
        return cls.__module__ + '.' + cls.__qualname__


def valid_list(astype, unique):
    def _validate(form, field):
        response = validate_list(field.data, astype, unique)
        if len(response):
            raise ValidationError(response)

    return _validate


class ListWidget(widgets.TextInput):
    """ListWidget displays errors below a form input field caused by bad object instantiations in a comma-separated list

    Attributes:
        astype (str): Stringified version of a class module whose `__init__` takes one argument and raises an exception
            when the input doesn't conform to the casting rule. In other words, the `__init__` acts as a casting
            function and fails when the input string cannot be cast to that type. Default: `'str'`
        unique (bool): Boolean flag that validates whether every entry needs to be unique. Default: `False`

    Note:
        The builtin types `str`, `int`, and `float` can be used directly as `'str'`, `'int'`, and `'float'`,
            respectively, because they throw exceptions in their `__init__` when the single input cannot
            be cast to the type.
        To add this functionality to a custom class, it's recommended to have the custom class inherit the
            `AddModulePathMethod` class from the same module as ListWidget and use its `module_path()` method
            as the argument for `ListWidget.astype`

    Examples:
        This example shows a custom class that throws an exception in its `__init__` when the single input
        doesn't conform to the expected inputs. This custom class is then used in the `ListField` of a `FlaskForm`
        to validate individual entries in a comma-separated list, where each entry must be at least 5 characters
        long. The `ListWidget

    >>> from maskhub.forms.list_field import AddModulePathMethod, valid_list, ListWidget
    >>> class MyCustomClass(AddModulePathMethod):
    ...    def __init__(self, input_str):
    ...        if len(input_str) < 5:
    ...            raise RuntimeError(f"Entry {input_str} must be at least 5 characters long")
    ...        self.value = input_str
    ...    def __eq__(self, value):  # Note: if `unique == False`, then `__eq__` does not need to be defined
    ...        return self.value == value
    ...
    >>> list_args = {'astype': MyCustomClass.module_path(), 'unique': True}
    >>> class SimpleForm(FlaskForm):
    ...    list_of_items = StringField(
    ...        "List of Items",
    ...        validators=[valid_list(*list_args)],
    ...        widget=ListWidget(**list_args),
    ...        description="List of items that are castable to MyCustomClasss",
    ...    )
    ...
    """

    def __init__(self, astype, unique=False):
        super().__init__()
        self.astype = astype or 'str'
        self.unique = unique

    def __call__(self, field, **kwargs):
        return render_template(
            "crud/list_field.html",
            field=field,
            astype=self.astype,
            unique=self.unique,
            **kwargs,
        )
