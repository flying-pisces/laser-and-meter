import pytest
from maskhub import models
from maskhub.entities.metrology_data.cloud_jobs.auto_link_metrology_data import (
    _create_metrology_step,
    _extract_wafer_id_and_chip,
    _get_process_type,
    _make_wafer_id_12_characters_long
)


@pytest.fixture
def metrology_request(database):
    metrology_request = models.MetrologyRequest()
    metrology_request.request_name = ""
    metrology_request.requester_id = 1
    metrology_request.priority = 1
    metrology_request.chip = None
    metrology_request.status_code = models.MetrologyTestStatusCode.completed.value
    metrology_request.wafer_name = "WAFERWAFER"
    metrology_request.project_id = None

    database.session.add(metrology_request)
    database.session.commit()

    return metrology_request


@pytest.fixture
def metrology_station(database):
    metrology_station = models.MetrologyStation()
    metrology_station.name = "TST01"

    database.session.add(metrology_station)
    database.session.commit()

    return metrology_station


@pytest.mark.parametrize(
    "file_name,wafer,chip",
    [
        ("3r1jiov23_23rv89_1234567890AB.txt", "1234567890AB", None),
        ("3412_1234567890AB_43joi90!R.txt", "1234567890AB", None),
        ("1234567890AB_2134jio_jio324.log", "1234567890AB", None),
        ("3r1jiov23_23rv89_1234567890AB-001.txt", "1234567890AB", 1),
        ("3412_1234567890AB-001_43joi90!R.txt", "1234567890AB", 1),
        ("1234567890AB-001_2134jio_jio324.log", "1234567890AB", 1),
    ]
)
def test_extract_wafer_id_single_return(file_name, wafer, chip):
    assert [(wafer, chip)] == list(_extract_wafer_id_and_chip(file_name))


def test_extract_wafer_id_multi_return():
    file_name = 'lotsofrandom_text1234withnoclearwafer-123toseewhathappens.txt'

    matches = list(_extract_wafer_id_and_chip(file_name))

    assert matches == [
        ('lotsofrandom', None),
        ('text1234with', None),
        ('noclearwafer', 123),
        ('toseewhathap', None)
    ]


@pytest.mark.parametrize(
    "existing_wafer_id,new_wafer_id,expected_wafer_id",
    [
        ("0123456789", "0123456789", "0123456789"),
        ("0123456789", "0123456789AB", "0123456789AB"),
        ("0123456789AB", "0123456789", "0123456789AB"),
        ("0123456789AB", "0123456789AB", "0123456789AB"),
    ]
)
def test_make_wafer_id_12_characters_long(
    database, metrology_request, existing_wafer_id, new_wafer_id, expected_wafer_id
):
    metrology_request.wafer_name = existing_wafer_id

    new_metrology_request = _make_wafer_id_12_characters_long(metrology_request, new_wafer_id)

    assert new_metrology_request.wafer_name == expected_wafer_id


@pytest.mark.parametrize(
    "file_name,expected_process_type",
    [
        (r"waferid123_BTO_otherstuff.txt", "BTO"),
        (r"waferid123-STO-otherstuff.txt", "STO"),
        (r"waferid123 STO space_matches.txt", "STO"),
        (r"newwafer12_something_20230101", None),
        (r"charactersaroundBTOshouldntmatch", None),
        (r"numbers123BTO321shouldntmatch", None)
    ]
)
def test_grabbing_process_type(file_name, expected_process_type):
    assert expected_process_type == _get_process_type(file_name)


def test_create_metrology_step_doesnt_throw_exception(metrology_request, metrology_station):
    _create_metrology_step(metrology_station.name, metrology_request)
