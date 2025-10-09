import pytest
from flask import url_for
from maskhub import models


@pytest.fixture
def optical_path_dummy():
    optical_path = models.OpticalPath(name="dummy")
    models.db.session.add(optical_path)
    models.db.session.commit()
    yield optical_path


def test_associate_single_optical_path_to_subassembly_definition(aclient, subassembly_definition, optical_path):
    assert not subassembly_definition.optical_paths
    response = aclient.post(
        url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id),
        data={"optical_path_ids": [optical_path.id]},
    )
    assert response.status_code == 200

    get_response = aclient.get(url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id))
    assert len(get_response.json) == len(subassembly_definition.optical_paths) == 1


def test_associate_multiple_optical_paths_to_subassembly_definition_and_delete(
    aclient, subassembly_definition, optical_path, optical_path_dummy
):
    assert not subassembly_definition.optical_paths
    response = aclient.post(
        url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id),
        data={"optical_path_ids": [optical_path.id for optical_path in models.OpticalPath.query.all()]},
    )
    assert response.status_code == 200

    get_response = aclient.get(url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id))
    assert len(get_response.json) == len(subassembly_definition.optical_paths) == 2

    response = aclient.delete(url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id))
    assert response.status_code == 200
    assert not subassembly_definition.optical_paths


def test_invalid_optical_path_ids_association_to_subassembly_definition(aclient, subassembly_definition):
    bad_optical_path_ids = [222, 333]
    response = aclient.post(
        url_for("apiv2.subassemblydefinitions_opticalpath_association", id=subassembly_definition.id),
        data={"optical_path_ids": bad_optical_path_ids},
    )
    assert response.status_code == 200

    subassembly_definition = aclient.get(url_for("apiv2.subassemblydefinitions", id=subassembly_definition.id)).json[0]

    assert len(subassembly_definition.get("optical_paths")) == 0
