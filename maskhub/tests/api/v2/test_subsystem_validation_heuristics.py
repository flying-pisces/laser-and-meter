import json

import pandas as pd
import pytest


from maskhub.heuristics.subsystem_validation import mueller_power_range_check, tuner_iv_compliance_check
from tests import TEST_DATA_PATH


def load_measurement_data(measurement):
    with open(measurement, "r") as f:
        d = json.load(f)
        raw_data = d.pop("data")
        return pd.DataFrame(**raw_data)


def load_measurement_metadata(measurement_file_path, key):
    with open(measurement_file_path, "r") as f:
        d = json.load(f)
        _ = d.pop("test_meta")
        return d[key]


test_data = [
    (mueller_power_range_check, 12640729, 15467475),
    (tuner_iv_compliance_check, 15743339, 15743347),
]


@pytest.mark.parametrize("function,success_id,fail_id", test_data)
def test_heuristics(function, success_id: int, fail_id: int, mocker):
    mocker.patch(
        "maskhub.heuristics.subsystem_validation.measurement_to_dataframe",
        side_effect=load_measurement_data,
    )
    mocker.patch(
        "maskhub.heuristics.subsystem_validation.get_measurement_metadata",
        side_effect=load_measurement_metadata,
    )

    if success_id is not None:
        result_success = function(
            TEST_DATA_PATH.joinpath(f"subsystem_validation_heuristics/measurement_{success_id}.json")
        )
        assert result_success["success"]
        json.dumps(result_success)

    if fail_id:
        result_fail = function(
            TEST_DATA_PATH.joinpath(f"subsystem_validation_heuristics/measurement_{fail_id}.json")
        )
        assert not result_fail["success"]
        json.dumps(result_fail)
