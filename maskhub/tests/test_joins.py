"""
Tests for automatic generation of joins
"""

import pytest

from maskhub import joins
from maskhub import models


@pytest.mark.parametrize(
    "from_model,to_model,expected_path",
    [
        (models.Project, models.Die, "Project.lots, Lot.wafers, Wafer.dies"),
        (models.Die, models.Project, "Die.wafer, Wafer.lot, Lot.project"),
        (models.Project, models.DeviceGroup, "Project.masks, Mask.device_groups"),
        (models.TestStation, models.Heartbeat, "TestStation.heartbeats"),
        (
            models.Project,
            models.Measurement,
            "Project.masks, Mask.cells, Cell.devices, Device.measurements",
        ),
    ],
)
def test_join_pathfinding(app, from_model, to_model, expected_path):  # noqa
    """Test that basic behavior of the joins.path function is as expected"""
    actual_paths = joins.path(from_model, to_model)
    assert render(actual_paths) == [expected_path]


@pytest.mark.parametrize(
    "from_model,to_model,expected_path",
    [
        (models.Device, models.DeviceGroup, "Project.lots, Lot.wafers, Wafer.dies"),
    ],
)
def test_join_pathfinding_fails_when_non_nullable(
    app,
    from_model,
    to_model,
    expected_path,  # noqa
):
    """Check that when we demand non-nullable paths, pathfinding gives up appropriately"""
    with pytest.raises(joins.JoinError):
        joins.path(from_model, to_model, allow_nulls=False)


def test_wafer_children(app):  # noqa
    """Test that we can find all the children of a wafer"""
    assert set(joins.children(models.Wafer)) == {
        models.Die,
        models.Heartbeat,
        models.Analysis,
        models.Chip,
        models.SpecLimitResult,
    }


def test_measurement_children(app):  # noqa
    """Test that we can find all the children of a measurement"""
    assert set(joins.children(models.Measurement)) == {
        models.HeuristicResult,
    }


def test_breadcrumb_generation(app, device):  # noqa
    """Test that we can generate breadcrumbs for a model"""
    device = models.Device.query.get(1)
    assert joins.breadcrumb(device) == [device.cell.mask.project.owner, device.cell.mask.project, device.cell.mask, device.cell, device]


def render(*paths) -> list[str]:
    """Utility function for checking output"""
    return [", ".join(str(x) for x in path) for path in paths]


def test_priority(app, measurement):  # noqa
    """Test that route priority works as intended"""
    path = joins.path(models.Run, models.Wafer)
    assert render(path)[0] == "Run.measurements, Measurement.dies, Die.wafer"
