import pytest
from maskhub import models
from maskhub.heuristics import calculate_measurement_heuristics


@pytest.fixture
def always_fail_heuristic(database):
    heuristic = models.Heuristic(
        name="TestHeuristic",
        message="Something failed",
        function="always_fail",
        criteria=dict(),
        parameters=dict(),
    )
    models.db.session.add(heuristic)
    models.db.session.commit()
    return heuristic


@pytest.fixture
def exception_raiser_heuristic(database):
    heuristic = models.Heuristic(
        name="TestHeuristic",
        message="Something passed",
        function="exception_raiser",
        criteria=dict(),
        parameters=dict(),
    )
    models.db.session.add(heuristic)
    models.db.session.commit()
    return heuristic


def test_failed_heuristic_marks_measurement_as_bad(always_fail_heuristic, measurement):
    measurement = models.Measurement.query.one()
    calculate_measurement_heuristics(measurement.id)
    heuristic_result = models.HeuristicResult.query.one()
    assert measurement.is_bad is True
    assert heuristic_result.success is False
    assert not heuristic_result.exception


def test_heuristic_with_exception_does_not_mark_measurement_as_bad(exception_raiser_heuristic, measurement):
    measurement = models.Measurement.query.one()
    calculate_measurement_heuristics(measurement.id)
    heuristic_result = models.HeuristicResult.query.one()
    assert measurement.is_bad is False
    assert heuristic_result.success is False
    assert heuristic_result.exception
