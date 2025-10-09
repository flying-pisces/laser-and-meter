import json
import pytest
import pandas as pd
import numpy as np
from maskhub.heuristics.detectors import (
    DCR_nonzero_check,
    DCR_zero_check,
    DCR_mono_check,
    PCR_nonzero_check,
    PCR_zero_check,
    PCR_max_check,
    I_sw_check,
    R_sc_check,
    IV_linear_check,
    open_IV_check_RT,
    compliance_check_RT,
    compliance_check_cryo,
    time_trace_mode_check,
    CR_linear_check,
    CR_max_check,
    CR_latch_check,
    time_trace_signal_check,
)
from tests import TEST_DATA_PATH


def load_measurement_data(measurement_file_path):
    with open(measurement_file_path, "r") as f:
        d = json.load(f)
        raw_data = d.pop("data")
        return pd.DataFrame(**raw_data)


def load_measurement_metadata(measurement_file_path, key):
    with open(measurement_file_path, "r") as f:
        d = json.load(f)
        _ = d.pop("data")
        return d[key]


test_data = [
    (DCR_nonzero_check, 7090293, 3094780),
    (DCR_zero_check, 7090293, 4682958),
    (DCR_mono_check, 7090244, 7090293),
    (PCR_nonzero_check, 7090293, None),  # false case wont occur
    (PCR_zero_check, 7090293, 4682958),
    (PCR_max_check, 7090293, None),  # False case won't occur
    (I_sw_check, 7090295, 7153022),
    (R_sc_check, 7090295, 4785034),
    (IV_linear_check, 4801201, 4801184),
    (open_IV_check_RT, 4801201, 4724578),
    (compliance_check_RT, 7180221, 4724595),
    (compliance_check_cryo, 7096663, None),
    (time_trace_mode_check, 7176343, 4558295),
    (time_trace_signal_check, 7118935, None),
    (CR_linear_check, 7090299, 7152913),
    (CR_max_check, 7090299, 6095875),
    (CR_latch_check, 7090299, 3879866),
]


@pytest.mark.parametrize("function,success_id,fail_id", test_data)
def test_heuristics(function, success_id: int, fail_id: int, mocker):
    mocker.patch(
        "maskhub.heuristics.detectors.measurement_to_dataframe",
        side_effect=load_measurement_data,
    )
    mocker.patch(
        "maskhub.heuristics.detectors.get_measurement_metadata",
        side_effect=load_measurement_metadata,
    )

    if success_id is not None:
        result_success = function(
            TEST_DATA_PATH.joinpath(f"detector_heuristics/{success_id}.json")
        )
        assert result_success["success"]
        assert_no_int64(result_success)
        json.dumps(result_success)

    if fail_id:
        result_fail = function(
            TEST_DATA_PATH.joinpath(f"detector_heuristics/{fail_id}.json")
        )
        assert not result_fail["success"]
        assert_no_int64(result_fail)
        json.dumps(result_fail)


def assert_no_int64(results: dict):
    for k, v in results["meta"].items():
        assert not isinstance(v, np.int64), f"{k} needs to be cast to type int"
