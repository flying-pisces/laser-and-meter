from maskhub import delete
from maskhub import models
from maskhub import joins


def test_basic_delete(mask):  # noqa
    """Test that deleting a mask works as intended"""
    delete.delete_object(models.Mask.query.get(1))
    assert models.Cell.query.count() == 0


def test_delete_completeness(project, teststation, heuristic):  # noqa
    """Test that bulk_delete successfully deletes all child objects"""
    delete.delete_object(models.Project.query.get(1))
    delete.delete_object(models.TestStation.query.get(1))
    delete.delete_object(models.Heuristic.query.get(1))
    should_be_deleted = set(joins.GRAPH.keys())
    should_be_deleted.remove(models.MaskhubUser)
    for model in should_be_deleted:
        assert model.query.count() == 0


def test_delete_aggression(mask):  # noqa
    """Test that deleting things is minimally aggressive"""
    delete.delete_object(models.Cell.query.get(1))
    assert models.Mask.query.count() == 1


def test_delete_aggression_again(device):  # noqa
    """Test that deleting things is minimally aggressive"""
    device_count = models.Device.query.count()
    delete.delete_object(models.DeviceGroup.query.get(1))
    assert models.Device.query.count() == device_count


def test_delete_safety(measurement, teststation):  # noqa
    """Test that deleting things is well-constrained"""
    cell_count = models.Cell.query.count()
    measurement_count = models.Measurement.query.count()
    teststation_count = models.TestStation.query.count()

    # Post other project
    project = models.Project(id=2, name="project2", owner_id=1)  # noqa
    teststation = models.TestStation(id=2, name="teststation2")
    mask = models.Mask(id=2, name="mask2", project_id=2)  # noqa
    models.db.session.add(project)
    models.db.session.add(teststation)
    models.db.session.add(mask)
    models.db.session.commit()

    delete.delete_object(models.Mask.query.get(2))
    delete.delete_object(models.TestStation.query.get(2))
    assert models.Mask.query.count() == 1
    assert models.Project.query.count() == 2
    assert models.Cell.query.count() == cell_count
    assert models.Measurement.query.count() == measurement_count
    assert models.TestStation.query.count() == teststation_count


def test_delete_pesky_extra_models(project, device):  # noqa
    """Test that things like association tables and raw data get deleted properly"""
    assert models.db.session.query(models.device_device_group_association).count() > 0
    assert models.Device.query.count() > 0

    delete.delete_object(models.Project.query.get(1))

    assert models.db.session.query(models.device_device_group_association).count() == 0
    assert models.Device.query.count() == 0
