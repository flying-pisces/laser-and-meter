from maskhub import models
from maskhub.core.frontend.filters import plural
from sqlalchemy import event
from bs4 import BeautifulSoup


IGNORE_SEARCH = [
    models.StandardTestStatusChange,
    models.SubassemblyTestRequestStatusChange,
    models.SubassemblyDefinitionStandardTestStatusChange,
    models.ValidationLotStatusChange,
]


def execute_search(app, model_search, model, **kwargs):
    """Executes a search"""
    # TODO: hide this somewhere else
    app.queries = []

    # Fetch the page
    html_doc = model_search.view(**kwargs)

    # Check that the page rendered
    soup = BeautifulSoup(html_doc, "html.parser")
    title = soup.find_all("h5")[0].text.strip().lower().replace(" ", "")
    assert plural(model.model_name).lower() in title

    # Check that lazy loading did not get out of control
    queries = "\n\n".join(app.queries)
    msg = f"Search for {model.model_name} did not issue any SQL queries."
    assert len(app.queries) > 0, msg
    msg = f"Search for {model.model_name} is issuing too many ({len(app.queries)}) SQL queries. \
SQLAlchemy lazy loading is probably the culprit. \
Here are the queries:\n\n {queries}"
    assert len(app.queries) < app.config["SEARCH_RESULTS_PER_PAGE"], msg


def test_search(app, aclient, jwt_user):
    """Check that we can make expected searches and nothing fails"""

    # Hook up an event listener to count SQL queries
    @event.listens_for(models.db.engine, "before_cursor_execute")
    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        app.queries.append(statement)

    for model, model_search in app.search.searches.items():
        model = models.lookup(model)
        if model not in IGNORE_SEARCH:
            execute_search(app, model_search, model)
            execute_search(app, model_search, model, search="test")
            execute_search(app, model_search, model, search="1")
            execute_search(app, model_search, model, search="sort:id+")
            execute_search(app, model_search, model, search="sort:id-")
            if hasattr(model, "timestamp"):
                execute_search(app, model_search, model, search="sort:timestamp+")
