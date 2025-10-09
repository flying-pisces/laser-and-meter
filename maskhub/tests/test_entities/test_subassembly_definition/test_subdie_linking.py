from flask import url_for
from maskhub import models
from werkzeug.datastructures import MultiDict
from maskhub.entities.subassembly_request.enums import Systems


def test_create_subassembly_definition_and_subdie_linkage_on_new(client, mocker, user, subdie, ignored_csrf):
    mocker.patch("maskhub.entities.subassembly_definition.frontend.get_current_user", return_value=user)
    assert models.SubassemblyDefinition.query.count() == 0

    form_data = MultiDict(
        [
            ("name", "dummyname"),
            ("description", "dummydescription"),
            ("purpose", Systems.pa2.value),
        ]
        + [("subdie_id-0-subdie_id", subdie.id), ("subdie_id-0-quantity", 1)]
    )
    response = client.post(url_for("frontend.subassemblydefinition_new"), data=form_data, follow_redirects=True)
    assert response.status_code == 200

    subassembly_definition = models.SubassemblyDefinition.query.get(1)
    assert subassembly_definition is not None
    assert len(subassembly_definition.subdies) == 1
    assert subassembly_definition.subdies[0].id == subdie.id


def test_create_subassembly_definition_and_multiple_subdie_linkage_on_new(client, mocker, user, subdie, subdie_dummy, ignored_csrf):
    mocker.patch("maskhub.entities.subassembly_definition.frontend.get_current_user", return_value=user)
    assert models.SubassemblyDefinition.query.count() == 0

    form_data = MultiDict(
        [
            ("name", "dummyname"),
            ("description", "dummydescription"),
            ("purpose", Systems.pa2.value),
        ]
        + [
            ("subdie_id-0-subdie_id", subdie.id),
            ("subdie_id-0-quantity", 1),
            ("subdie_id-1-subdie_id", subdie_dummy.id),
            ("subdie_id-1-quantity", 2),
        ]
    )
    response = client.post(url_for("frontend.subassemblydefinition_new"), data=form_data, follow_redirects=True)
    assert response.status_code == 200

    subassembly_definition = models.SubassemblyDefinition.query.get(1)
    assert subassembly_definition is not None
    assert len(subassembly_definition.subdies) == 2


def test_update_subassembly_definition_subdie_linking(client, mocker, user, subdie, subdie_dummy, ignored_csrf):
    mocker.patch("maskhub.entities.subassembly_definition.frontend.get_current_user", return_value=user)
    assert models.SubassemblyDefinition.query.count() == 0

    create_form_data = MultiDict(
        [
            ("name", "dummyname"),
            ("description", "dummydescription"),
            ("purpose", Systems.pa2.value),
        ]
        + [
            ("subdie_id-0-subdie_id", subdie.id),
            ("subdie_id-0-quantity", 1),
            ("subdie_id-1-subdie_id", subdie_dummy.id),
            ("subdie_id-1-quantity", 2),
        ]
    )
    response = client.post(url_for("frontend.subassemblydefinition_new"), data=create_form_data, follow_redirects=True)
    assert response.status_code == 200

    subassembly_definition = models.SubassemblyDefinition.query.get(1)

    edit_form_data = MultiDict(
        [
            ("name", "dummyname2"),
            ("description", "dummydescription2"),
        ]
        + [("subdie_id-0-subdie_id", subdie.id)]
    )
    response = client.post(
        url_for("frontend.subassemblydefinition_edit", subassemblydefinition_id=subassembly_definition.id),
        data=edit_form_data,
        follow_redirects=True,
    )
    assert response.status_code == 200

    models.db.session.refresh(subassembly_definition)
    assert len(subassembly_definition.subdies) == 1
    assert subassembly_definition.subdies[0].id == subdie.id

    edit_form_data = MultiDict(
        [
            ("name", "dummyname2"),
            ("description", "dummydescription2"),
            ("", ""),
        ]
    )
    response = client.post(
        url_for("frontend.subassemblydefinition_edit", subassemblydefinition_id=subassembly_definition.id),
        data=edit_form_data,
        follow_redirects=True,
    )
    assert response.status_code == 200

    models.db.session.refresh(subassembly_definition)
    assert len(subassembly_definition.subdies) == 0


def test_only_subdies_that_exist_are_linked(client, mocker, user, subdie, subdie_dummy, ignored_csrf):
    mocker.patch("maskhub.entities.subassembly_definition.frontend.get_current_user", return_value=user)
    assert models.SubassemblyDefinition.query.count() == 0

    form_data = MultiDict(
        [
            ("name", "dummyname"),
            ("description", "dummydescription"),
            ("purpose", Systems.pa2.value),
        ]
        + [("subdie_id-0-subdie_id", subdie.id), ("subdie_id-0-quantity", 1), ("subdie_id-1-subdie_id", 9999), ("subdie_id-1-quantity", 2)]
    )
    response = client.post(url_for("frontend.subassemblydefinition_new"), data=form_data, follow_redirects=True)
    assert response.status_code == 200

    subassembly_definition = models.SubassemblyDefinition.query.get(1)
    assert subassembly_definition is not None
    assert len(subassembly_definition.subdies) == 1
    assert subassembly_definition.subdies[0].id == subdie.id

    edit_form_data = MultiDict(
        [
            ("name", "dummyname2"),
            ("description", "dummydescription2"),
        ]
        + [("subdie_id-0-subdie_id", 9999)]
    )
    response = client.post(
        url_for("frontend.subassemblydefinition_edit", subassemblydefinition_id=subassembly_definition.id),
        data=edit_form_data,
        follow_redirects=True,
    )
    assert response.status_code == 200

    models.db.session.refresh(subassembly_definition)
    assert len(subassembly_definition.subdies) == 0
