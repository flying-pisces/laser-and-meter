import pytest
from maskhub import models
from flask import url_for


@pytest.fixture()
def standard_test_form(standard_test, ignored_csrf):
    """Creates dummy standard test form"""
    return {
        "name": standard_test.name,
        "description": standard_test.description,
        "mask_names": [standard_test.mask_id],
    }


def test_create_new_standard_test(aclient, standard_test_form):
    assert models.StandardTest.query.count() == 1
    standard_test_form["name"] = "New Standard Test Name"
    response = aclient.post(
        url_for("frontend.standardtest_new"), data=standard_test_form
    )
    assert response.status_code == 302
    assert models.StandardTest.query.count() == 2


def test_edits_standard_test(aclient, standard_test, ignored_csrf, database, mask):
    changed = {
        "name": standard_test.name,
        "description": "This is a changed description",
    }

    response = aclient.post(
        url_for("frontend.standardtest_edit_form", standardtest_id=standard_test.id),
        data=changed,
    )

    assert response.status_code == 302
    after = models.StandardTest.query.one()
    assert after.id == standard_test.id
    assert after.name == standard_test.name
    assert after.description == "This is a changed description"
    assert after.mask_id == standard_test.mask_id
