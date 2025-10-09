import pytest
from datetime import datetime
from flask import url_for
from maskhub import models
from maskhub.entities.subassembly_request.enums import Systems


@pytest.fixture
def subassembly_definition_dummy(user):
    subassembly_definition = (
        models.SubassemblyDefinition(
            name="dummy",
            description="dummy",
            purpose=Systems.pa2.value,
            creator_id=user.id,
            bom_name="dummy",
            mes_last_changed_date=datetime.utcnow(),
            last_changed_date=datetime.utcnow()
        )
    )
    models.db.session.add(subassembly_definition)
    models.db.session.commit()
    yield subassembly_definition


def test_associate_single_subassembly_definition_to_optical_path(aclient, optical_path, subassembly_definition):
    assert not optical_path.subassembly_definitions
    response = aclient.post(
        url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id),
        data={"subassembly_definition_ids": [subassembly_definition.id]},
    )
    assert response.status_code == 200

    get_response = aclient.get(url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id))
    assert len(get_response.json) == 1


def test_associate_multiple_subassembly_definitions_to_optical_path_and_delete(
    aclient, optical_path, subassembly_definition, subassembly_definition_dummy
):
    assert not optical_path.subassembly_definitions
    response = aclient.post(
        url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id),
        data={"subassembly_definition_ids": [optical_path.id for optical_path in models.SubassemblyDefinition.query.all()]},
    )
    assert response.status_code == 200

    get_response = aclient.get(url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id))
    assert len(get_response.json) == 2

    response = aclient.delete(url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id))
    assert response.status_code == 200
    assert not optical_path.subassembly_definitions


def test_invalid_subassembly_definition_ids_association_to_optical_path(aclient, optical_path):
    bad_subassembly_definition_ids = [222, 333]
    response = aclient.post(
        url_for("apiv2.opticalpaths_subassemblydefinition_association", id=optical_path.id),
        data={"subassembly_definition_ids": bad_subassembly_definition_ids},
    )
    assert response.status_code == 200

    optical_path = aclient.get(url_for("apiv2.opticalpaths", id=optical_path.id)).json[0]

    assert len(optical_path.get("subassembly_definitions")) == 0
