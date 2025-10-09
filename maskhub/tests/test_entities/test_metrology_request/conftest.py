import pytest

from maskhub import models
from maskhub.entities.metrology_request.utils import (
    create_metrology_data,
    create_metrology_request,
    create_metrology_step
)


@pytest.fixture
def make_station(database):
    def make(**kwargs):
        kwargs = {
            "name": "MyStation",
            **kwargs
        }
        station = models.MetrologyStation(**kwargs)
        database.session.add(station)
        database.session.commit()
        return station

    return make


@pytest.fixture
def populated_stations(make_station):
    stations = [
        {"name": "VSE01"},
        {"name": "AFM01"},
        {"name": "MCT01"},
    ]
    for s in stations:
        make_station(**s)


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
def make_metrology_step(database, metrology_request, station):
    def make(**kwargs):
        kwargs = {
            'recipe': '',
            'instruction':  '',
            'status_code': models.MetrologyTestStatusCode.waiting_for_wafer_test.value,
            'metrology_request_id': metrology_request.id,
            'station_name': station.name,
            **kwargs
        }
        return create_metrology_step(**kwargs)

    return make


@pytest.fixture
def make_metrology_data(database, metrology_step):
    def make(**kwargs):
        kwargs = {
            'metrology_step_id': metrology_step.id,
            'filename': 'myfile.json',
            'data': {'foo': 'bar'},
            **kwargs
        }
        return create_metrology_data(**kwargs)

    return make


@pytest.fixture
def station(make_station):
    return make_station()


@pytest.fixture
def metrology_request(make_metrology_request):
    return make_metrology_request()


@pytest.fixture
def metrology_step(make_metrology_step):
    return make_metrology_step()


@pytest.fixture
def metrology_data(make_metrology_data):
    return make_metrology_data()
