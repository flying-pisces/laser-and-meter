import sqlalchemy
from sqlalchemy.orm.attributes import flag_modified
from flask import render_template, request, flash, redirect, url_for
from itertools import chain
from maskhub import models, forms
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import tabs
from maskhub.entities.subassembly_definition.mes import update_subassembly_definition_in_mes
from maskhub.forms.custom_fields.expandable_field_list import ExpandableFieldList, populate_expandable_lookup_fields

GETPOST = ["GET", "POST"]
MASKHUB_USER_ATTRIBUTES = [
    "created_user",
    "maskhub_user",
    "owner",
    "requestor",
    "requester",
    "submitter",
    "updated_maskhub_user",
    "user",
]


class Crud(object):
    """Generic CRUD view"""

    model = None
    form = None
    view_template = "crud/view.html"
    new_template = "crud/new.html"
    obj_template = "crud/obj.html"
    metadata_template = None
    toggle_cascade = None
    button_template = "crud/buttons.html"
    extra_buttons = None
    live_update = False
    downloadable = True
    attachments = True

    def __init__(self, app, model=None):
        """Constructor"""
        self.tabs = {}
        self.app = app
        if model:
            self.model = model
        self.model_name = self.model.__name__.lower()
        self.endpoints = {}
        self.id_key = f"{self.model_name}_id"
        all_tabs = self.get_tabs()
        if self.attachments:
            all_tabs = chain(all_tabs, self.get_attachment_tab())
        for tab in all_tabs:
            self.tabs[tab.name] = tab

    def get_tabs(self):
        """Generates all the tabs"""
        yield tabs.OverviewTab()
        yield tabs.EditTab()
        yield tabs.DeleteTab()

    def get_attachment_tab(self):
        """Generates an attachment tab if attachments is set to true"""
        if self.attachments:
            yield tabs.AttachmentTab()

    def bind(self, blueprint):
        """Bind the CRUD class to a blueprint"""
        self.bind_new(blueprint)
        self.bind_toggle(blueprint)
        for tab in self.tabs.values():
            tab.bind(self, blueprint)
        if hasattr(self.model, "description"):
            self.bind_description(blueprint)

    def name(self, obj):
        """Get a representative name of a thing, used in templates"""
        if hasattr(obj, "name"):
            return obj.name
        return f"{obj.model_name} #{obj.id}"

    def description(self, obj):
        """
        Get a description of the thing.
        Used when we need to borrow e.g. the description of a parent
        """
        if hasattr(obj, "description"):
            return obj.description

    def create_populated_object(self, form):
        """Create the populated object from the form"""
        obj = self.model()
        form.populate_obj(obj)
        return obj

    def fetch_object(self, **kwargs):
        """Retrieve the main object for this crud view"""
        return self.model.query.get_or_404(kwargs.get(self.id_key))

    def url(self, key, obj_id, **kwargs):
        """Find the URL for a view"""
        kwargs.update({f"{self.model_name}_id": obj_id})
        if key in self.tabs:
            return self.tabs[key].get_url(obj_id, **kwargs)
        elif key in {"new", "jobs", "toggle", "qrlabel", "edit_description"}:
            return url_for(f"frontend.{self.model_name}_{key}", **kwargs)

    def bind_toggle(self, blueprint):
        """Bind the toggle endpoint to a blueprint"""
        endpoint = f"{self.model.model_name}_toggle"
        url = f"/{self.model.model_name}/<int:{self.id_key}>/toggle"
        blueprint.add_url_rule(url, endpoint=endpoint, view_func=self.toggle, methods=["POST"])

    def toggle(self, **kwargs):
        """Toggle a flag"""
        # Set the new value
        obj = self.fetch_object(**kwargs)
        flag = request.args.get("flag")
        setattr(obj, flag, not getattr(obj, flag))
        new_value = getattr(obj, flag)
        models.db.session.add(obj)

        # Optionally, toggle to all children
        if self.toggle_cascade:
            for child in getattr(obj, self.toggle_cascade):
                setattr(child, flag, new_value)
                models.db.session.add(child)
        models.db.session.commit()

        # Notify and respond
        flash(f"Set {flag} = {str(new_value).lower()} for {self.model_name} #{obj.id}")
        if self.toggle_cascade:
            flash(f"Also cascaded {flag} = {str(new_value).lower()} to children")
        return redirect(self.url("overview", obj.id))

    def bind_new(self, blueprint):
        """Bind the `new` endpoint to a blueprint"""
        endpoint = f"{self.model.model_name}_new"
        url = f"/{self.model.model_name}s/new"
        blueprint.add_url_rule(url, endpoint=endpoint, view_func=self.new, methods=GETPOST)

    def bind_description(self, blueprint):
        """Bind the endpoint used to edit descriptions"""
        endpoint = f"{self.model.model_name}_edit_description"
        url = f"/{self.model.model_name}/<int:{self.id_key}>/edit_description"
        blueprint.add_url_rule(url, endpoint=endpoint, view_func=self.edit_description, methods=GETPOST)

    def new(self):
        """Create a new object"""
        form = self.form or forms.get_form(self.model)
        form = form()
        if request.method == "POST" and form.validate():
            obj = self.create_populated_object(form)
            for maskhub_user_attribute in MASKHUB_USER_ATTRIBUTES:
                if getattr(self.model, f"{maskhub_user_attribute}_id", None):
                    setattr(obj, f"{maskhub_user_attribute}_id", get_current_user().id)
            models.db.session.add(obj)
            try:
                models.db.session.commit()
                flash(f"Created {self.model_name} #{obj.id}")
                return redirect(self.url("overview", obj.id))
            except sqlalchemy.exc.IntegrityError as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def render_form_template_with_hidden_fields(self, form):
        """Renders the form template by setting hidden fields that are coming from the url args"""
        for key, value in request.args.items():
            if hasattr(form, key) and getattr(form, key).type == ExpandableFieldList.__name__:
                populate_expandable_lookup_fields(form, request.args)
            elif hasattr(form, key + "_id"):
                getattr(form, key + "_id").data = value
            elif hasattr(form, key):  # noqa
                getattr(form, key).data = value
        return render_template(self.new_template, form=form, crud=self)

    def edit(self, obj, form, *args, **kwargs):
        """Update an object"""
        obj_name = obj.name if hasattr(obj, "name") else obj.id
        form.populate_obj(obj)
        if getattr(obj, "updated_maskhub_user_id", None):
            obj.updated_maskhub_user_id = get_current_user().id
        models.db.session.add(obj)
        models.db.session.commit()
        flash(f"Updated {obj.model_name}: {obj_name}")
        self.after_edit(obj, form)
        return redirect(self.url("overview", obj.id))

    def after_edit(self, obj, form=None):
        """Any additional actions which should be applied after editing"""
        pass

    def edit_description(self, **kwargs):
        """Inline description editor"""
        obj = self.model.query.get_or_404(kwargs.get(self.id_key))
        if "cancel" in request.args:
            return render_template("crud/description.html", obj=obj, crud=self)
        if request.method == "POST":
            new_description = request.form.get("description", None)
            obj.description = new_description
            # TODO: Remove next two lines when we have columnized test requests
            if obj.model_name == models.TestRequest.model_name:
                _update_test_request_description_in_form_data(obj, new_description)
            if obj.model_name == models.SubassemblyDefinition.model_name:
                update_subassembly_definition_in_mes(obj)
            models.db.session.add(obj)
            models.db.session.commit()
            return redirect(self.url("overview", obj_id=obj.id))
        return render_template("crud/edit_description.html", obj=obj, crud=self)


# TODO: Remove when we have columnized test requests
def _update_test_request_description_in_form_data(testrequest: models.TestRequest, description: str) -> None:
    form_data = testrequest.meta["form_data"].get("overview") or testrequest.meta["form_data"].get("test_details")
    form_data["description"] = description
    flag_modified(testrequest, "meta")
