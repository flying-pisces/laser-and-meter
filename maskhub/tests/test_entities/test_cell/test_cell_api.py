from flask import url_for
from maskhub import models
import json


def test_cell_api(aclient, mask):
    """Test that deleting a mask works as intended"""
    data = dict(
        name="newcell",
        description="A new cell",
        meta=json.dumps(dict(thing="thing")),
        mask_id=1,
    )
    aclient.post(url_for("apiv2.cells"), data=data)
    query = models.Cell.query.filter(models.Cell.name == "newcell")
    assert len(query.all()) == 1
    models.db.session.flush()
    cells = aclient.get(url_for("apiv2.cells", name="newcell")).json
    assert cells is not None
