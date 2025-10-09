import json
import pytest
from flask import request
from maskhub import models
from maskhub.entities.mask.frontend import mask_gds, mask_manifest, mask_analysis_config
from maskhub.analysis_functions import (
    trigger_manifest_configured_die_run_device_group_analysis_by_run_id,
)
from maskhub.entities.measurement.save import save
from tests import TEST_DATA_PATH


@pytest.fixture
def configured_manifest_mask(project):
    args = dict(name="testmask2", project_id=project.id)
    mask = models.Mask(**args)
    models.db.session.add(mask)
    models.db.session.commit()

    request.method = "POST"

    request.files = {"gds": open(TEST_DATA_PATH / "example.gds", "rb")}
    setattr(request.files.get("gds"), "filename", "example.gds")
    mask_gds(mask.id)

    request.files = {"manifest": open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")}
    setattr(request.files.get("manifest"), "filename", "manifest.csv")
    mask_manifest(mask.id)

    request.files = {"analysisconfig": open(TEST_DATA_PATH / "manifests" / "analysis_example.csv", "rb")}
    setattr(request.files.get("analysisconfig"), "filename", "analysis_example.csv")
    mask_analysis_config(mask.id)

    mask = models.Mask.query.get(mask.id)
    yield mask.id


def _create_run(project, run_name):
    args = dict(name=run_name, project_id=project.id)
    run = models.Run(**args)
    models.db.session.add(run)
    models.db.session.commit()
    return models.Run.query.filter(models.Run.name == args["name"]).one()


def _create_die(wafer, x, y):
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    return die


def _create_measurement(hash_id, run, die, device, spectrum, mocker):
    """Get a measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        idempotency_hash=hash_id,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.flush()

    request.method = "POST"
    data = spectrum
    request.files = {"data": data}
    setattr(request.files.get("data"), "filename", "data.json")
    save(measurement)
    return models.db.session.commit()


def _create_multi_measurement_analysis_run_for_die_coordinate(
    project,
    wafer,
    configured_manifest_mask,
    spectrum,
    mocker,
    run_name,
    x,
    y,
):
    posted_run = _create_run(project, run_name)
    posted_die = _create_die(wafer, x, y)
    analysis_configured_device = models.Cell.query.where(models.Cell.meta["die_analysis"] != "null").first()
    non_analysis_configured_device = models.Cell.query.where(models.Cell.meta["die_analysis"] == "null").first()
    spectrum.seek(0)
    _create_measurement(1, posted_run, posted_die, analysis_configured_device, spectrum, mocker)
    spectrum.seek(0)
    _create_measurement(2, posted_run, posted_die, non_analysis_configured_device, spectrum, mocker)
    trigger_manifest_configured_die_run_device_group_analysis_by_run_id(posted_run.id)
    return posted_run


@pytest.fixture()
def empty_run(run):
    yield run


@pytest.fixture()
def single_measurement_run(project, wafer, configured_manifest_mask, spectrum, mocker):
    posted_run = _create_run(project, "testrun2")
    posted_die = _create_die(wafer, 2, 2)
    non_analysis_configured_device = models.Cell.query.where(models.Cell.meta["die_analysis"] == "null").first()
    spectrum.seek(0)
    _create_measurement(1, posted_run, posted_die, non_analysis_configured_device, spectrum, mocker)
    yield posted_run


@pytest.fixture()
def single_measurement_run_non_configured_mask(project, wafer, mask, spectrum, mocker):
    posted_run = _create_run(project, "testrun3")
    posted_die = _create_die(wafer, 2, 0)
    non_analysis_configured_device = models.Device.query.filter_by(cell_id=mask.top_cell_id).one()
    spectrum.seek(0)
    _create_measurement(1, posted_run, posted_die, non_analysis_configured_device, spectrum, mocker)
    yield posted_run


@pytest.fixture()
def multi_measurement_and_die_analysis_run_for_die_0_0(project, wafer, configured_manifest_mask, spectrum, mocker):
    yield _create_multi_measurement_analysis_run_for_die_coordinate(
        project,
        wafer,
        configured_manifest_mask,
        spectrum,
        mocker,
        "testrun4",
        0,
        0,
    )


@pytest.fixture()
def multi_measurement_and_die_analysis_run_for_die_1_0(project, wafer, configured_manifest_mask, spectrum, mocker):
    yield _create_multi_measurement_analysis_run_for_die_coordinate(
        project,
        wafer,
        configured_manifest_mask,
        spectrum,
        mocker,
        "testrun5",
        1,
        0,
    )


@pytest.fixture()
def multi_measurement_and_die_analysis_run_for_die_1_1(project, wafer, configured_manifest_mask, spectrum, mocker):
    yield _create_multi_measurement_analysis_run_for_die_coordinate(
        project,
        wafer,
        configured_manifest_mask,
        spectrum,
        mocker,
        "testrun6",
        1,
        1,
    )
