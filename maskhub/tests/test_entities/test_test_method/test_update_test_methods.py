from datetime import datetime, timedelta
from flask import current_app
import pytest
from maskhub import models
from maskhub.entities.test_method.cloud_jobs.update_test_methods import lambda_handler


@pytest.fixture
def test_method():
    test_method = models.TestMethod(
        name="MockedExample",
        is_active=True,
        updated_date=datetime.now() - timedelta(hours=1)
    )
    models.db.session.add(test_method)
    models.db.session.commit()
    return test_method


def test_test_method_uploads(mocker, database):
    assert not models.TestMethod.query.count()
    mocker.patch(
        "maskhub.entities.test_method.cloud_jobs.update_test_methods.get_lambda_context",
        current_app.app_context,
    )
    lambda_handler(None, None)
    assert models.TestMethod.query.count() > 0


def test_test_method_deprecates(mocker, database, test_method):
    mocker.patch(
        "maskhub.entities.test_method.cloud_jobs.update_test_methods.get_lambda_context",
        current_app.app_context,
    )

    assert models.TestMethod.query.count() == 1
    updated_date = test_method.updated_date

    lambda_handler(None, None)
    models.db.session.refresh(test_method)

    assert models.TestMethod.query.count() > 1
    assert not test_method.is_active
    assert updated_date != test_method.updated_date


def test_test_method_activates(mocker, database):
    mocker.patch(
        "maskhub.entities.test_method.cloud_jobs.update_test_methods.get_lambda_context",
        current_app.app_context,
    )
    lambda_handler(None, None)

    assert models.TestMethod.query.count() > 0

    test_method = models.TestMethod.query.first()
    updated_date = test_method.updated_date
    test_method.updated_date = datetime.now() - timedelta(hours=1)
    test_method.is_active = False
    models.db.session.add(test_method)
    models.db.session.commit()

    lambda_handler(None, None)
    models.db.session.refresh(test_method)

    assert test_method.is_active
    assert updated_date <= test_method.updated_date
