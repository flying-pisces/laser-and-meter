import datetime
import pytest

from maskhub import models
from maskhub.entities.metrology_request.utils import create_metrology_request, create_metrology_step


@pytest.fixture
def now():
    return datetime.datetime(1999, 1, 1, 0, 0, 0, 0)


@pytest.fixture
def mock_now(mocker, now):
    return mocker.patch(
        "maskhub.entities.metrology_station.movement_endpoints.sqlalchemy.sql.func.now",
        return_value=now,
    )


@pytest.fixture
def make_metrology_request(database, user):
    def make(**kwargs):
        kwargs = {
            'priority': 1,
            'request_name': 'request_name',
            'requester_id': user.id,
            'wafer_name': 'DEFAULTWAFER',
            'status_code': models.MetrologyTestStatusCode.ready.value,
            **kwargs
        }
        return create_metrology_request(**kwargs)

    return make


@pytest.fixture
def make_metrology_step(database, metrology_request, metrology_station):
    def make(**kwargs):
        kwargs = {
            'recipe': '',
            'instruction':  '',
            'status_code': models.MetrologyTestStatusCode.waiting_for_wafer_test.value,
            'metrology_request_id': metrology_request.id,
            'station_name': metrology_station.name,
            **kwargs
        }
        return create_metrology_step(**kwargs)

    return make
