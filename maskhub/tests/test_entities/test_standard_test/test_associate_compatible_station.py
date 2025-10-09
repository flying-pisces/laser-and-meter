from maskhub.entities.standard_test.frontend import _add_compatible_stations, _remove_all_compatible_stations
from maskhub import models


def test_one_compatible_station_linking_unlinking(aclient, standard_test, teststation):
    _add_compatible_stations(standard_test.id, [teststation.id])

    associated_test_stations = models.StandardTest.query.get(standard_test.id).compatible_stations

    assert len(associated_test_stations) == 1

    _remove_all_compatible_stations(standard_test.id)

    associated_test_stations = associated_test_stations = models.StandardTest.query.get(standard_test.id).compatible_stations

    assert len(associated_test_stations) == 0


def test_two_compatible_station_linking_unlinking(aclient, standard_test, teststation, second_teststation):
    _add_compatible_stations(standard_test.id, [teststation.id, second_teststation.id])

    associated_test_stations = models.StandardTest.query.get(standard_test.id).compatible_stations

    assert len(associated_test_stations) == 2

    _remove_all_compatible_stations(standard_test.id)

    associated_test_stations = models.StandardTest.query.get(standard_test.id).compatible_stations

    assert len(associated_test_stations) == 0
