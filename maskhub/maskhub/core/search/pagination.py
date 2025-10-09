from flask import current_app, request
from flask_sqlalchemy.pagination import QueryPagination


class ModdedQueryPagination(QueryPagination):
    """Prevent QueryPagination from issuing COUNT"""

    def __init__(self, *args, **kwargs):
        self.total = kwargs.get("total", 0)
        return super().__init__(*args, **kwargs)

    def _query_count(self):
        return self.total


def optimised_pagination(query, per_page, page):
    """A more efficient pagination for SQLAlchemy
    Fetch one item before offset (to know if there's a previous page)
    Fetch one item after limit (to know if there's a next page)
    The trade-off is that the total items are not available, but if you don't
    need them there's no need for an extra COUNT query
    # TODO: put this in a module
    """
    offset_start = (page - 1) * per_page

    query_offset = max(offset_start - 1, 0)
    optimistic_items = query.limit(per_page + 1).offset(query_offset).all()
    if page == 1:
        if len(optimistic_items) == per_page + 1:
            # On first page, there's no optimistic item for previous page
            items = optimistic_items[:-1]
        else:
            # The number of items on the first page is fewer than per_page
            items = optimistic_items
    elif len(optimistic_items) == per_page + 2:
        # We fetched an extra item on both ends
        items = optimistic_items[1:-1]
    else:
        # An extra item only on the head
        # This is the last page
        items = optimistic_items[1:]
    # This total is at least the number of items for the query, could be more
    total = offset_start + len(optimistic_items)
    return ModdedQueryPagination(query=query, page=page, per_page=per_page, max_per_page=per_page, total=total, items=items)


def paginate(query, results_per_page=None):
    """Paginate the query"""
    if results_per_page is None:
        results_per_page = current_app.config["SEARCH_RESULTS_PER_PAGE"]
    page = int(request.args.get("page", 1))
    return optimised_pagination(query, per_page=results_per_page, page=page)
