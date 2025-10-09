import datetime
from uuid import uuid4

from flask import (
    request,
    render_template,
    url_for,
    current_app,
    flash,
    redirect,
)
from markupsafe import Markup
from sqlalchemy import cast, Integer
from werkzeug.routing import RoutingException

from maskhub import delete
from maskhub import forms
from maskhub import joins
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import filters
from maskhub.core.htmx_toast import add_toast


class Card(object):
    """A card"""

    name = None
    template = None
    view_template = None
    load_function = None
    has_endpoint = False
    allow_post = False
    load_default = True
    empty_spec = "obj.id"
    empty_template = "crud/card/empty.html"
    empty_message = "No results."
    visibility_key = None

    def __init__(
        self,
        template=None,
        load=None,
        name=None,
        empty=None,
        empty_message=None,
        visibility_key=None,
    ):
        """Constructor"""
        self.name = name or self.name
        if self.name is None:
            self.name = f"card-{uuid4()}"
        self.template = template or self.template
        self.view_template = self.view_template or self.template
        self.load_function = load or self.load_function
        self.empty_spec = empty or self.empty_spec
        self.empty_message = empty_message or self.empty_message
        self.visibility_key = visibility_key or self.visibility_key

    def load(self, obj):
        """Override this to define how the card loads its data"""
        return self.load_function(obj) if self.load_function else dict()

    def load_async(self, obj):
        """Gets called when the card renders out-of-band"""
        return self.load(obj)

    def bind(self, crud, blueprint, tab):
        """Called after the card is created"""
        self.crud = crud
        self.blueprint = blueprint
        self.tab = tab
        self.model = crud.model
        self.model_name = crud.model_name
        if self.has_endpoint:
            self.bind_endpoints(crud, blueprint, tab)

    def get_url(self, obj_id, **kwargs):
        """Gets a URL"""
        kwargs.update({self.crud.id_key: obj_id})
        return url_for(f"frontend.{self.endpoint}", **kwargs)

    def bind_endpoints(self, crud, blueprint, tab):
        """Binds any endpoints required for the card"""
        self.url = f"/{crud.model_name}/<int:{crud.id_key}>/{self.tab.name}/{self.name}"
        self.endpoint = f"{crud.model_name}_{tab.name}_{self.name}"
        methods = ["GET", "POST"] if self.allow_post else ["GET"]
        blueprint.add_url_rule(self.url, endpoint=self.endpoint, view_func=self.view, methods=methods)

    def render(self, obj, is_async=False, **kwargs):
        """Render the card"""
        should_load = is_async or self.load_default
        data = self.load(obj) if should_load else dict()
        data.update(kwargs)
        if not self.check_visibility(is_async, obj, data):
            return ""
        is_empty = self.is_empty(obj, data)
        template = self.get_template(is_async, is_empty)
        page_data = dict(obj=obj, active_card=self, active_tab=self.tab, crud=self.crud)
        rendered = render_template(template, **page_data, **data)
        return Markup(rendered)

    def check_visibility(self, is_async, obj, data):
        """Don't override this method, handles async behavior"""
        return self.is_visible(obj, **data)

    def get_template(self, is_async, is_empty):
        """Get the right template"""
        template = self.view_template if is_async else self.template
        return self.empty_template if is_empty else template

    def view(self, *args, **kwargs):
        """View the card"""
        obj = self.crud.fetch_object(**kwargs)
        if request.method == "POST":
            return self.post(obj, **kwargs)
        return self.render(obj, is_async=True, **kwargs)

    def is_visible(self, obj, **kwargs):
        """Check if the card should be hidden"""
        key = self.visibility_key
        if key is None:
            return True
        return getattr(obj, key) if hasattr(obj, key) else False

    def is_empty(self, obj, data):
        """Check if a card is empty"""
        location, key = self.empty_spec.split(".")
        value = getattr(obj, key, None) if location == "obj" else data.get(key, None)
        return not bool(value)

    def post(self, obj, **kwargs):
        """Handle a POST to this card's endpoint. Override this, or use FormCard and .action()."""
        return "POST action was not defined"


class AsyncCard(Card):
    """A card which loads content asynchronously"""

    has_endpoint = True
    load_default = False

    def check_visibility(self, is_async, obj, data):
        """Don't call self.is_visible() on first pass"""
        if is_async is False:
            return True
        return self.is_visible(obj, **data)

    def get_template(self, is_async, is_empty):
        """Get the right template"""
        template = self.template if is_async else "crud/card/async.html"
        return self.empty_template if is_empty and is_async else template


class LiveCard(Card):
    """A card which automatically refreshes itself"""

    has_endpoint = True

    def get_template(self, is_async, is_empty):
        """Get the right template"""
        return "crud/card/live.html"


class InfiniteScrollCard(Card):
    """A card which does infinite scrolling"""

    template = "crud/infinite/table.html"
    view_template = "crud/infinite/page.html"
    row_template = None
    target_model = None
    title = None
    extra_data = None
    has_endpoint = True
    strategy = None
    name = None
    model_name_overwrite = None

    def __init__(self, target_model, extra_data=None, strategy=None, row_template=None, name=None, title=None, template=None):
        """Override constructor for the card"""
        self.target_model = target_model
        self.title = self.title or filters.plural(filters.desql(self.target_model.model_name))
        auto_template = f"{self.target_model.model_name}/preview.html"
        self.row_template = row_template or self.row_template
        self.row_template = self.row_template or auto_template
        self.name = self.name or f"{target_model.model_name}_infinite_scroll"
        self.strategy = strategy or self.strategy
        self.extra_data = extra_data or None
        self.template = template or self.template

    def query(self, obj):
        """Override this to set the query that will be infinite scrolled"""
        return joins.query(self.target_model, self.model).filter(self.model.id == obj.id).distinct().order_by(self.target_model.id.desc())

    def load(self, obj):
        """Called when the card is first rendered, gets a bunch of stuff"""
        page = int(request.args.get("page", 1))
        query = self.query(obj)
        page_size = current_app.config["INFINITE_SCROLL_PAGE_SIZE"]
        query = query.limit(page_size)
        query = query.offset(page_size * (page - 1))
        query = self.apply_loading_strategies(query)
        rows = query.all()
        extra_data = self.load_extra_data(obj, rows)
        return dict(rows=rows, page=page, **extra_data)

    def load_extra_data(self, obj, rows):
        """Override this to load any additional data required to render the rows"""
        return self.extra_data(obj, rows) if self.extra_data else dict()

    def apply_loading_strategies(self, query):
        """Override this to get fancy with loading"""
        return self.strategy(query) if self.strategy else query

    def search_url(self, obj):
        """Get the search url"""
        endpoint = f"frontend.{self.target_model.model_name}_search"
        args = {f"{obj.model_name}.id": obj.id}
        return url_for(endpoint, **args)

    def search_table_view_url(self, obj):
        """Get the URL for the table view of search"""
        try:
            endpoint = f"frontend.{self.target_model.model_name}_search_table_view"
            args = {f"{obj.model_name}.id": obj.id}
            return url_for(endpoint, **args)
        except RoutingException:
            return None


class FormCard(Card):
    """A card which displays a form"""

    template = "crud/form.html"
    form = None
    allow_post = True
    has_endpoint = True

    def __init__(self, form=None, *args, **kwargs):
        """Initialize"""
        super().__init__(*args, **kwargs)
        self.form = form or self.form

    def get_form(self, obj):
        """Overload this to load forms dynamically"""
        return self.form(obj=obj)

    def load(self, obj):
        """Just loads the populated form"""
        return dict(form=self.get_form(obj))

    def action(self, obj, form, **kwargs):
        """The good stuff"""
        return "No action defined"

    def post(self, obj, **kwargs):
        """Handle posting"""
        form = self.get_form(obj)
        if form.validate():
            return self.action(obj, form, **kwargs)
        else:
            for key, value in form.errors.items():
                if not isinstance(value, str):
                    flash(value, category="danger")
                else:
                    msg = f"{key.title()}: {', '.join(value)}"
                    flash(msg, category="danger")
            id_key = {self.crud.id_key: obj.id}
            request.method = "GET"
            return self.tab.view(**id_key)


class EditCard(FormCard):
    """
    Card for editing a model
    """

    name = "edit"
    template = "crud/form.html"

    def get_form(self, obj):
        """Generates a form for the object"""
        return self.form(obj=obj) if self.form else forms.get_form(obj.__class__)(obj=obj)

    def action(self, obj, form, *args, **kwargs):
        """This action gets defined at the CRUD level"""
        return self.tab.crud.edit(obj=obj, form=form, *args, **kwargs)

    def bind_endpoints(self, crud, blueprint, tab):
        """
        Instead of posting to the card URL (standard), editcards POST to a different url
        /{model}/{id}/edit
        """
        self.url = f"/{crud.model_name}/<int:{crud.id_key}>/{self.tab.name}/{self.name}"
        get_endpoint = f"{crud.model_name}_edit_card"
        post_endpoint = f"{crud.model_name}_edit_form"
        self.endpoint = post_endpoint
        blueprint.add_url_rule(self.url, endpoint=get_endpoint, view_func=self.view, methods=["GET"])
        blueprint.add_url_rule(
            self.tab.url,
            endpoint=post_endpoint,
            view_func=self.view,
            methods=["POST"],
        )


class DeleteCard(Card):
    """Card for deleting a model"""

    name = "delete"
    template = "crud/delete.html"
    has_endpoint = True
    allow_post = True

    def post(self, obj, **kwargs):
        """Do the actual deletion"""
        delete.trigger_delete_obj_job(obj)
        flash(f"Deleted #{obj.id}")
        return redirect(request.referrer)


class DeletePlanCard(Card):
    """Card to show the plan for deleting a model"""

    name = "plan"
    template = "crud/delete_implications.html"

    def load(self, obj):
        """Get the strategy so that we can render it"""
        return dict(plan=delete.get_delete_plan(obj))


class MAAFJobsCard(Card):
    """Card for listing MAAF jobs related to an object"""

    name = "cloudjobs"
    template = "cloudjob/active_cloudjobs.html"
    has_endpoint = True

    def load(self, obj):
        cloudjobs = self._get_cloudjobs_updated_last_day(obj)
        return dict(cloudjobs=cloudjobs)

    def is_visible(self, obj, **kwargs):
        return len(self._get_cloudjobs_updated_last_day(obj)) > 0

    @staticmethod
    def _get_cloudjobs_updated_last_day(obj):
        model_name = obj.model_name
        one_day_ago = datetime.datetime.now() - datetime.timedelta(hours=24)
        cloudjob = (
            models.CloudJob.query.filter(models.CloudJob.updated_at >= one_day_ago)
            .filter(models.CloudJob.target_model == obj.model_name)
            .filter(cast(models.CloudJob.message_body[f"{model_name}_id"], Integer) == obj.id)
            .all()
        )

        return cloudjob


class JSONCard(Card):
    """Card for some JSON"""

    name = "json"
    key = None
    title = None
    template = "crud/json.html"

    def __init__(self, key, title=None, *args, **kwargs):
        self.name = key
        self.key = key or self.key
        self.title = title or self.title
        super().__init__(*args, **kwargs)

    def load(self, obj):
        return dict(data=getattr(obj, self.key))


class AttachmentCard(InfiniteScrollCard):
    title = "Attachments"
    row_template = "attachment/preview.html"

    def query(self, obj):
        return (
            models.Attachment.query.filter(models.Attachment.target_model_name == self.model.model_name)
            .filter(models.Attachment.target_model_id == obj.id)
            .distinct()
            .order_by(models.Attachment.updated_date.desc())
        )


class MarkdownCard(Card):
    """A big chunk of editable markdown"""

    name = "description"
    template = "markdown/card.html"
    title = "description"
    attribute = "description"
    has_endpoint = True
    allow_post = True

    def load(self, obj):
        value = self.get(obj)
        edit = request.args.get("edit")
        return dict(title=self.title, value=value, edit=edit)

    def get(self, obj):
        return getattr(obj, self.attribute)

    def set(self, obj, value):
        setattr(obj, self.attribute, value)
        if getattr(obj, "updated_maskhub_user_id", None):
            setattr(obj, "updated_maskhub_user_id", get_current_user().id)
        if getattr(obj, "updated_date", None):
            setattr(obj, "updated_date", datetime.datetime.now(tz=datetime.timezone.utc))
        models.db.session.add(obj)
        models.db.session.commit()

    def post(self, obj, **kwargs):
        """Do the actual deletion"""
        self.set(obj, request.form.get(f"markdown-{self.name}"))
        title = self.title or self.name
        return add_toast(self.render(obj), f"Updated {title.lower()}")
