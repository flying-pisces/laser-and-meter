from flask import current_app, render_template, request
from maskhub import models
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.core.htmx_toast import add_toast
from maskhub.entities.test_request.configuration import get_test_request_status_enum
from maskhub.entities.test_request.enums import TestRequestStatus


SEARCH_ENDPOINT_PREFIX = "frontend."
SEARCH_ENDPOINT_SUFFIX = "_search"


class Blueprints(ModelBlueprints):
    def init(bp):
        """Create user-related stuff"""
        bp.app.add_template_global(roles, "roles")
        bp.app.add_template_global(model_is_pinned_to_sidebar, "model_is_pinned_to_sidebar")
        bp.app.add_template_global(all_models_are_pinned, "all_models_are_pinned")
        bp.app.add_template_global(get_search_url_for_model_name, "get_search_url_for_model_name")
        bp.app.add_template_global(get_db_models_with_search_support, "get_db_models_with_search_support")
        bp.add_crud_class(MaskhubUserCrud)
        bp.add_url_rule(
            "/sidebar",
            endpoint="sidebar",
            view_func=sidebar,
            methods=["POST"],
        )


def sidebar():
    """Handles editing of the pinned models in the sidebar and expanding/collapsing"""
    user = get_current_user()
    model = request.args.get("model")
    if user and model:
        pins = user.pinned_models.split(",")
        pins = (i.strip() for i in pins)
        pins = set(i for i in pins if i)
        exists = model in pins
        pins = pins - set([model]) if exists else pins | set([model])
        user.pinned_models = ",".join(sorted(pins))
        models.db.session.add(user)
        models.db.session.commit()
        response = render_template("sidebar.html", changed=model)
        return add_toast(
            response,
            f"Removed {model} from sidebar" if exists else f"Pinned {model} to sidebar",
        )
    elif "set_sidebar_preference" in request.args and user:
        user.sidebar_preference = request.args.get("set_sidebar_preference")
        models.db.session.add(user)
        models.db.session.commit()
        response = render_template("sidebar.html")
        return add_toast(response, f"Set sidebar to {user.sidebar_preference}")
    else:
        return None


def model_is_pinned_to_sidebar(model_name):
    """
    Check if model is should be pinned to the sidebar.
    Yes I know it is a bit ugly to expose this as a template global but I think this
    is preferable to opening the floodgates of rich SQLAlchemy models!
    # TODO: might wanna just give structured data to render_template()
    """
    user = get_current_user()
    return model_name in user.pinned_models.split(",") if user else False


def all_models_are_pinned(model_names):
    """
    TODO: might wanna just give structured data to render_template()
    Instead of polluting global namespace
    """
    return all(model_is_pinned_to_sidebar(m) for m in model_names)


def get_search_url_for_model_name(model_name: str) -> str:
    return f"{SEARCH_ENDPOINT_PREFIX}{model_name}{SEARCH_ENDPOINT_SUFFIX}"


def get_db_models_with_search_support() -> set[str]:
    maskhub_db_models = set(models.LOOKUP.keys())

    valid_search_models = []
    for rule in current_app.url_map.iter_rules():
        endpoint = rule.endpoint
        if endpoint and endpoint.startswith(SEARCH_ENDPOINT_PREFIX) and endpoint.endswith(SEARCH_ENDPOINT_SUFFIX):
            model_name = endpoint.split(SEARCH_ENDPOINT_PREFIX)[-1].split(SEARCH_ENDPOINT_SUFFIX)[0]
            valid_search_models.append(model_name)

    return maskhub_db_models & set(valid_search_models)


class MaskhubUserCrud(crud.Crud):
    model = models.MaskhubUser
    downloadable = False

    def get_tabs(self):
        """Get the cards"""
        yield tabs.OverviewTab(templates=["maskhub_user/actions.html"])
        yield tabs.InfiniteScrollTab(models.Project, row_template="search/preview.html")
        yield tabs.InfiniteScrollTab(models.SubassemblyRequest, row_template="subassembly_request/preview.html")
        yield SubmittedTestRequestsInfiniteScrollTab()
        yield TestContactTestRequestsInfiniteScrollTab()


class SubmittedTestRequestsInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "Submitted Test Requests"
    name = "submitted_test_requests"
    endpoint = "submitted_test_requests_infinite_scroll_tab"
    target_model = models.TestRequest

    def count(self, maskhub_user: models.MaskhubUser):
        return _get_test_requests_query_by_user_role(maskhub_user, "requestor").count()

    def get_cards(self):
        yield SubmittedTestRequestsInfiniteScrollCard(
            target_model=self.target_model, extra_data=get_test_request_status_enum, row_template="test_request/preview.html"
        )


class SubmittedTestRequestsInfiniteScrollCard(cards.InfiniteScrollCard):
    target_model = models.TestRequest
    row_template = "test_request/preview.html"
    title = "Submitted Test Requests"

    def query(self, maskhub_user: models.MaskhubUser):
        return _get_test_requests_query_by_user_role(maskhub_user, "requestor")


class TestContactTestRequestsInfiniteScrollTab(tabs.InfiniteScrollTab):
    title = "Test Contact Test Requests"
    name = "test_contact_test_requests"
    endpoint = "test_contact_test_requests_infinite_scroll_tab"
    target_model = models.TestRequest

    def count(self, maskhub_user: models.MaskhubUser):
        return _get_test_requests_query_by_user_role(maskhub_user, "test_contact").count()

    def get_cards(self):
        yield TestContactTestRequestsInfiniteScrollCard(
            target_model=self.target_model, extra_data=get_test_request_status_enum, row_template="test_request/preview.html"
        )


class TestContactTestRequestsInfiniteScrollCard(cards.InfiniteScrollCard):
    target_model = models.TestRequest
    row_template = "test_request/preview.html"
    title = "Test Contact Test Requests"

    def query(self, maskhub_user: models.MaskhubUser):
        return _get_test_requests_query_by_user_role(maskhub_user, "test_contact")


def _get_test_requests_query_by_user_role(maskhub_user: models.MaskhubUser, role: str):
    if role == "requestor":
        return (
            models.TestRequest.query.join(models.MaskhubUser, models.TestRequest.requestor_id == maskhub_user.id)
            .filter(models.TestRequest.status.not_in([TestRequestStatus.archived.name, TestRequestStatus.completed.name]))
            .order_by(models.TestRequest.updated.desc())
            .distinct()
        )
    elif role == "test_contact":
        return (
            models.TestRequest.query.join(models.MaskhubUser, models.TestRequest.test_contact_id == maskhub_user.id)
            .filter(models.TestRequest.status.not_in([TestRequestStatus.archived.name, TestRequestStatus.completed.name]))
            .order_by(models.TestRequest.updated.desc())
            .distinct()
        )
