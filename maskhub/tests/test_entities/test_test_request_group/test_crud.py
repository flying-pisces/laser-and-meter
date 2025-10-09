import json
import pytest
from flask import url_for

from maskhub import models
from datetime import timedelta


@pytest.mark.parametrize(
    "update_key, update_value",
    [
        pytest.param("name", "newname", id="update_name"),
        pytest.param("name", "", id="no_name"),
        pytest.param("description", "newdescription", id="update_description"),
        pytest.param("meta", '{"newkey": "newvalue"}', id="update_meta"),
    ],
)
def test_edit_test_request_group(
    aclient, test_request_group, update_key, update_value
):
    test_request_group.created = test_request_group.created - timedelta(seconds=1)
    models.db.session.add(test_request_group)
    models.db.session.commit()
    aclient.put(
        url_for("apiv2.testrequestgroup", id=test_request_group.id),
        data={update_key: update_value},
    )
    models.db.session.refresh(test_request_group)
    if update_key == "meta":
        assert getattr(test_request_group, update_key) == json.loads(update_value)
    elif update_key == "name" and not update_value:
        assert getattr(test_request_group, update_key) == test_request_group.name
    else:
        assert getattr(test_request_group, update_key) == update_value
    assert test_request_group.updated_user_id != test_request_group.user_id
    assert test_request_group.updated > test_request_group.created


def test_unsuccessful_edit_test_request_group(aclient, test_request_group):
    response = aclient.put(
        url_for("apiv2.testrequestgroup", id=test_request_group.id),
        data={"meta": "invalid"},
    )
    assert response.status_code == 400
    assert "JSONDecodeError" in response.text
