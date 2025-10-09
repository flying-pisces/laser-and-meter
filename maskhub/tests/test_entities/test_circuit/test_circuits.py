import json
from flask import url_for
import pytest
from maskhub.entities.circuit.types import CircuitTypes
from maskhub import models
from sqlalchemy.exc import IntegrityError


@pytest.fixture()
def api_form_data(mask, subdie):
    return {
        "name": "dummy",
        "mask_id": mask.id,
        "subdie_name": subdie.name,
        "meta": '{"Key": 1}',
        "circuit_type": CircuitTypes.mzi.value,
    }


@pytest.fixture()
def model_data(subdie):
    return {
        "name": "circuit_1",
        "subdie_id": subdie.id,
        "meta": '{"Key": 1}',
        "circuit_type": CircuitTypes.mzi.value,
    }


@pytest.mark.parametrize(
    "update_key, update_value, status_code, subset_message",
    [
        pytest.param(
            "mask_id",
            10,
            404,
            "Could not find mask #10 in the database",
            id="invalid_mask_id",
        ),
        pytest.param(
            "subdie_name",
            "invalid",
            404,
            "Could not find subdie id",
            id="invalid_subdie_name",
        ),
        pytest.param(
            "circuit_type",
            "invalid",
            404,
            "Could not find Circuit Type",
            id="invalid_test_circuit_type",
        ),
    ],
    ids=lambda data: data[0],
)
def test_endpoint_validation_errors(
    aclient,
    api_form_data,
    update_key,
    update_value,
    status_code,
    subset_message,
):
    request_args = api_form_data.copy()
    request_args[update_key] = update_value

    response = aclient.post(url_for("apiv2.circuits"), data=request_args)

    assert response.status_code == status_code
    assert subset_message in response.json["message"]


def test_circuits_valid_post_api(aclient, api_form_data):
    assert models.Circuit.query.count() == 0
    response = aclient.post(url_for("apiv2.circuits"), data=api_form_data)

    assert response.status_code == 200
    assert models.Circuit.query.count() == 1


def test_database_constraint_error(aclient, circuit, model_data):
    circuit = models.Circuit(**model_data)

    with pytest.raises(IntegrityError) as excinfo:
        models.db.session.add(circuit)
        models.db.session.commit()
        assert "UNIQUE constraint failed: circuit_name_unique_under_subdie" in str(
            excinfo
        )


def test_circuits_get_delete_apis(aclient, circuit):
    get_response = aclient.get(url_for("apiv2.circuits"))
    assert len(get_response.json) == 1

    get_response = aclient.get(url_for("apiv2.circuit", id=circuit.id))
    assert len(get_response.json) == 6

    response = aclient.delete(url_for("apiv2.circuit", id=circuit.id))
    assert response.status_code == 200
    assert models.Circuit.query.count() == 0


@pytest.mark.parametrize(
    "update_key, update_value, status_code",
    [
        pytest.param(
            "name",
            "Circuit_2",
            200,
            id="change_name",
        ),
        pytest.param(
            "meta",
            json.dumps(dict(key=2)),
            200,
            id="change_meta",
        ),
        pytest.param(
            "circuit_type",
            CircuitTypes.bto_switch.value,
            200,
            id="change_circuit_type",
        ),
    ],
    ids=lambda data: data[0],
)
def test_circuits_put_api(
    aclient,
    circuit,
    model_data,
    update_key,
    update_value,
    status_code,
):
    request_args = model_data.copy()
    request_args[update_key] = update_value
    response = aclient.put(url_for("apiv2.circuit", id=circuit.id), data=request_args)

    assert response.status_code == status_code
    if update_key == "meta":
        assert response.json[update_key] == update_value
    else:
        assert response.json[update_key] == update_value
