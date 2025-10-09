import pytest
from maskhub import models
from maskhub.entities.measurement.process import _trigger_analysis
from unittest.mock import call


@pytest.fixture
def random_type_measurement(measurement):
    measurement.type = "Random"
    models.db.session.add(measurement)
    models.db.session.commit()
    return measurement


@pytest.fixture
def random_type_measurement_with_analysis_set(random_type_measurement):
    cell = random_type_measurement.device.cell
    cell.meta = {
        "measurement_analysis": ["analysis_three", "analysis_four"],
        "measurement_analysis_parameters": [{"a": 1, "b": 2}, {"c": 3, "d": 4}],
    }
    models.db.session.add(cell)
    models.db.session.commit()
    return random_type_measurement


def test_measurement_map_triggers_with_no_analysis_specified(mocker, random_type_measurement):
    mocker.patch(
        "maskhub.entities.measurement.process.MODEL_FUNCTION_MAPPING",
        {"measurement": ["analysis_one", "analysis_two", "analysis_three", "analysis_four"], "device": []},
    )
    mocker.patch("maskhub.entities.measurement.process.MEASUREMENT_TYPE_MAP", {"Random": ["analysis_one", "analysis_two"]})
    mock_trigger_analysis = mocker.patch("maskhub.entities.measurement.process.trigger_automatic_analysis_function_job")

    _trigger_analysis(random_type_measurement)

    assert mock_trigger_analysis.call_count == 2
    expected_calls = [
        call(models.Measurement.model_name, random_type_measurement.id, "analysis_one", '{"measurement_id": 1}'),
        call(models.Measurement.model_name, random_type_measurement.id, "analysis_two", '{"measurement_id": 1}'),
    ]
    mock_trigger_analysis.assert_has_calls(expected_calls, any_order=False)


def test_measurement_map_and_analysis_specified_triggers_no_overlap(mocker, random_type_measurement_with_analysis_set):
    mocker.patch(
        "maskhub.entities.measurement.process.MODEL_FUNCTION_MAPPING",
        {"measurement": ["analysis_one", "analysis_two", "analysis_three", "analysis_four"], "device": []},
    )
    mocker.patch("maskhub.entities.measurement.process.MEASUREMENT_TYPE_MAP", {"Random": ["analysis_one", "analysis_two"]})
    mock_trigger_analysis = mocker.patch("maskhub.entities.measurement.process.trigger_automatic_analysis_function_job")

    _trigger_analysis(random_type_measurement_with_analysis_set)

    assert mock_trigger_analysis.call_count == 4
    expected_calls = [
        call(models.Measurement.model_name, random_type_measurement_with_analysis_set.id, "analysis_one", '{"measurement_id": 1}'),
        call(models.Measurement.model_name, random_type_measurement_with_analysis_set.id, "analysis_two", '{"measurement_id": 1}'),
        call(
            models.Measurement.model_name,
            random_type_measurement_with_analysis_set.id,
            "analysis_three",
            '{"a": 1, "b": 2, "measurement_id": 1}',
        ),
        call(
            models.Measurement.model_name,
            random_type_measurement_with_analysis_set.id,
            "analysis_four",
            '{"c": 3, "d": 4, "measurement_id": 1}',
        ),
    ]
    mock_trigger_analysis.assert_has_calls(expected_calls, any_order=False)


def test_measurement_map_and_analysis_specified_triggers_overlap(mocker, random_type_measurement_with_analysis_set):
    mocker.patch(
        "maskhub.entities.measurement.process.MODEL_FUNCTION_MAPPING",
        {"measurement": ["analysis_one", "analysis_two", "analysis_three", "analysis_four"], "device": []},
    )
    mocker.patch("maskhub.entities.measurement.process.MEASUREMENT_TYPE_MAP", {"Random": ["analysis_one", "analysis_three"]})
    mock_trigger_analysis = mocker.patch("maskhub.entities.measurement.process.trigger_automatic_analysis_function_job")

    _trigger_analysis(random_type_measurement_with_analysis_set)

    assert mock_trigger_analysis.call_count == 3
    expected_calls = [
        call(models.Measurement.model_name, random_type_measurement_with_analysis_set.id, "analysis_one", '{"measurement_id": 1}'),
        call(
            models.Measurement.model_name,
            random_type_measurement_with_analysis_set.id,
            "analysis_three",
            '{"a": 1, "b": 2, "measurement_id": 1}',
        ),
        call(
            models.Measurement.model_name,
            random_type_measurement_with_analysis_set.id,
            "analysis_four",
            '{"c": 3, "d": 4, "measurement_id": 1}',
        ),
    ]
    mock_trigger_analysis.assert_has_calls(expected_calls, any_order=False)
