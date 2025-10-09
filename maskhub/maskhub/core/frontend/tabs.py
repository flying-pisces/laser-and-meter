from flask import render_template, url_for
from maskhub import links
from maskhub import counting
from maskhub import models
from maskhub.core.frontend import cards, filters


class Tab(object):
    """Defines a tab"""

    name = None
    title = None
    template = None
    path = None
    icon = None
    cards = None
    endpoint = None
    allow_post = False

    def __init__(self, name=None, title=None, template=None, path=None, icon=None):
        """Initialize the tab"""
        self.name = name or self.name
        self.title = title or self.title
        self.path = f"/{self.name}" if self.path is None else self.path
        self.icon = icon or self.icon
        self.template = template or self.template

    def get_cards(self):
        """Override this to define the set of cards which will get issued"""
        return []

    def bind(self, crud, blueprint):
        """Bind the tab to an endpoint"""
        self.crud = crud
        self.model = crud.model
        model_name = filters.plural(self.model.model_name)
        self.url = f"/{model_name}/<{crud.id_key}>{self.path}"
        self.endpoint = (
            self.endpoint.format(self.model.model_name)
            if self.endpoint
            else f"{self.model.model_name}_{self.name}"
        )
        methods = ["GET", "POST"] if self.allow_post else ["GET"]
        blueprint.add_url_rule(
            self.url, endpoint=self.endpoint, view_func=self.view, methods=methods
        )
        self.endpoint = f"frontend.{self.endpoint}"

        self.cards = self.cards or {}
        for card in self.get_cards():
            if card.name in self.cards:
                raise NameError(
                    f"Duplicate card name in {self.model.model_name}/{self.name}: {card.name}"
                )
            self.cards[card.name] = card
            card.bind(crud, blueprint, self)

    def load(self, obj, **kwargs):
        """You shouldn't have to overload this"""
        return dict()

    def view(self, **kwargs):
        """The actual view which renders the template"""
        obj = self.crud.fetch_object(**kwargs)
        tab_globals = self.load(obj)
        return render_template(
            "crud/view.html",
            obj=obj,
            active_tab=self,
            crud=self.crud,
            tab_globals=tab_globals,
        )

    def get_url(self, obj_id, **kwargs):
        """Get a URL"""
        kwargs.update({self.crud.id_key: obj_id})
        return url_for(self.endpoint, **kwargs)

    def count(self, obj):
        """Override this to implement counting"""
        return None

    def is_visible(self, obj):
        """Override this to control visibility of the tab"""
        return True


class BasicTab(Tab):
    """A tab which just renders one template"""

    def get_cards(self):
        template = self.template or f"{self.model.model_name}/{self.name}.html"
        yield cards.Card(template)


class OverviewTab(Tab):
    """A generic tab which just renders overview.html"""

    name = "overview"
    title = "Overview"
    path = ""
    icon = "fas fa-home"
    endpoint = "{:}"
    templates = []

    def __init__(self, *args, **kwargs):
        """Constructor"""
        self.templates = kwargs.pop("templates", [])
        super().__init__(*args, **kwargs)

    def get_cards(self):
        """Can be used to render a basic set of templates"""
        for template in self.templates:
            yield cards.Card(template)


class SearchTab(Tab):
    """Just renders a single search"""

    show_count = True

    def __init__(self, target_model):
        self.name = target_model.model_name
        self.title = filters.desql(filters.plural(target_model.model_name.title(), 2))
        self.icon = links.icon_class(target_model)
        self.target_model_name = target_model.model_name
        self.template = "crud/search.html"
        super().__init__()

    def count(self, obj):
        """Renders a little count at the top of the tab"""
        return counting.tab_pill(obj, self.target_model_name)


class EditTab(Tab):
    """A tab for editing things"""

    name = "edit"
    title = "Edit"
    icon = "fas fa-edit"

    def __init__(self, name=None, title=None, template=None, path=None, icon=None, form=None):
        self.form = form
        super().__init__(name, title, template, path, icon)

    def get_cards(self):
        """Just one card"""
        yield cards.EditCard(form=self.form)


class DeleteTab(Tab):
    """A general purpose tab for deleting an object"""

    name = "delete"
    title = "Delete"
    icon = "fas fa-trash"
    template = "crud/delete.html"

    def get_cards(self):
        """Just one card"""
        yield cards.MAAFJobsCard()
        yield cards.DeletePlanCard()
        yield cards.DeleteCard()


class InfiniteScrollTab(Tab):
    """A tab which can do infinite scrolling"""

    target_model = None
    child_model = None  # TOOD: get rid of this
    row_template = None
    extra_data = None

    def __init__(self, target_model=None, extra_data=None, row_template=None):
        """Initialize"""
        self.target_model = self.target_model or target_model
        self.name = self.name or filters.plural(self.target_model.model_name)
        self.row_template = row_template or self.row_template
        self.title = self.title or filters.desql(
            filters.plural(self.target_model.model_name)
        )
        self.icon = self.icon or links.icon_class(self.target_model.model_name)
        self.extra_data = extra_data or self.extra_data
        super().__init__()

    def get_cards(self):
        """Just one card, an infinitescrollcard"""
        yield cards.InfiniteScrollCard(
            self.target_model,
            self.load_extra_data,
            self.apply_loading_strategies,
            self.row_template,
        )

    def apply_loading_strategies(self, query):
        """Overload this to apply loading strategies"""
        return query

    def load_extra_data(self, obj, rows):
        """Load extra data for rows"""
        return self.extra_data(obj, rows) if self.extra_data else dict()

    def count(self, obj):
        """Renders a little count at the top of the tab"""
        return counting.tab_pill(obj, self.target_model.model_name)


class AttachmentTab(InfiniteScrollTab):
    """A tab to attach things to the model - needed for attachments to work properly"""

    name = "attachments"
    title = "Attachments"
    icon = "fas fa-paperclip"

    def get_cards(self):
        yield cards.AttachmentCard(target_model=self.model, name=f"{self.model.model_name}_attachments_infinite_scroll")

    def count(self, obj):
        return (
            models.Attachment.query
            .filter(models.Attachment.target_model_name == self.model.model_name)
            .filter(models.Attachment.target_model_id == obj.id)
            .distinct()
            .count()
        )
