from flask import current_app
from bs4 import BeautifulSoup
from maskhub import models
from maskhub import joins
from maskhub.forms import IGNORE as RELATIONS_TO_IGNORE

joins.construct_lookup_tables()
MODELS_TO_CHECK = [
    models.Run,
    models.Project,
    models.Lot,
    models.Wafer,
    models.Die,
    models.DataSet,
    models.Cell,
    models.Device,
]


def _get_page(aclient, model, method):
    """Fetches the edit/new page"""
    response = aclient.get(
        current_app.frontend.get_crud(model.model_name).url(method, 1)
    )
    assert response.status_code == 200
    return BeautifulSoup(response.data, "html.parser")


def test_form_renders_correctly(aclient, populated):
    """Check that we can see the new/edit form and that all necessary fields are rendered"""
    for method in "edit", "new":
        for model in MODELS_TO_CHECK:
            if model.model_name in current_app.frontend.cruds:
                # GET the page and check that we didn't hit a permissions issue
                page = _get_page(aclient, model, method)
                assert "Sorry" not in page

                # Find all the relations on the model which should be rendered
                relations_in_model = set()
                for target in joins.GRAPH[model]:
                    for relation in joins.GRAPH[model][target]:
                        if relation.direction.name == "MANYTOONE":
                            if relation.local_columns:
                                for column in relation.local_columns:
                                    relations_in_model.add(column.name)

                # List all the <inputs> which look like relations
                input_ids_on_page = {
                    node.get("id") for node in page.find_all("input", type="number")
                }

                # Check that there are some relations to test
                if model in RELATIONS_TO_IGNORE:
                    relations_to_ignore = RELATIONS_TO_IGNORE[model]
                assert len(relations_in_model - relations_to_ignore) > 0

                # Check that input fields exist for all the relations
                assert input_ids_on_page.issuperset(
                    relations_in_model - relations_to_ignore
                )
