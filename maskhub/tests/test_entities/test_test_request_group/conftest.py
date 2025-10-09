import pytest

from maskhub import models
from sqlalchemy import func


@pytest.fixture
def first_testrequest(user):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def second_testrequest(user):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def third_testrequest(user):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def fourth_testrequest(user):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request
