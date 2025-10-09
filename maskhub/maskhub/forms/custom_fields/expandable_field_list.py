from flask import render_template
from markupsafe import Markup
from wtforms import FieldList
from wtforms.widgets import html_params
from werkzeug.datastructures import MultiDict
from maskhub import models
from wtforms.utils import UnsetValue
from sqlalchemy import select


class ExpandableFieldListWidget:
    def __call__(self, field, loads_from, parent_name, show_remove, **kwargs):
        container_id = f"{parent_name}-wrapper"
        field_args = {
            "class": "form-control form-group",
            **kwargs,
        }
        button_args = {
            "hx-trigger": "click",
            "hx-include": "form",
            "hx-target": f"#{container_id}",
            "hx-swap": "outerHTML",
        }
        add_button_args = {
            **button_args,
            "class": "btn btn-sm btn-outline-success m-2",
            "hx-get": f"{loads_from}?action=add",
        }
        remove_button_args = {
            **button_args,
            "class": "btn btn-sm btn-outline-danger m-2",
            "hx-get": f"{loads_from}?action=remove",
        }

        error_html = self._get_error_html(field)
        field.errors = []

        return Markup(
            " ".join(
                [
                    f"<div {html_params(id=container_id)}>",
                    " ".join(
                        [
                            f"<div {html_params(**field_args)}>{self.render_subfield(subfield)}</div>"
                            + render_template("forms/hidden_tag.html", **{"form": subfield})
                            for subfield in field
                        ]
                    ),
                    f"<div><button {html_params(**add_button_args)}><i class='fa fa-plus me-1'></i>Add</button>",
                    f"<button {html_params(**remove_button_args)}><i class='fa fa-minus me-1'></i>Remove</button>" if show_remove else "",
                    "</div><div>",
                    *error_html,
                    "</div></div>",
                ]
            )
        )

    @staticmethod
    def render_subfield(subfield):
        out_str = ""
        for field in subfield:
            out_str += render_template("forms/expandable_subfield.html", **{"field": field})
        return out_str

    def _get_error_html(self, field) -> list[str]:
        return [self._get_error_html_for_single_entry(index, errors) for index, errors in enumerate(field.errors) if errors]

    @staticmethod
    def _get_error_html_for_single_entry(index, errors) -> str:
        error_messages = []

        # This assumes that each error text properly references the field that is invalid.
        for field_errors in errors.values():
            field_error_text = " ".join(field_errors)
            error_messages.append(f"<span>{field_error_text}</span>")

        error_html = "\n".join(error_messages)
        return f'<div class="help-block"><span>Entry #{index + 1} is invalid: </span>{error_html}</div>'


class ExpandableFieldList(FieldList):
    def __init__(self, unbound_field, loads_from: str, label="", **kwargs):
        super().__init__(
            unbound_field,
            label=label,
            min_entries=1,
            widget=ExpandableFieldListWidget(),
            **kwargs,
        )
        self.loads_from = loads_from
        self._validate_args = (None, tuple())

    def __call__(self, **kwargs):
        return super().__call__(
            loads_from=self.loads_from,
            parent_name=self.name,
            show_remove=len(self.entries) > 1,
            **kwargs,
        )

    def resize_and_render(self, action):
        if action == "remove":
            self.pop_entry()
            self.validate(*self._validate_args)
        else:
            self.append_entry()

        return render_template("forms/standalone_wtform_field.html", field=self)

    def validate(self, form, extra_validators=tuple()):
        self._validate_args = (form, extra_validators)

        try:
            return super().validate(form, extra_validators)
        except AttributeError:
            return True

    def process(self, formdata, data=UnsetValue(), extra_filters=None):
        if isinstance(data, int):
            data = [data]
        return super().process(formdata, data, extra_filters)

    def _get_prefix(self):
        return self.name[: -len(self.short_name)]


def populate_expandable_lookup_fields(form, form_obj):
    fields = [field for field in form._fields.values() if isinstance(field, ExpandableFieldList)]
    for field in fields:
        if isinstance(form_obj, MultiDict):
            ids = [int(i) for i in form_obj.getlist(field.name)]
            model_name = form_obj.get("model_name")
            model = models.lookup(model_name)
            objects = model.query.filter(model.id.in_(ids)).all()
        else:
            rels = [r for r in form_obj.__mapper__.relationships if r.secondary is not None]
            association_table = [r for r in rels if field.name in [c.name for c in r.secondary.columns]][0].secondary
            primary_cols = [
                fk.parent for fk in association_table.foreign_keys
                if fk.column.table == form_obj.model.__table__ and fk.column.name != field.name
            ]
            if field.name.startswith("reference_"):
                primary_column = [c for c in primary_cols if c.name.startswith("dependent_")][0]
            elif field.name.startswith("dependent_"):
                primary_column = [c for c in primary_cols if c.name == field.name or c.name.startswith("reference_")][0]
            else:
                primary_column = primary_cols[0]
            objects = models.db.session.execute(select(association_table).where(primary_column == form_obj.id)).mappings().all()

        if objects:
            subform = field.entries[0].form_class
            field.pop_entry()
            for index, object in enumerate(objects):
                field.append_entry(subform)
                for key in object.keys():
                    if key in field.entries[index].data.keys():
                        getattr(field.entries[index], key).data = object.get(key)
