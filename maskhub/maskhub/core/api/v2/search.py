import re
from flask import render_template, request, redirect, url_for, flash
from markupsafe import Markup
import sqlalchemy
from maskhub import models
from maskhub.core.api.v2 import atlas
from maskhub import forms
from maskhub.core.search import pagination
from sqlalchemy.orm import lazyload

MODEL_MAP = dict(
    mask=models.Mask,
    project=models.Project,
    cell=models.Cell,
    device=models.Device,
    devicegroup=models.DeviceGroup,
    lot=models.Lot,
    wafer=models.Wafer,
    die=models.Die,
    run=models.Run,
    label=models.Label,
    measurement=models.Measurement,
    layermap=models.Layermap,
    user=models.MaskhubUser,
    heuristic=models.Heuristic,
    heuristic_result=models.HeuristicResult,
)

DEFAULT_ATTRIBUTES = dict(
    device=["id", "x", "y", "cell_id"],
    label=["text", "x", "y"],
    measurement=["id", "type", "format"],
    maskhubuser=["username", "name"],
    heartbeat=["timestamp"],
)


class SearchEngine(object):
    """A search engine collects multiple search specifications"""

    def __init__(self, app, bp):
        self.app = app
        app.search = self
        self.bp = bp
        app.add_template_global(self, "search")
        self.searches = {}

    def get(self, model_name):
        """Lookup the search engine for a particular model"""
        return self.searches.get(model_name)

    def add_model(self, model, preview_template=None):
        """Shorthand to create a search for a model"""
        search = Search(self.app, model=model, preview_template=preview_template)
        self.register_search(search)

    def add_search(self, search_class):
        """Shorthand to create a search for a model"""
        self.register_search(search_class(self.app))

    def register_search(self, search):
        """Register a search"""
        self.searches[search.model_name] = search
        search.bind(self.bp)

    def remove_key_url(self, model_name, args, remainder, key):
        """Helper function to remove a key from a dictionary"""
        args = {k: v for k, v in args.items() if k != key}
        endpoint = f"frontend.{model_name.lower()}_search"
        return url_for(endpoint, search=remainder, **args)

    def list_items(self, model_name, **kwargs):
        """List some items using a pre-existing search method"""
        search = self.searches[model_name]
        return search.list(**kwargs)


class Search(object):
    """Models search capability"""

    model = None
    template = "search/table.html"
    results_template = "search/results.html"
    live_template = "search/results_body.html"
    preview_template = "search/preview.html"
    extra_buttons = None
    include_new_link = True
    top = models.Project
    columns = None
    filter_target = None
    delete = False
    order_column = "id"
    order_descending = True
    needs_distinct = False
    live_update = False
    dependencies = []
    defaults = {}

    def __init__(self, app, model=None, preview_template=None):
        self.app = app

        # Optional args
        if model:
            self.model = model

        if preview_template:
            self.preview_template = preview_template

        self.model_name = atlas.model_to_name(self.model)
        self.endpoint = f"{self.model_name}_search"
        self.endpoint_live = f"{self.model_name}_search_live"

        # If no filter target is specified, use the model
        if self.filter_target is None:
            self.filter_target = self.model

        if self.columns is None:
            self.columns, self.needs_distinct = atlas.join_path(self.top, self.model)

    def bind(self, bp):
        """Bind to an endpoint"""
        bp.add_url_rule(
            f"/{self.model_name}s/", self.endpoint, self.view, methods=["GET", "POST"]
        )

        if self.live_update:
            bp.add_url_rule(
                f"/{self.model_name}s/live",
                self.endpoint_live,
                self.view_live,
                methods=["GET", "POST"],
            )

    def load_extra_data(self, items):
        """Loads any additional data that is needed for the view"""
        return {}

    def apply_extra_joins(self, query):
        """Applies any missing joins that are not caught by atlas"""
        return query

    def query(self, args, remainder, id_only=False):
        """Get the query - can be overloaded"""
        # Generate the basic query
        query = models.db.session.query(*self.columns)

        # This is probably over-strict, backwards compatibility for the API
        query = query.options(lazyload("*"))

        if self.top is not None:
            filters, needs_distinct = atlas.join_filters(self.top, self.model)
            self.needs_distinct |= needs_distinct
            for f in filters:
                query = query.filter(f)

        # Case where we are only loading IDs. TODO: Is this ever used?
        if id_only:
            loader = sqlalchemy.orm.Load(self.model).load_only(self.model.id)
            query = query.options(loader)

        # Apply any extra joins that are missing
        query = self.apply_extra_joins(query)

        # Load dependencies if applicable
        query = self.add_dependency_loaders(query)

        # Apply the free-form filter
        if remainder:
            query = self.filter(query, remainder)

        # Apply any key:value filters
        filters = [self.match(k, v) for k, v in args.items() if v is not None]
        for f in filters:
            if f is not None:
                query = query.filter(f)
                query = self.ensure_joins(query, f)

        # If needed, return distinct rows
        if self.needs_distinct:
            query = query.distinct()

        # Order by the column chosen
        order = getattr(self.model, self.order_column)
        if self.order_descending:
            order = order.desc()
        query = query.order_by(order)

        # Separate successful and unsuccessful criteria
        temp = list(zip(args.items(), filters))
        matched_args = dict(kv for kv, f in temp if f is not None)
        unmatched_args = dict(kv for kv, f in temp if f is None)
        return query, matched_args, unmatched_args

    def add_dependency_loaders(self, query):
        """Loads dependencies that are used in preview.html"""
        for dependency_chain in self.dependencies:
            loader = sqlalchemy.orm.Load(self.model)
            for dependency in dependency_chain:
                loader = loader.selectinload(dependency)
            query = query.options(loader)
        return query

    def match(self, key, value):
        """Match against ID, then name, then property, where appropriate"""
        if key in MODEL_MAP:
            model = MODEL_MAP[key]
            try:
                return model.id == int(value)
            except ValueError:
                return model.name.ilike(f"%{value}%")

        # parse out the JSONB field name (if any)
        if "[" in key:
            regex_pattern = r"\[(.+?)]"
            field = re.search(regex_pattern, key).group(1)
            column_name = re.sub(regex_pattern, "", key)
            if field.startswith("("):
                json_path_pattern = r"'([^,]+?)'"
                field = tuple(re.findall(json_path_pattern, field))
        else:
            field = None
            column_name = key

        if column_name in self.filter_target.__table__.columns.keys():
            return self.match_column(self.filter_target, column_name, field, value)
        elif column_name.split("_")[0] in MODEL_MAP:
            # TODO: after upgrading to python 3.8 use named expression
            model_name = column_name.split("_")[0]
            model = MODEL_MAP[model_name]
            column_name = column_name.replace(model_name + "_", "")
            return self.match_column(model, column_name, field, value)
        else:
            return None

    @staticmethod
    def match_column(model, column_name, field, value):
        column = model.__table__.columns[column_name]
        # create the filter expression based on column type
        if column.type == sqlalchemy.String:
            if isinstance(value, list):
                return sqlalchemy.or_(*[column.like(str(v)) for v in value])
            else:
                return column.like(str(value))
        elif isinstance(column.type, sqlalchemy.Boolean):
            return column == bool(int(value))
        elif (
            isinstance(column.type, sqlalchemy.sql.type_api.Variant)
            and field
            and isinstance(column.type.impl, sqlalchemy.dialects.postgresql.json.JSONB)
        ):
            if isinstance(value, list):
                return column[field].astext.in_(value)
            else:
                return column[field].astext == value
        else:
            if isinstance(value, list):
                return column.in_(value)
            else:
                return column == sqlalchemy.cast(value, column.type)

    def ensure_joins(self, query, expression):
        """Apply the necessary joins"""
        table = None
        if isinstance(expression.left, sqlalchemy.Column):
            table = expression.left.table.name
        elif isinstance(
            expression.left, sqlalchemy.sql.elements.BinaryExpression
        ) and isinstance(expression.left.left, sqlalchemy.Column):
            table = expression.left.left.table.name
        if table in MODEL_MAP:
            model = MODEL_MAP[table]

            filters, needs_distinct = atlas.join_filters(model, self.model)
            self.needs_distinct |= needs_distinct
            for f in filters:
                query = query.filter(f)
        return query

    def space_separated(self, target, remainder):
        """Parses a bunch of space-separated thing into an AND condition"""
        parts = remainder.split(" ")
        parts = [p for p in parts if p]
        conditions = []
        for part in parts:
            if part.startswith("!"):
                condition = target.ilike(f"%{part[1:]}%")
                condition = models.db.not_(condition)
            else:
                condition = target.ilike(f"%{part}%")
            conditions.append(condition)
        return models.db.and_(*conditions)

    def filter(self, query, remainder):
        """Apply the default filter"""
        try:
            return query.filter(self.filter_target.id == int(remainder))
        except ValueError:
            return query.filter(
                self.space_separated(self.filter_target.name, remainder)
            )

    def view(self, **kwargs):
        """Get the view for this model search"""
        # Parse out the search string and the URL args
        args = dict(request.args)
        args.pop("page", None)
        data = dict(request.form) if request.method == "POST" else args
        search = data.pop("search", "")
        args.pop("search", None)
        regex_pattern = r"(\w+(?:\[.+?])?):(\"[^\"]+\"|[\w,.]+)"
        args.update(re.findall(regex_pattern, search))
        remainder = re.sub(regex_pattern, "", search).strip()

        # remove optional double quotes
        args = {k: v.replace('"', "") for (k, v) in args.items()}

        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in args.items()}

        # Generate the query
        try:
            query, args, unmatched_args = self.query(args, remainder)
        except ValueError as ex:
            flash(f"Oops! {ex}", "error")
            query, args, unmatched_args = self.query({}, remainder)

        if unmatched_args:
            s = " ".join(f"{k}:{v}" for k, v in unmatched_args.items())
            remainder = f"{remainder} {s}".strip()
        sql = query.statement.compile(
            dialect=sqlalchemy.dialects.postgresql.dialect(),
            compile_kwargs={"literal_binds": True},
        )

        # If the user POSTed, we redirect to strip out the k:v pairs
        if request.method == "POST":
            # convert comma separated args back
            args = {
                k: ",".join(v) if isinstance(v, list) else v for (k, v) in args.items()
            }
            url = url_for("frontend." + self.endpoint, search=remainder, **args)
            return redirect(url)

        # Swap in a different template if we are serving updates for HTMX
        results_template = self.results_template
        if kwargs.get("live_update") is True:
            results_template = self.live_template

        # Paginate the results
        paginated_results = pagination.paginate(query)

        # Load in any extra data that might be required
        kwargs.update(self.load_extra_data(paginated_results.items))

        return render_template(
            results_template,
            table_template=self.template,
            preview_template=self.preview_template,
            model=self.model,
            model_name=self.model_name,
            results=paginated_results,
            remainder=remainder,
            args=args,
            unmatched_args=unmatched_args,
            search_context=self,
            sql=sql,
            columns=self.columns,
            column_headings=True,
            form=forms.SearchForm(data=dict(search=remainder)),
            request_args=args,
            **kwargs,
        )

    def view_live(self, **kwargs):
        """Renders the same as self.view, but without boilerplate"""
        return self.view(live_update=True, **kwargs)

    def list(self, **kwargs):
        """Get the view for this model search"""
        # Parse out the search string and the URL args
        args = dict()
        data = dict(request.form) if request.method == "POST" else args
        args.update(kwargs)
        search = data.pop("search", "")
        args.pop("search", None)
        args.update(re.findall(r"(\w+):(\w+)", search))
        remainder = re.sub(r"\w+:\w+", "", search).strip()
        obj = kwargs.pop("obj") if "obj" in kwargs else None
        results_per_page = args.pop("results_per_page", 10)
        column_headings = kwargs.pop("column_headings", True)

        # Generate the query
        query, args, unmatched_args = self.query(args, remainder)
        if unmatched_args:
            s = " ".join(f"{k}:{v}" for k, v in unmatched_args.items())
            remainder = f"{remainder} {s}".strip()

        # Paginated results
        paginated_results = pagination.paginate(query, results_per_page)

        # Extra data
        extra_data = self.load_extra_data(paginated_results.items)

        # If the user POSTed, we redirect to strip out the k:v pairs
        return Markup(
            render_template(
                "search/list.html",
                table_template=self.template,
                preview_template=self.preview_template,
                model=self.model,
                search_context=self,
                model_name=self.model_name,
                results=paginated_results,
                obj=obj,
                args=args,
                columns=self.columns,
                column_headings=column_headings,
                inline=True,
                **extra_data,
            ),
        )

    def search_url(self, **kwargs):
        """Generate the URL for a new search"""
        return url_for("frontend." + self.endpoint, **kwargs)

    def all_link_url(self, obj):
        """Helper function to remove a key from a dictionary"""
        k = atlas.instance_to_name(obj) + "_id"
        return self.search_url(**{k: obj.id})

    def drilldown_link(self, obj, args, class_name, key, value):
        """Generates a drilldown link"""
        a = dict(**args)
        a.update({key: value})
        url = self.search_url(**a)
        return Markup(
            render_template(
                "search/drilldown.html", url=url, class_name=class_name, value=value
            )
        )
