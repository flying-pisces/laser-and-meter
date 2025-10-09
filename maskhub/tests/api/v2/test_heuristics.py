import json

from flask import url_for
import pytest
import pandas as pd

from maskhub import heuristics
from maskhub.heuristics import functions
from maskhub import models


def test_create_heuristic(aclient):
    """Test creating a heuristic"""
    heuristic = dict(
        name="heuristic",
        message="Something failed",
        function="ExceptionRaiser",
        criteria=json.dumps(dict(key="value")),
        properties=json.dumps(dict(key="value")),
    )
    aclient.post(url_for("api.heuristics"), data=heuristic)


def test_heuristic_matching(aclient, populated):
    """Test heuristic matching against measurements"""

    # Delete all heuristics apart from the first one
    for heuristic in list(models.Heuristic.query.all())[1:]:
        models.db.session.delete(heuristic)
        models.db.session.commit()

    # Get the test data
    heuristic = models.Heuristic.query.first()
    measurement = models.Measurement.query.first()

    # Add some metadata to the measurement
    measurement.meta = {"operator": {"name": "Ringo", "organization": "Beatles"}}
    models.db.session.add(measurement)
    models.db.session.commit()

    # This should find one match, and also test nested attributes within the criteria.
    heuristic.criteria = {
        "type": "Spectrum",
        "meta.operator.name": "Ringo",
        "device.cell.name": "ProcessMonitor_97",
    }
    models.db.session.add(heuristic)
    models.db.session.commit()
    heuristic_table = heuristics.get_heuristic_table()
    matches = heuristics.get_computed_matching_heuristics(measurement, heuristic_table)
    assert len(matches) == 1

    # This should not find a match, and tests non-existent nested attributes.
    heuristic.criteria = {
        "type": "Spectrum",
        "meta.name": "Ringo",
        "device.cell.name": "ProcessMonitor_97",
    }
    models.db.session.add(heuristic)
    models.db.session.commit()
    heuristic_table = heuristics.get_heuristic_table()
    matches = heuristics.get_computed_matching_heuristics(measurement, heuristic_table)
    assert len(matches) == 0

    # This should find no matches
    heuristic.criteria = dict(type="nomatch")
    models.db.session.add(heuristic)
    models.db.session.commit()
    heuristic_table = heuristics.get_heuristic_table()
    matches = heuristics.get_computed_matching_heuristics(measurement, heuristic_table)
    assert len(matches) == 0

    # This tests lists as matching criteria.
    devices = ["ProcessMonitor_97", "VersionStamp_95"]
    heuristic.criteria = {
        "type": "Spectrum",
        "device.cell.name": devices,
    }
    models.db.session.add(heuristic)
    models.db.session.commit()
    heuristic_table = heuristics.get_heuristic_table()
    total_matches = 0
    for measurement in models.Measurement.query.all():
        matches = heuristics.get_computed_matching_heuristics(
            measurement, heuristic_table
        )
        assert len(matches) == (1 if measurement.device and measurement.device.cell.name in devices else 0)
        total_matches += len(matches)
    assert total_matches == 2


@pytest.mark.parametrize(
    "thresholds, expected_success",
    [
        ((211, 392), True),
        ((310, 392), False),
        ((211, 300), False),
    ],
    ids=["success", "fail-lower-threshold", "fail-upper-threshold"],
)
def test_slope_check(measurement, mocker, thresholds, expected_success):
    data = pd.DataFrame(
        **dict(
            index=list(range(30)),
            columns=["V_p_amps", "I_p_volts", "I_m_volts"],
            data=[
                [0.0, 0.00012, 0.00006],
                [0.0000345, 0.02082, 0.01041],
                [0.00006895, 0.04144, 0.02072],
                [0.00010345, 0.06216, 0.03108],
                [0.00013795, 0.08282, 0.04141],
                [0.0001724, 0.10352, 0.05176],
                [0.0002069, 0.12420, 0.06210],
                [0.0002414, 0.14496, 0.07248],
                [0.00027585, 0.16564, 0.08282],
                [0.00031035, 0.18642, 0.09321],
                [0.00034485, 0.20712, 0.10356],
                [0.0003793, 0.22786, 0.11393],
                [0.0004138, 0.24862, 0.12431],
                [0.0004483, 0.26940, 0.13470],
                [0.00048275, 0.29018, 0.14509],
                [0.00051725, 0.31108, 0.15554],
                [0.0005517, 0.33188, 0.16594],
                [0.0005862, 0.35282, 0.17641],
                [0.0006207, 0.37370, 0.18685],
                [0.00065515, 0.39466, 0.19733],
                [0.00068965, 0.41560, 0.20780],
                [0.00072415, 0.43664, 0.21832],
                [0.0007586, 0.45758, 0.22879],
                [0.0007931, 0.47868, 0.23934],
                [0.0008276, 0.49978, 0.24989],
                [0.00086205, 0.52094, 0.26047],
                [0.00089655, 0.54212, 0.27106],
                [0.00093105, 0.56342, 0.28171],
                [0.0009655, 0.58464, 0.29232],
                [0.001, 0.60594, 0.30297],
            ],
        )
    )
    mocker.patch(
        "maskhub.heuristics.functions.measurement_to_dataframe", return_value=data
    )

    result = functions.slope_check(
        measurement,
        x_column="V_p_amps",
        y_column=("I_p_volts", "sub", "I_m_volts"),
        thresholds={"EXAMPLE_gh356d53_145": thresholds},
        thresholds_key="device.cell.name",
    )

    assert "meta" in result
    assert "success" in result
    assert "slope" in result["meta"]
    assert "thresholds_key" in result["meta"]
    assert "lower_threshold" in result["meta"]
    assert "upper_threshold" in result["meta"]
    assert int(result["meta"]["slope"]) == 302
    assert result["meta"]["lower_threshold"] == thresholds[0]
    assert result["meta"]["upper_threshold"] == thresholds[1]
    assert (
        result["meta"]["thresholds_key"] == "device.cell.name = 'EXAMPLE_gh356d53_145'"
    )
    assert result["success"] == expected_success


@pytest.mark.parametrize(
    "threshold_percentage,optical_dBm_threshold,expected_result",
    [(10, 0.1, False), (1 / 3 * 100, 0.1, False), (34, 0.1, True), (70, 0.1, True)],
)
def test_saturation_percentage_check(
    measurement, mocker, threshold_percentage, optical_dBm_threshold, expected_result
):
    data = pd.DataFrame(
        **dict(
            index=list(range(3)),
            columns=["optical_power_dBm"],
            data=[[-0.2], [0.1], [-0.5]],
        )
    )
    mocker.patch(
        "maskhub.heuristics.functions.measurement_to_dataframe", return_value=data
    )

    result = functions.saturation_percentage_check(
        measurement,
        threshold_percentage=threshold_percentage,
        optical_dBm_threshold=optical_dBm_threshold,
    )

    assert result["meta"]["threshold_percentage"] == threshold_percentage
    assert result["meta"]["saturated_percentage"] == (1 / 3 * 100)
    assert result["success"] == expected_result


@pytest.mark.parametrize(
    "threshold_percentage,expected_result",
    [(5, False), (1 / 3 * 100, False), (40, True)],
)
def test_nan_percentage_check(
    measurement, mocker, threshold_percentage, expected_result
):
    data = pd.DataFrame(
        **dict(
            index=list(range(3)),
            columns=["optical_power_dBm"],
            data=[[-20], [-10], [None]],
        )
    )
    mocker.patch(
        "maskhub.heuristics.functions.measurement_to_dataframe", return_value=data
    )

    result = functions.nan_percentage_check(
        measurement, threshold_percentage=threshold_percentage
    )

    assert result["meta"]["threshold_percentage"] == threshold_percentage
    assert result["meta"]["nan_percentage"] == 1 / 3 * 100
    assert result["success"] == expected_result


@pytest.mark.parametrize(
    "max_allowed_dark_count_rate,expected_result",
    [(5, False), (62, False), (63, True), (100, True)],
)
def test_dark_count_check(
    measurement, mocker, max_allowed_dark_count_rate, expected_result
):
    data = pd.DataFrame(
        **dict(
            columns=[
                "count_rate_measured_cps",
                "voltage_source_V",
                "current_measure_A",
                "attenuation_dB",
            ],
            data=[
                [62.0, 0.10477499999999995, 3.26622e-06, 20.0],
                [74.0, 0.12265659999999995, 3.79968e-06, 20.0],
                [79.0, 0.14053819999999995, 4.35352e-06, 20.0],
                [63.0, 0.10477499999999995, 3.26407e-06, 9999.0],
                [73.0, 0.12265659999999995, 3.79968e-06, 9999.0],
                [73.0, 0.14053819999999995, 4.36962e-06, 9999.0],
            ],
        )
    )
    mocker.patch(
        "maskhub.heuristics.functions.measurement_to_dataframe", return_value=data
    )
    result = functions.low_dark_counts_check(
        measurement, max_allowed_dark_count_rate=max_allowed_dark_count_rate
    )

    assert result["success"] == expected_result
    assert result["meta"] == dict(
        index_minimum_bias=3,
        voltage_source_V=0.10477499999999995,
        current_measure_A=3.26407e-06,
        dark_count_rate_cps=63.0,
    )
    assert isinstance(result["meta"]["index_minimum_bias"], int)
