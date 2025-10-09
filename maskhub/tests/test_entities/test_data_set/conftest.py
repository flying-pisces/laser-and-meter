import json
import pytest
from maskhub import models


@pytest.fixture
def die_1(wafer):
    """Post a die on the wafer - needed for measurement"""
    x, y = 0, 0
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    return models.Die.query.one()


@pytest.fixture
def die_2(wafer):
    """Post a second die on the wafer - needed for measurement"""
    x, y = 3, 0
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    return models.Die.query.filter(models.Die.id == die.id).one()


def _create_run(project, run_name):
    args = dict(name=run_name, project_id=project.id)
    run = models.Run(**args)
    models.db.session.add(run)
    models.db.session.commit()
    return models.Run.query.filter(models.Run.name == args["name"]).one()


@pytest.fixture
def run_1(project):
    return _create_run(project, "testrun1")


@pytest.fixture
def run_2(project):
    return _create_run(project, "testrun2")


def _create_measurement(num, run_obj, die_obj, device_obj):
    data = dict(
        type="spectrum",
        device_id=device_obj.id,
        devices=[device_obj],
        die_id=die_obj.id,
        dies=[die_obj],
        run_id=run_obj.id,
        sequence=1,
        idempotency_hash=num,
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.commit()
    return models.Measurement.query.filter(
        models.Measurement.idempotency_hash == num
    ).one()


@pytest.fixture
def measurement_1(run_1, die_1, device):
    return _create_measurement(1, run_1, die_1, device)


@pytest.fixture
def measurement_2(run_1, die_2, device):
    return _create_measurement(2, run_1, die_2, device)


@pytest.fixture
def measurement_3(run_1, die_2, device):
    return _create_measurement(3, run_1, die_2, device)


@pytest.fixture
def measurement_4(run_2, die_1, device):
    return _create_measurement(4, run_2, die_1, device)


@pytest.fixture
def always_fail_heuristic(measurement_1):
    heuristic = models.Heuristic(
        name="TestHeuristic",
        message="Something failed",
        function="always_fail",
        criteria=dict(type=measurement_1.type),
        parameters=dict(),
    )
    models.db.session.add(heuristic)
    models.db.session.commit()
    yield heuristic
