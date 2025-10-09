import json
from flask import url_for
import pytest

from maskhub import models


@pytest.fixture()
def second_measurement_first_run(run, die, device, teststation):
    """Get a second measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        teststation_id=teststation.id,
        idempotency_hash=2,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def second_teststation(aclient):
    """Get a second teststation to play with"""
    teststation = aclient.post(
        url_for("apiv2.teststations"), data=dict(name="teststation_2")
    ).json
    return models.TestStation.query.get(teststation["id"])


@pytest.fixture
def second_run(aclient, project):
    """Get a second run to test with"""
    run = aclient.post(
        url_for("apiv2.runs"),
        data=dict(name="SPC__second_test_run", project_id=project.id),
    ).json
    return models.Run.query.get(run["id"])


@pytest.fixture()
def third_run(aclient, project):
    """Get a third run to test with"""
    run = aclient.post(
        url_for("apiv2.runs"),
        data=dict(name="SPC__third_test_run", project_id=project.id),
    ).json
    return models.Run.query.get(run["id"])


@pytest.fixture()
def fourth_run(aclient, project):
    """Get a fourth run to test with"""
    run = aclient.post(
        url_for("apiv2.runs"),
        data=dict(name="SPC__fourth_test_run", project_id=project.id),
    ).json
    return models.Run.query.get(run["id"])


@pytest.fixture()
def second_measurement(second_run, die, device, teststation):
    """Get a second measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=second_run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        teststation_id=teststation.id,
        idempotency_hash=2,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def third_measurement(third_run, die, device, second_teststation):
    """Get a third measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=third_run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        teststation_id=second_teststation.id,
        idempotency_hash=3,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def fourth_measurement(fourth_run, die, device, second_teststation):
    """Get a fourth measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=fourth_run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        teststation_id=second_teststation.id,
        idempotency_hash=4,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    yield measurement
