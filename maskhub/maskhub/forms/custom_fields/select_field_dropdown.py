import itertools
from typing import Type
from markupsafe import Markup
from wtforms import SelectMultipleField, SelectField
from wtforms.widgets import html_params, Select
from flask_wtf import FlaskForm
from flask import render_template


class SelectDropdownFieldWidget(Select):
    def __init__(self, multiple=False, search=False, sort_alphabetically=True):
        self.multiple = multiple
        self.search = search
        self.sort_alphabetically = sort_alphabetically

    def __call__(self, field, **kwargs):
        kwargs.setdefault("id", field.id)
        if "required" not in kwargs and "required" in getattr(field, "flags", []):
            kwargs["required"] = True
        if self.multiple:
            kwargs["multiple"] = True
        if self.search:
            kwargs["data-live-search"] = "true"
        kwargs["class"] = "selectpicker"
        kwargs["data-actions-box"] = "true"
        kwargs["data-selected-text-format"] = "count > 3"
        html = [f"<select {html_params(name=field.name, **kwargs)}>"]
        for val, label, selected in field.iter_choices():
            html.append(self.render_option(val, label, selected))
        html.append("</select>")
        return Markup("".join(html))


class SelectFieldDropdown(SelectMultipleField):
    def __init__(
        self,
        label=None,
        validators=None,
        coerce=str,
        choices=None,
        validate_choice=False,
        multiple=False,
        search=True,
        sort_alphabetically=True,
        **kwargs,
    ):
        self.multiple = multiple
        self.sort_alphabetically = sort_alphabetically
        super().__init__(
            label=label,
            validators=validators,
            coerce=coerce,
            choices=choices,
            validate_choice=validate_choice,
            widget=SelectDropdownFieldWidget(multiple=multiple, search=search, sort_alphabetically=sort_alphabetically),
            **kwargs,
        )

    def render(self, request_args, index=None):
        return render_template(
            "forms/standalone_wtform_field.html",
            field=self,
            args=request_args,
            index=index,
        )

    def iter_choices(self):
        if not self.choices:
            _choices = []
        elif isinstance(self.choices, dict):
            sorted_choices = (
                sorted(list(itertools.chain.from_iterable(self.choices.values()))) if self.sort_alphabetically else self.choices
            )  # noqa
            _choices = sorted_choices
        elif isinstance(self.choices[0], (list, tuple)):
            sorted_choices = sorted(self.choices, key=lambda x: x[1]) if self.sort_alphabetically else self.choices
            values, labels = zip(*sorted_choices)
            if "" in values:
                null_index = values.index("")
                item = sorted_choices.pop(null_index)
                sorted_choices.insert(0, item)
            _choices = sorted_choices
        else:
            sorted_choices = sorted(self.choices) if self.sort_alphabetically else self.choices
            _choices = zip(sorted_choices, sorted_choices)

        if self.multiple:
            for value, label in _choices:
                selected = self.data is not None and self.coerce(value) in self.data
                yield (value, label, selected)
        else:
            for value, label in _choices:
                yield (value, label, self.coerce(value) == self.data)

    def process_data(self, value):
        if self.multiple:
            try:
                self.data = list(self.coerce(v) for v in value)
            except (ValueError, TypeError):
                self.data = None
        else:
            try:
                if value is None:
                    raise ValueError()

                self.data = self.coerce(value)
            except (ValueError, TypeError):
                self.data = None

    def process_formdata(self, valuelist):
        if self.multiple:
            try:
                self.data = list(self.coerce(x) for x in valuelist)
            except ValueError:
                raise ValueError(self.gettext("Invalid choice(s): one or more data inputs could not be coerced"))
        else:
            if valuelist:
                try:
                    self.data = self.coerce(valuelist[0])
                except ValueError:
                    raise ValueError(self.gettext("Invalid Choice: could not coerce"))

    def pre_validate(self, form):
        if self.multiple:
            if self.data and self.choices:
                values = list(c[0] for c in self.choices)
                for d in self.data:
                    if d not in values:
                        raise ValueError(self.gettext("'%(value)s' is not a valid choice for this field") % dict(value=d))
        else:
            if self.validate_choice:
                for _, _, match in self.iter_choices():
                    if match:
                        break
                else:
                    raise ValueError(self.gettext("Not a valid choice"))


class NestedSelectField(SelectField):
    def __init__(
        self,
        label: str,
        loads_from: str,
        forms: dict[str, Type[FlaskForm]],
        index=0,
        **kwargs,
    ):
        super().__init__(label, choices=list(forms.keys()), **kwargs)
        self.loads_from = loads_from
        self.forms = forms
        self.index = index

    def update_forms(self, forms: dict[str, Type[FlaskForm]]):
        self.forms = forms
        self.choices = list(forms)

    def render(self, request_args, target_index=None):
        child_path = request_args.get("nested_select_child_path", None)
        form = self.get_form(request_args)

        if child_path:
            return self._render_child(form, child_path, request_args)

        return self._render_fields(form, target_index)

    def __call__(self, **kwargs):
        target_id = f"{self.name}_{self.index}-nested"
        htmx_args = {
            "hx-post": self.loads_from,
            "hx-trigger": "load, change",
            "hx-include": "form",
            "hx-target": f"#{target_id}",
        }
        target_params = html_params(id=target_id, style="margin-top: 1rem")
        input_markup = super().__call__(**kwargs, **htmx_args)
        return Markup(f"{input_markup}<div {target_params}></div>")

    def get_form(self, request_args):
        prefix = self._get_prefix()
        clean_args = self._get_args_without_prefix(prefix, request_args)
        selected_form_class = self.forms[clean_args[self.short_name]]

        return selected_form_class(prefix=prefix, **clean_args)

    def _render_child(self, form, child_path, request_args):
        child_form = form

        for child in child_path.split(","):
            child_select = getattr(form, child)
            child_form = child_select.get_form(request_args)

        return self._render_fields(child_form)

    @staticmethod
    def _render_fields(next_child, target_index):
        return render_template(
            "forms/standalone_wtform_fields.html",
            fields=next_child,
            target_index=target_index,
        )

    def _get_prefix(self):
        return self.name[: -len(self.short_name)]

    @staticmethod
    def _get_args_without_prefix(prefix, request_args):
        prefix_length = len(prefix)

        return {key[prefix_length:]: value for key, value in request_args.items()}
