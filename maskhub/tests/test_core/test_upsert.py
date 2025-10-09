"""
Tests to try to make sure that we don't break anything while replacing GetOrCreateMixin...
"""
import pytest
from flask import url_for
from maskhub import models
from uuid import uuid4


@pytest.mark.parametrize(
    "data_model, endpoint, first_object, second_object",
    [
        pytest.param(
            models.Lot,
            "apiv2.lots",
            dict(name=uuid4().int, description="description", project_id=1),
            dict(name=uuid4().int, description="description", project_id=1),
            id="lots",
        ),
        pytest.param(
            models.Run,
            "apiv2.runs",
            dict(name=uuid4().int, project_id=1),
            dict(name=uuid4().int, project_id=1),
            id="runs",
        ),
        pytest.param(
            models.Wafer,
            "apiv2.wafers",
            dict(name=uuid4().int, lot_id=1),
            dict(name=uuid4().int, lot_id=1),
            id="wafers",
        ),
        pytest.param(
            models.Die,
            "apiv2.dies",
            dict(name=uuid4().int, wafer_id=1),
            dict(name=uuid4().int, wafer_id=1),
            id="dies",
        ),
    ],
    ids=lambda data: data[0],
)
def test_upsert(
    aclient, data_model, endpoint, first_object, second_object, project, lot, wafer
):
    # Get original count for database
    original_count = data_model.query.count()

    # Post first object
    response = aclient.post(url_for(endpoint), data=first_object)
    assert response.json["id"] == original_count + 1
    assert data_model.query.count() == original_count + 1

    # Ensure same object is returned if posted again
    response = aclient.post(url_for(endpoint), data=first_object)
    assert response.json["id"] == original_count + 1
    assert data_model.query.count() == original_count + 1

    # Post second object
    response = aclient.post(url_for(endpoint), data=second_object)
    assert response.json["id"] == original_count + 2
    assert data_model.query.count() == original_count + 2

    # Ensure first object is returned if posted again after posting a new one
    response = aclient.post(url_for(endpoint), data=first_object)
    assert response.json["id"] == original_count + 1
    assert data_model.query.count() == original_count + 2

    # Ensure second object is returned if posted again
    response = aclient.post(url_for(endpoint), data=second_object)
    assert response.json["id"] == original_count + 2
    assert data_model.query.count() == original_count + 2
