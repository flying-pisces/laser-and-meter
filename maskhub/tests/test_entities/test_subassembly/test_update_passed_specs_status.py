import pytest
from flask import url_for
from maskhub import models


@pytest.mark.parametrize(
    "status, expected_value",
    [
        pytest.param("True", True, id="set_passed_specs_status_true"),
        pytest.param("False", False, id="set_passed_specs_status_false"),
    ],
)
def test_updates_passed_specs_status_then_clear(client, subassembly, status, expected_value):
    assert subassembly.passed_specs_status is None
    response = client.post(
        url_for("frontend.subassembly_update_passed_specs_status", subassembly_id=subassembly.id, status=status)
    )
    assert response.status_code == 302
    models.db.session.refresh(subassembly)
    assert subassembly.passed_specs_status == expected_value

    response = client.post(
        url_for("frontend.subassembly_update_passed_specs_status", subassembly_id=subassembly.id, status="None")
    )
    assert response.status_code == 302
    models.db.session.refresh(subassembly)
    assert subassembly.passed_specs_status is None
