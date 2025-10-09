import pytest
from flask import url_for
from maskhub import models
from tests import TEST_DATA_PATH


@pytest.fixture()
def dataset(project, user):
    dataset = models.DataSet(
        **{"name": "testdataset", "project_id": project.id, "owner_id": user.id}
    )
    models.db.session.add(dataset)
    models.db.session.commit()
    return dataset


def test_store_and_get_experiment_recipe(aclient, dataset):
    #  TODO: using runfile as placeholder until it is better defined later
    file_object = open(TEST_DATA_PATH / "runfiles" / "run_13326.xlsx", "rb")
    expected_file_content = file_object.read()
    file_object.seek(0)

    post_data = dict(experiment_recipe=(file_object, "experiment_recipe.xlsx"))
    response = aclient.post(
        url_for("frontend.dataset_post_experiment_recipe", dataset_id=dataset.id),
        data=post_data,
    )

    assert response.status_code == 302
    assert dataset.has_experiment_recipe

    response = aclient.get(
        url_for("frontend.dataset_get_experiment_recipe", dataset_id=dataset.id)
    )

    assert response.status_code == 200
    assert response.data == expected_file_content
