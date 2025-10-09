"""
Implements the search features in Maskhub. Defines two models:

    Search:       Inherit from search to configure search for a specific database model
    SearchEngine: Just keeps track of all the model-specific searches

TODO: sorting won't work if the default sort order needs a join
"""

import re

import sqlalchemy
from flask import render_template, url_for, request
from lark import LarkError
from markupsafe import Markup

from maskhub import joins, models
from maskhub.core.search import grammar, constructor, pagination


def get_raw_sql(query):
    """Get the raw SQL - useful for debugging"""
    dialect = sqlalchemy.dialects.postgresql.dialect()
    args = {"literal_binds": True}
    return str(query.statement.compile(dialect=dialect, compile_kwargs=args))


class Search(object):
    """Models search capability for a specific SQLA model"""

    model = None  # The SQLA model which is searched
    preview_template = "search/preview.html"  # The template used to render a row
    table_template = None  # If None, make a card based on preview_template for each row
    include_new_link = True  # Whether to include a link to create a new object
    order_by = None  # The default column to order by
    live_update = False  # Enables live update with HTMX
    default_filters = {}  # Filters on these fields when an anonymous query is given
    default = ""  # TODO: This is a sticking plaster...
    placeholder = "Enter search terms"  # Placeholder text
    extra_buttons = None  # Template to render extra buttons at the top of the search
    suggested_searches = {}  # Suggested search titles and the associated query string
    per_page = None  # Number of items per page - None will read from config file

    def __init__(self):
        """Constructor"""
        self.model_name = self.model.model_name
        self.endpoint = f"{self.model_name}_search"
        if self.order_by:
            model, column, desc = self.order_by
            assert model == self.model, "Sorting by related tables is not implemented"
            self.order_by = constructor.get_model_attribute(model, column)
            self.distinct_col = constructor.get_model_attribute(model, column)
            self.order_by = self.order_by.desc() if desc else self.order_by
        else:
            self.order_by = self.model.id.desc()
            self.distinct_col = self.model.id

    def parse_options(self, inline, **kwargs):
        """Parses options for a search, including the search string and any k:v pairs"""
        s = kwargs.pop("search", self.default)
        kwargs.pop("page", 1)
        action = self.parse_action(kwargs.get("action", None))
        filters, order_by = constructor.parse_search_query(s)
        for key, value in kwargs.items():
            if key != "action":
                path = grammar.parse(f"{key}=none")[0][0].path
                value = value if inline else constructor.parse_url_value(value)
                if not value:
                    f = grammar.Filter(path, "=", value, False)
                else:
                    f = grammar.Filter(path, ":", value, False)
                filters.append(f)
        return dict(
            filters=filters,
            order_by=order_by,
            search_string=s,
            action=action,
            kwargs=kwargs,
        )

    def parse_action(self, action_string):
        """Parse a parametrized action which will be applied to search results"""
        match = re.match(r"(.*)\((.*)\)", action_string or "")
        if match:
            name, obj_id = match.groups()
            action = self.actions.get(name, None)
            return action(dict(obj_id=obj_id)) if action else None

    def apply_loading_strategies(self, query):
        """Overload this method to apply any custom loading strategies"""
        return query

    def load_extra_data(self, items):
        """Overload this method to load extra data required for the search view"""
        return dict()

    def query_with_metadata(self, options, obj=None):
        """Constructs the SQL query for the search"""
        if obj:
            f = grammar.Filter([[obj.model_name, "id"], []], "=", obj.id, False)
            options["filters"].append(f)
        query = self.model.query
        query = self.apply_joins(query, options["filters"], options["order_by"])
        query = self.apply_filters(query, options["filters"])
        query = self.apply_order_by(query, options["order_by"])
        query = self.apply_loading_strategies(query)
        search_url = url_for("frontend." + self.endpoint, **options["kwargs"])
        return dict(query=query, search_url=search_url, **options)

    def apply_joins(self, query, filters, order_by):
        """Applies necessary joins to a query"""
        seen = set((self.model,))
        for filt in filters + order_by:
            f = constructor.get_target_field(filt, self.model, self.default_filters, False)
            if not isinstance(f, property) and f.class_ not in seen:
                path = joins.path(self.model, f.class_)
                for model in path:
                    query = query.join(model) if model not in seen else query
                    seen.add(model)

        # If we used a many-to-many or one-to-many relation, we need DISTINCT
        need_distinct = {"MANYTOMANY", "ONETOMANY"}
        for m in seen:
            if hasattr(m, "property") and m.property.direction.name in need_distinct:
                query = query.distinct(self.distinct_col)
                break

        return query

    def apply_filters(self, query, filters):
        """Apply all necessary filters to a query"""
        for filt in filters:
            cond = constructor.get_condition(filt, self.model, self.default_filters)
            query = query.filter(cond)
        return query

    def apply_order_by(self, query, order_by):
        """Apply any ordering"""
        for term in order_by:
            field = constructor.get_target_field(term, self.model, self.default_filters)
            target = field if term.order == "increasing" else field.desc()
            query = query.order_by(target)
        query = query.order_by(self.order_by)
        return query

    def count(self, **kwargs):
        """Count the number of objects"""
        try:
            args = kwargs if kwargs else request.args
            options = self.parse_options(False, **args)
            query_with_metadata = self.query_with_metadata(options, obj=None)
            query = query_with_metadata["query"]
            count_q = query.with_entities(self.model.id).distinct().order_by(None).count()
            return "{:,.0f}".format(count_q)
        except (LarkError, constructor.QueryError, joins.JoinError) as e:
            return str(e)

    def view(self, inline=False, obj=None, **kwargs):
        """Main view for this model search"""
        results_template = self.get_results_template(inline)

        try:
            args = kwargs if kwargs else request.args
            options = self.parse_options(inline, **args)
            query_with_metadata = self.query_with_metadata(options, obj)
            query = query_with_metadata["query"]
            results = self.with_pagination(query)
            extra_data = self.load_extra_data(results.items)
            legacy_args = {k.replace(".", "_"): v for k, v in query_with_metadata["kwargs"].items()}

            # TODO: hack
            if query_with_metadata["search_string"] == self.default:
                query_with_metadata["search_string"] = ""

            return render_template(
                results_template,
                search_context=self,
                results=results,
                sql=get_raw_sql(query_with_metadata["query"]),
                inline=inline,
                obj=obj,
                live_update=self.live_update,
                legacy_args=legacy_args,
                **query_with_metadata,
                **extra_data,
            )
        except (LarkError, constructor.QueryError, joins.JoinError, sqlalchemy.exc.DataError) as e:
            if isinstance(e, sqlalchemy.exc.DataError):
                models.db.session.rollback()
            args = kwargs if kwargs else request.args
            s = args.get("search", "")
            return render_template(
                results_template,
                search_context=self,
                error=e,
                search_string=s,
                legacy_args={},
                kwargs={},
            )

    def with_pagination(self, query):
        return pagination.paginate(query, results_per_page=self.per_page)

    def get_results_template(self, inline=False):
        """Partial render for HTMX"""
        page_template = "search/inline.html" if inline else "search/results.html"
        is_hx_request = request.headers.get("Hx-Request")
        return "search/body.html" if is_hx_request else page_template

    def search_url(self, **kwargs):
        """Generate the URL for a new search"""
        return url_for("frontend." + self.endpoint, **kwargs)

    def count_url(self, **kwargs):
        """Generate the URL for a new search"""
        return url_for(f"frontend.{self.endpoint}_count", **kwargs)

    def all_link_url(self, obj):
        """Helper function to link to the full-featured search"""
        k = obj.model_name + ".id"
        return self.search_url(**{k: obj.id})

    def drilldown_link(self, obj, args, class_name, key, value):
        """Generates a drilldown link"""
        a = dict(**args)
        a.update({key: value})
        url = self.search_url(**a)
        return Markup(
            render_template(
                "search/drilldown.html",
                url=url,
                class_name=class_name,
                value=value,
            )
        )

    def list(self, obj=None, **kwargs):
        """Get the view for this model search"""
        return Markup(self.view(inline=True, obj=obj, **kwargs))

    def bind(self, bp):
        """Bind to endpoint(s)"""
        bp.add_url_rule(f"/{self.model_name}/search", self.endpoint, self.view)
        bp.add_url_rule(f"/{self.model_name}/search/count", f"{self.endpoint}_count", self.count)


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

    def add_search(self, search_class):
        """Shorthand to create a search for a model"""
        search = search_class()
        self.searches[search.model_name] = search
        search.bind(self.bp)

    def list_items(self, model_name, **kwargs):
        """List some items using a pre-existing search method"""
        return self.searches[model_name].list(**kwargs)
