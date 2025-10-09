from maskhub import models
from maskhub.core.api.v2 import atlas
from maskhub import counting


def test_atlas_counting(app, mask, lot, project):
    """Conveniently count things"""
    cell = models.Cell.query.get(10)

    counting.get_count(mask, models.Device, None)
    counting.get_count(project, models.Mask, None)
    counting.get_count(project, models.Cell, None)
    counting.get_count(mask, models.Cell, None)
    counting.get_count(mask, models.Label, None)
    counting.get_count(project, models.Label, None)
    counting.get_count(cell, models.Device, None)
    counting.get_count(lot, models.Die, None)
    counting.get_count(project, models.Die, None)
    counting.get_count(project, models.Measurement, None)
    counting.get_count(mask, models.Measurement, None)
    counting.get_count(project, models.Run, None)


def test_atlas_path(app, measurement):
    """Find a route from A to B"""
    die = models.Die.query.first()
    path = atlas.path(die)
    assert path[0].__class__ is models.Die and path[0].id == 1
    assert path[1].__class__ is models.Wafer and path[1].id == 1
    assert path[2].__class__ is models.Lot and path[2].id == 1
    assert path[3].__class__ is models.Project and path[3].id == 1
