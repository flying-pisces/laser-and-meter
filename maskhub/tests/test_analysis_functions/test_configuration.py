import json

import pytest
from flask import url_for

from maskhub import models
from maskhub.analysis_functions.configuration import (
    validate_and_set_analysis_configuration,
)

from tests import TEST_DATA_PATH

VALID_ROW = {
    "device_id": "dummy",
    "measurement_analysis": "[envelope_gc, pnrd_iv]",
    "measurement_analysis_parameters": json.dumps([{"fit_order": 3, "bandwidth_dB": 4}, {"switching_voltage_bound": 0.003}]),
    "die_analysis": "[compute_tc_da2, compute_tc_da2]",
    "die_analysis_parameters": json.dumps([{"wafer_name": "Wafer1"}, {}]),
    "analysis_keys": "[length_cm, 78.001]",
}


def test_valid_configuration():
    validate_and_set_analysis_configuration(VALID_ROW)

    assert VALID_ROW["measurement_analysis"] == ["envelope_gc", "pnrd_iv"]
    assert VALID_ROW["measurement_analysis_parameters"] == [
        {
            "fit_order": 3,
            "bandwidth_dB": 4,
            "peak_fit_window_m": 2e-8,
            "noise_floor_dBm": -60,
        },
        {
            "switching_voltage_bound": 0.003,
            "sc_branch_current_fit_limit": 5e-6,
            "low_r_branch_split_percentile": 0.95,
            "normal_branch_split_percentile": 0.95,
            "resistance_test_points_A": [5e-6],
            "hotspot_exclusion_multiplier": 5,
        },
    ]
    assert VALID_ROW["die_analysis"] == ["compute_tc_da2", "compute_tc_da2"]
    assert VALID_ROW["die_analysis_parameters"] == [
        {"wafer_name": "Wafer1", "dataset_id": None, "device_group_id": None, "die_x": None, "die_y": None},
        {"wafer_name": "", "dataset_id": None, "device_group_id": None, "die_x": None, "die_y": None},
    ]


@pytest.mark.parametrize(
    "row_data",
    [
        pytest.param(
            {
                "device_id": "dummy",
            },
            id="none_analysis_configuration",
        ),
        pytest.param(
            {
                "device_id": "dummy",
                "measurement_analysis": None,
                "measurement_analysis_parameters": None,
                "die_analysis": None,
                "die_analysis_parameters": None,
            },
            id="empty_analysis_configuration",
        ),
    ],
    ids=lambda data: data[0],
)
def test_configuration_does_not_set_keys(row_data):
    row = row_data.copy()
    validate_and_set_analysis_configuration(row)
    for key in ["measurement_analysis", "measurement_analysis_parameters", "die_analysis", "die_analysis_parameters"]:
        row_data.pop(key, None)
    assert row == row_data


@pytest.mark.parametrize(
    "row, error, error_message",
    [
        pytest.param(
            {key: VALID_ROW[key] for key in VALID_ROW if key != "measurement_analysis_parameters"},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="measurement_analysis_wo_parameters",
        ),
        pytest.param(
            {**VALID_ROW, "measurement_analysis_parameters": None},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="measurement_analysis_with_none_parameters",
        ),
        pytest.param(
            {key: VALID_ROW[key] for key in VALID_ROW if key != "measurement_analysis"},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="measurement_parameters_wo_analysis",
        ),
        pytest.param(
            {**VALID_ROW, "measurement_analysis": None},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="measurement_parameters_with_none_analysis",
        ),
        pytest.param(
            {key: VALID_ROW[key] for key in VALID_ROW if key != "die_analysis_parameters"},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="die_analysis_wo_parameters",
        ),
        pytest.param(
            {**VALID_ROW, "die_analysis_parameters": None},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="die_analysis_with_none_parameters",
        ),
        pytest.param(
            {key: VALID_ROW[key] for key in VALID_ROW if key != "die_analysis"},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="die_parameters_wo_analysis",
        ),
        pytest.param(
            {**VALID_ROW, "die_analysis": None},
            ValueError,
            "You must provide both analyses and parameters or neither for cell dummy.",
            id="die_parameters_with_none_analysis",
        ),
        pytest.param(
            {**VALID_ROW, "measurement_analysis": "[envelope_gc1, pnrd_iv]"},
            LookupError,
            "Invalid analysis function found for dummy: envelope_gc1.",
            id="invalid_measurement_analysis",
        ),
        pytest.param(
            {**VALID_ROW, "die_analysis": "[compute_tc_da2, compute_tc_da3]"},
            LookupError,
            "Invalid analysis function found for dummy: compute_tc_da3.",
            id="invalid_die_analysis",
        ),
        pytest.param(
            {**VALID_ROW, "measurement_analysis_parameters": "a"},
            ValueError,
            "Invalid JSON passed as analysis parameters for cell dummy - a",
            id="non_json_measurement_parameters",
        ),
        pytest.param(
            {**VALID_ROW, "die_analysis_parameters": "a"},
            ValueError,
            "Invalid JSON passed as analysis parameters for cell dummy - a",
            id="non_json_die_parameters",
        ),
        pytest.param(
            {**VALID_ROW, "measurement_analysis_parameters": json.dumps({"a": 2})},
            ValueError,
            "analysis_parameters for dummy should be a list.",
            id="non_list_measurement_parameters",
        ),
        pytest.param(
            {**VALID_ROW, "die_analysis_parameters": json.dumps({})},
            ValueError,
            "analysis_parameters for dummy should be a list.",
            id="non_list_die_parameters",
        ),
        pytest.param(
            {
                **VALID_ROW,
                "measurement_analysis_parameters": json.dumps([{"switching_voltage_bound": 0.003}]),
            },
            ValueError,
            "You must provide the same number of values for analyses and parameters. dummy does not match.",
            id="mismatched_elements_measurement_analysis",
        ),
        pytest.param(
            {
                **VALID_ROW,
                "die_analysis_parameters": json.dumps([{"wafer_name": "Wafer1"}]),
            },
            ValueError,
            "You must provide the same number of values for analyses and parameters. dummy does not match.",
            id="mismatched_elements_die_analysis",
        ),
        pytest.param(
            {
                **VALID_ROW,
                "measurement_analysis_parameters": json.dumps(
                    [
                        {"fit_ordeer": 3, "bandwidth_dB": 4},
                        {"switching_voltage_bound": 0.003},
                    ]
                ),
            },
            ValueError,
            "The parameters passed to the function envelope_gc for dummy are invalid - fit_ordeer.",
            id="invalid_measurement_analysis_parameters",
        ),
        pytest.param(
            {
                **VALID_ROW,
                "die_analysis_parameters": json.dumps([{"wafer_name": "Wafer1"}, {"die_2": 1}]),
            },
            ValueError,
            "The parameters passed to the function compute_tc_da2 for dummy are invalid - die_2.",
            id="invalid_die_analysis_parameters",
        ),
    ],
    ids=lambda data: data[0],
)
def test_invalid_analysis_configuration(row, error, error_message):
    with pytest.raises(error, match=error_message):
        validate_and_set_analysis_configuration(row)


def test_manifest_analysis_configuration_updates(mask_empty, aclient):
    # Post a manifest with specific analysis configuration
    original_manifest = TEST_DATA_PATH.joinpath("manifests/original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=original_manifest),
    )

    analysis_original_manifest = TEST_DATA_PATH.joinpath("manifests/analysis_original.csv").open("rb")
    aclient.post(
        url_for("apiv2.analysis_config", id=mask_empty.id),
        data=dict(analysis_config=analysis_original_manifest),
    )

    example_cell = models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "EXAMPLE_gh356d53_145").one()
    assert example_cell.meta["measurement_analysis"] == ["envelope_gc", "pnrd_iv"]
    assert example_cell.meta["measurement_analysis_parameters"] == [
        {
            "fit_order": 3,
            "bandwidth_dB": 4,
            "peak_fit_window_m": 2e-08,
            "noise_floor_dBm": -60,
        },
        {
            "switching_voltage_bound": 0.003,
            "sc_branch_current_fit_limit": 5e-6,
            "low_r_branch_split_percentile": 0.95,
            "normal_branch_split_percentile": 0.95,
            "resistance_test_points_A": [5e-6],
            "hotspot_exclusion_multiplier": 5,
        },
    ]
    assert example_cell.meta["die_analysis"] == ["compute_tc_da2", "timetrace_da2"]
    assert example_cell.meta["die_analysis_parameters"] == [
        {"wafer_name": "", "dataset_id": None, "device_group_id": None, "die_x": None, "die_y": None},
        {
            "dataset_id": None,
            "function_name": None,
            "cell_meta_keys": ["nwLength_sq"],
            "keep_only_latest_meas": False,
            "run_ids": [],
            "cutoff_percent": 10,
        },
    ]

    p_version_cell = models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "p_VersionStamp_96").one()

    assert p_version_cell.meta["measurement_analysis"] == ["pnrd_iv", "pnrd_iv"]
    assert p_version_cell.meta["measurement_analysis_parameters"] == [
        {
            "switching_voltage_bound": 0.1,
            "sc_branch_current_fit_limit": 5e-6,
            "low_r_branch_split_percentile": 0.95,
            "normal_branch_split_percentile": 0.95,
            "resistance_test_points_A": [5e-6],
            "hotspot_exclusion_multiplier": 5,
        },
        {
            "switching_voltage_bound": 15003,
            "sc_branch_current_fit_limit": 5e-6,
            "low_r_branch_split_percentile": 0.95,
            "normal_branch_split_percentile": 0.95,
            "resistance_test_points_A": [5e-6],
            "hotspot_exclusion_multiplier": 5,
        },
    ]
    assert p_version_cell.meta["die_analysis"] == ["compute_tc_da2", "timetrace_da2"]
    assert p_version_cell.meta["die_analysis_parameters"] == [
        {"wafer_name": "", "dataset_id": None, "device_group_id": None, "die_x": None, "die_y": None},
        {
            "dataset_id": None,
            "function_name": None,
            "cell_meta_keys": ["nwLength_sq"],
            "keep_only_latest_meas": False,
            "run_ids": [],
            "cutoff_percent": 10,
        },
    ]

    # Post an updated manifest to see if configuration was processed correctly
    updated_manifest = TEST_DATA_PATH.joinpath("manifests/updated_original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=updated_manifest),
    )

    analysis_updated_manifest = TEST_DATA_PATH.joinpath("manifests/analysis_updated_original.csv").open("rb")
    aclient.post(
        url_for("apiv2.analysis_config", id=mask_empty.id),
        data=dict(analysis_config=analysis_updated_manifest),
    )

    assert example_cell.meta["measurement_analysis"] == ["device_group_column_mean"]
    assert example_cell.meta["measurement_analysis_parameters"] == [{"col_name": "", "device_group_names": []}]
    assert not example_cell.meta.get("die_analysis")
    assert not example_cell.meta.get("die_analysis_parameters")

    assert not p_version_cell.meta.get("measurement_analysis")
    assert not p_version_cell.meta.get("measurement_analysis")
    assert not p_version_cell.meta.get("die_analysis")
    assert not p_version_cell.meta.get("die_analysis_parameters")
