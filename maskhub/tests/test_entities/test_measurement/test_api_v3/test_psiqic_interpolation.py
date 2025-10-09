import json
import pandas as pd
import pytest
from flask import url_for
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe, _interpolate_spectrum_measurement


@pytest.fixture()
def psiqic_run(project):
    run = models.Run(
        project_id=project.id,
        name="testrun",
        test_software_name="PsiQic",
        test_software_version="0.0.1",
    )
    models.db.session.add(run)
    models.db.session.commit()
    yield run


@pytest.fixture()
def form_data(mask, psiqic_run, teststation, spectrum_parquet):
    return {
        "mask_id": mask.id,
        "run_name": psiqic_run.name,
        "lot_name": "lot",
        "wafer_name": "wafer",
        "die_x": 0,
        "die_y": 0,
        "device_name": "ProcessMonitor_97",
        "type": "Spectrum",
        "test_station_name": teststation.name,
        "meta": '{"Key": 1}',
        "test_meta": '{"Key": 1}',
        "raw_data": (spectrum_parquet, "spectrum.parquet"),
    }


def test_interpolated_dataframe(aclient, form_data, spectrum, mocker):
    mock_interpolation_function = mocker.patch(
        "maskhub.analysis_functions.measurement.utils._interpolate_spectrum_measurement",
        side_effect=_interpolate_spectrum_measurement,
    )
    response = aclient.post(url_for("api.measurements"), data=form_data)
    measurement_id = response.json["id"]
    # Two analyses defined for measurement on manifest and one for device
    mock_interpolation_function.call_count == 2
    assert models.Analysis.query.count() == 3
    spectrum_df = pd.DataFrame(**json.loads(spectrum.read().decode())["data"])
    with pytest.raises(AssertionError):
        pd.testing.assert_frame_equal(spectrum_df, measurement_to_dataframe(measurement_id))
