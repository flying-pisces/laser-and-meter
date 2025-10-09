from flask import url_for
from maskhub import models
from sqlalchemy import select, func


def get_box_subassembly_associations(box):
    query = (
        select(models.box_subassembly_association)
        .where(models.box_subassembly_association.c.box_id == box.id)
    )
    return models.db.session.execute(query).all()


def test_box_subassemblies_associaton_on_api_put(aclient, box):
    assert models.Box.query.count() == 1
    assert len(box.subassemblies) == 1
    assert len(get_box_subassembly_associations(box)) == 1

    subassembly_data = dict(
        container_id="dummy2",
        container_name="BR-2",
        mes_last_changed_date=func.now(),
        subassembly_request_id=1,
    )

    subassembly = models.Subassembly(**subassembly_data)
    models.db.session.add(subassembly)
    models.db.session.commit()

    assert models.Subassembly.query.count() == 2

    response = aclient.put(url_for("apiv2.box", id=box.id), data={"subassemblies": ['1', '2']})
    assert response.status_code == 200
    assert len(box.subassemblies) == 2
    assert len(get_box_subassembly_associations(box)) == 2

    response = aclient.put(url_for("apiv2.box", id=box.id), data={"subassemblies": ['1']})
    assert response.status_code == 200
    assert len(box.subassemblies) == 1
    assert len(get_box_subassembly_associations(box)) == 1
