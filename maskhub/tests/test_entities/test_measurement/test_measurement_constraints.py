import json
import pytest
from maskhub import models


@pytest.fixture()
def measurement_data_all_populated(run, device, die, subassembly, optical_path):
    return dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        subassembly_id=subassembly.id,
        optical_path_id=optical_path.id,
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        idempotency_hash=1,
        format="json",
    )


@pytest.mark.parametrize(
    "update_keys, update_values",
    [
        pytest.param(
            ["subassembly_id", "optical_path_id"], [None, None], id="die_device_measurement"
        ),
        pytest.param(
            ["device_id", "die_id", "optical_path_id"],
            [None, None, None],
            id="subassembly_measurement",
        ),
        pytest.param(
            ["device_id", "die_id"], [None, None], id="optical_path_measurement"
        ),
    ],
    ids=lambda data: data[0],
)
def test_valid_measurement_record(
    measurement_data_all_populated,
    update_keys,
    update_values,
):
    data = measurement_data_all_populated.copy()
    for update_key, update_values in zip(update_keys, update_values):
        data[update_key] = update_values
    _commit_measurement(data)
    assert models.Measurement.query.count() == 1


def _commit_measurement(data: dict) -> None:
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
