from flask import url_for
import pytest

from maskhub import models
from tests import TEST_DATA_PATH


@pytest.fixture()
def standard_test_with_por_runfile(aclient, second_runfile):
    second_runfile.is_por = True
    models.db.session.add(second_runfile)
    models.db.session.commit()
    yield models.StandardTest.query.get(second_runfile.standardtest_id)


def test_get_por_runfile(aclient, standard_test_with_por_runfile):
    response = (
        aclient.get(url_for("frontend.standardtest_get_por_runfile", standardtest_id=standard_test_with_por_runfile.id))
    )
    assert response.status_code == 200
    assert response.data == open(TEST_DATA_PATH / "runfile.xlsx", "rb").read()
