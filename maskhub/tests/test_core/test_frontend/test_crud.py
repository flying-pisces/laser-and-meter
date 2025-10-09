"""
These tests systematically check that CRUD functions work as intended, via the frontend.
So for each model in `models.py`, it will:
    - Browse through the frontend to the `overview`, `new`, `edit`, and `delete` pages
    - Post into the `edit`, `new` and `delete` pages
    - Check that each action has the intended effect
"""

import re
from flask import current_app
from bs4 import BeautifulSoup
from maskhub import models
from maskhub.entities.subassembly_request.enums import Systems
from maskhub.entities.validation_lot.enums import WaferTypes

EDITS = {
    models.Device: dict(attribute="x", value=1337),
    models.Heartbeat: dict(attribute="status", value="edited"),
    models.Heuristic: dict(attribute="criteria", value="edited"),
    models.TestRequest: dict(
        attribute="description",
        value="Test objective for populated request",
        form_attr="overview-description",
    ),
    models.FiberArrayUnit: dict(attribute="fau_model", value="edited"),
    models.FauPart: dict(attribute="serial_number", value="edited"),
    models.Fiber: dict(attribute="connector_index", value="edited"),
    models.SubassemblyDefinition: dict(attribute="purpose", value=Systems.psi_fau.value),
    models.SubassemblyRequest: dict(attribute="system", value=Systems.gen_0_alpha.value),
    models.SubassemblyTestRequest: dict(attribute="test_objective", value="edited"),
    models.ValidationLot: dict(attribute="wafer_type", value=WaferTypes.full_flow.value),
}

IGNORE_UPDATE = set(
    [
        # These ones don't have an edit tab
        models.CloudJob,
        models.Analysis,
        models.HeuristicResult,
        models.Label,
        models.MaskhubUser,
        models.Subassembly,
        models.TestMethod,
        models.Measurement,
        models.Spec,
        models.SpecLimit,
        models.SpecLimitResult,
        # These ones should be editable but something annoying happens with timezones
        models.MetrologyRequest,
        models.MetrologyStation,
        models.MetrologyStep,
        # Unique models but should be looked at closer - attachments is special and its crud is tested elsewhere
        models.Subdie,
        models.Attachment,
        models.Chip,
        # The form gets submitted without an action via JS
        models.Testsite,
        models.WaferReceiveRequest,
    ]
)

IGNORE_CREATE = IGNORE_UPDATE | set([models.TestRequest, models.Measurement])

# Involves dealing with additional constraints
CREATE_SPECIAL_CASE = {
    models.Testsite: {
        "die_size_x": 10,
        "die_size_y": 10,
        "die_offset_x": 10,
        "die_offset_y": 10,
        "wafer_dies": '[{"x": 0, "y": 1, "mes_id": 1}]',
    },
    models.Measurement: {"idempotency_hash": "aaa"},
    models.Fiber: {"channel": 2},
    models.Heuristic: {"criteria": {"type": "Spectrum"}},
    models.ValidationLot: {
        "wafer_type": WaferTypes.full_flow.value,
        "expected_number_of_wafers": 5,
        "estimated_arrival_date": "2025-06-03",
    },
    models.SpecLimit: {"analysis_function": "get_die_optical_power_by_io_counts", "bin_limits": "[100, 200]"},
    models.SubassemblyDefinition: {
        "subdie_id-0-quantity": 1,
        "reference_subassembly_definition_id-0-quantity": 1,
        "fiber_array_unit_id-0-quantity": 1,
    },
}

POST_CREATE_CONFIRMATION = {models.Project: {"approved": "yes"}}


def test_create(app, aclient, populated, jwt_user, mocker):
    """
    Simulates browsing to the "new" page, entering some data, and submitting the form.
    Applies this to every model with CRUD.
    """
    for model in _get_models_to_test(IGNORE_CREATE):
        print(f"Creating {model.model_name}")
        page = _get_page(aclient, model, "new", 1)
        _create_object_by_cloning(aclient, page, model, 1)


def test_update(app, aclient, populated, jwt_user, mocker):
    """
    Simulates browsing to the object overview page, clicking the "edit" tab, and then changing the name
    Applies this to every model with CRUD.
    """
    for model in _get_models_to_test(IGNORE_UPDATE):
        print(f"Editing {model.model_name}")
        page = _get_page(aclient, model, "overview", 1)
        _edit_object_from_overview_page(aclient, page, model, 1)


def _create_object_by_cloning(aclient, page, model, _id):
    """Create a new object by cloning an existing one"""
    count = model.query.count()
    form = page.find_all("form")[0]
    obj = model.query.get(_id)
    data = _mock_data_for_create(form, obj, CREATE_SPECIAL_CASE.get(model, {}))
    crud = current_app.frontend.get_crud(model.model_name)
    url = form.get("action") or crud.url("new", _id)
    response = aclient.post(url, data=data)
    if response.status_code == 302:  # Handle redirects
        response = aclient.get(response.headers["Location"])

    # Some models require a confirmation step after creation
    if model in POST_CREATE_CONFIRMATION:
        response = _create_confirm(aclient, response, model, data, url)

    page = BeautifulSoup(response.data, "html.parser")
    assert response.status_code == 200
    assert model.query.count() == count + 1
    print("  Created OK")


def _create_confirm(aclient, response, model, data, url):
    """Used for a few models which need post-creation confirmation"""
    page = BeautifulSoup(response.data, "html.parser")
    csrfs = page.find_all("input", {"name": "csrf_token"})
    data["csrf_token"] = next(i for i in csrfs)["value"]
    data.update(**POST_CREATE_CONFIRMATION.get(model))
    response = aclient.post(url, data=data)
    if response.status_code == 302:  # Handle redirects
        response = aclient.get(response.headers["Location"])
    return response


def _mock_value_input(elem, obj):
    """Get a mock value for an <input>"""
    name = elem["name"]
    if elem.get("value"):
        return elem["value"]  # There was a pre-set value
    elif elem.get("type") == "checkbox":
        return False  # It was a checkbox
    elif elem.get("type") == "submit":
        return None  # Ignore submits
    elif elem.get("type") == "file":
        return None  # Ignore files
    else:
        if elem.get("type") == "number":
            return getattr(obj, name) if hasattr(obj, name) else 1
        elif val := getattr(obj, name, None):
            if isinstance(val, str):
                return val + "_unique"
        else:
            return None


def _mock_value_textarea(elem, obj):
    """Get a mock value for a textarea"""
    if elem.text.strip():
        return elem.text.strip()
    elif elem.has_attr("required"):
        return "dummy"
    else:
        return ""


def _mock_value_select(elem, obj):
    """Get a mock value for a textarea"""
    if hasattr(obj, elem["name"]):
        return getattr(obj, elem["name"])

    # Select either the first or the default entry
    value = None
    for option in elem.find_all("option"):
        if value is None:
            value = option["value"]
        if option.get("selected"):
            value = option["value"]
    return value


def _mock_data_for_create(form, obj, special_cases):
    """Creates data to post"""
    ignore = set(["submit"])
    methods = {
        "input": _mock_value_input,
        "textarea": _mock_value_textarea,
        "select": _mock_value_select,
    }
    data = special_cases
    elems = form.find_all("input") + form.find_all("textarea") + form.find_all("select")
    for elem in elems:
        if elem["name"] not in data and elem["name"] not in ignore:
            data[elem["name"]] = methods[elem.name](elem, obj)
    data = {k: v for k, v in data.items() if v is not None}
    return data


def _get_models_to_test(ignore):
    """Filters models from models.py for those that can reasonably be tested"""
    to_test = set(models.LOOKUP.values()) - ignore
    to_test = [m for m in to_test if m.model_name in current_app.frontend.cruds]
    return sorted(to_test, key=lambda x: x.model_name)


def _get_page(aclient, model, method, _id=1):
    """Fetches a CRUD page for a given model"""
    crud = current_app.frontend.get_crud(model.model_name)
    response = aclient.get(crud.url(method, _id))
    assert response.status_code == 200
    return BeautifulSoup(response.data, "html.parser")


def _find_matching_form(page, regex):
    """Find the first form where action matches regex"""
    forms = page.find_all("form")
    return next(form for form in forms if re.match(regex, form["action"]))


def _edit_object_from_overview_page(aclient, page, model, _id):
    """Given the overview page for a model, head to the edit tab and edit the object"""
    # Find the link to the edit tab
    links = page.find_all("a", href=True)
    link = next(link for link in links if re.match("/.*/edit", link["href"]))

    # Fetch the page
    response = aclient.get(link["href"])
    page = BeautifulSoup(response.data, "html.parser")

    # POST to the form
    form = _find_matching_form(page, ".*edit")
    edit = EDITS.get(model, dict(attribute="name", value="___edited___"))
    _post_edit_form(aclient, form, edit)

    # Check that the attribute of the object was changed
    obj = model.query.get(_id)
    assert getattr(obj, edit["attribute"]) == edit["value"]
    print("  Edit was successful!")


def _extract_values_from_rendered_form(form):
    """
    Given an HTML-rendered form, extract all the values. i.e. if a form is rendered with
        <input name="alice" value="bob"/>
    We can get back a dict with {"alice": "bob"}.
    """
    data = dict()

    # Regular old <inputs> and checkboxes
    for elem in form.find_all("input"):
        name = elem["name"]
        if elem.get("type") == "checkbox":
            data[name] = bool(elem.get("checked", False))
        elif elem.get("type") == "submit":
            continue
        else:
            data[name] = elem.get("value", "")

    # Big textareas - behave differently
    for elem in form.find_all("textarea"):
        data[elem["name"]] = elem.text.strip()

    # Dropdowns
    for elem in form.find_all("select"):
        value = None
        for option in elem.find_all("option"):
            if value is None:
                value = option["value"]
            if option.get("selected"):
                value = option["value"]
        data[elem["name"]] = value

    return data


def _post_edit_form(aclient, form, edit):
    """
    Given a rendered "edit" form, POST some data to it, making a change to a specific attribute.
    """
    # Get the data that we should POST from the rendered template
    data = _extract_values_from_rendered_form(form)

    # Make a change to one attribute on the data
    attribute = edit.get("form_attr", edit["attribute"])
    data[attribute] = edit["value"]

    # POST, and handle redirects
    response = aclient.post(form["action"], data=data)
    if response.status_code == 302:  # Handle redirects
        response = aclient.get(response.headers["Location"])
    assert response.status_code == 200
