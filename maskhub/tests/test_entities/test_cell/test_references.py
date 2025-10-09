from flask import url_for
from maskhub import models
from tests import TEST_DATA_PATH


def test_all_cells_have_references(mask_empty, aclient, app):
    """Check that all cells get a reference except the topcell"""
    data = dict(gds=(TEST_DATA_PATH.joinpath("example.gds").open("rb"), "example.gds"))

    aclient.post(url_for("apiv2.mask_gds", id=mask_empty.id), data=data)

    top_cell = models.Cell.query.get(mask_empty.top_cell_id)

    aclient.get(url_for("apiv2.cell_geometry", id=top_cell.id)).json


def test_cell_reference_linkage(database, app, user):
    """Test that we can make some models"""
    project = models.Project(name="test", owner_id=1)
    mask = models.Mask(name="test", project=project)
    top = models.Cell(name="top", mask=mask)
    child = models.Cell(name="child", mask=mask)
    subchild = models.Cell(name="subchild", mask=mask)
    reference1 = models.CellReference(parent=top, cell=child, x=0, y=0)
    reference2 = models.CellReference(parent=child, cell=subchild, x=0, y=0)
    models.db.session.add(mask)
    models.db.session.add(top)
    models.db.session.add(child)
    models.db.session.add(subchild)
    models.db.session.add(reference1)
    models.db.session.add(reference2)
    models.db.session.commit()
    assert len(top.references) == 0
    assert len(top.children) == 1
    assert len(child.references) == 1
    assert len(child.children) == 1
    assert len(subchild.references) == 1
    assert len(subchild.children) == 0
