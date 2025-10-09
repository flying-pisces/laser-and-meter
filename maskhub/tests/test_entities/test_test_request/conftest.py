import json
from copy import deepcopy

import pytest
from flask import url_for
from flask_wtf import FlaskForm

from maskhub import models
from maskhub.models import Mask, Project, Testsite, TestRequest, Subdie
from maskhub.entities.test_request.test_request_definition import (
    DieSelection,
    Die,
    TestRequestMask,
)
from maskhub.entities.wafer_receive_request.enums import Foundries
from sqlalchemy import func


@pytest.fixture
def die_selection():
    return DieSelection(name="Custom", value=[Die(2, 1), Die(-1, 2)])


@pytest.fixture
def simple_dies(die_selection):
    return str([(2, 1), (-1, 2)])


@pytest.fixture
def material_headers():
    return [
        "Department",
        "Fab",
        "Teg",
        "Test Type",
        "Vendor Lot ID",
        "Mask",
        "Stage/Layer",
        "Lot Objective",
        "VendorName",
        "SlotNumber",
        "WaferId",
        "Split",
        "Incoming Disposition",
        "Outgoing Disposition",
        "DieLocation",
    ]


@pytest.fixture
def project(database, user):
    p = Project(
        name="Project with wafer support",
        owner_id=user.id,
    )
    database.session.add(p)
    database.session.commit()
    return p


@pytest.fixture
def testsite_without_data(database, project):
    testsite = Testsite(
        name="TestsiteWithoutTestRequestSupport",
        project_id=project.id,
    )
    database.session.add(testsite)
    database.session.commit()
    return testsite


@pytest.fixture
def testsite_with_wafer(database, user, project):
    testsite = Testsite(
        name="TestsiteWithWafer",
        project_id=project.id,
        wafer_dies=[
            {"x": 0, "y": 0, "mes_id": 1},
            {"x": 0, "y": 1, "mes_id": 2},
            {"x": 2, "y": 1, "mes_id": 3},
            {"x": -1, "y": 2, "mes_id": 4},
        ],
        die_size_x=26,
        die_size_y=33,
        die_offset_x=-1,
        die_offset_y=0,
        die_selection_presets=[
            {
                "name": "Default (2 Dies)",
                "value": [(0, 0), (1, 2)],
            }
        ],
    )
    database.session.add(testsite)
    database.session.commit()
    return testsite


@pytest.fixture
def mask_with_wafer(database, project, testsite_with_wafer):
    mask = Mask(
        name="Hulk3_TEG_QOC",
        project_id=project.id,
        testsite_id=testsite_with_wafer.id,
        is_under_active_testing=True,
        subdies=[
            Subdie(
                name="TEG_A",
                mes_id="A",
                lower_left_x=0,
                lower_left_y=0,
                length_x_um=12000,
                length_y_um=12000,
                arena_part_number="11111111",
            )
        ],
        mes_id="CaptainAmerica2",
    )
    database.session.add(mask)
    database.session.commit()
    return TestRequestMask.from_db_model(mask)


@pytest.fixture
def wafer_form_data(app, die_selection, mask_with_wafer, user, standard_test, aclient, validation_lot):
    csrf_token = FlaskForm().csrf_token.current_token
    dies = json.dumps([die.to_dict() for die in mask_with_wafer.testsite.wafer_shape.dies])
    wafer_ids = "Wafer0000001, Wafer0000002, Wafer0000003"
    vendor_lot_name = "Lot000000001"
    tracking_id = "123456"

    wrr_data = {
        "description": "A dummy description",
        "validation_lot_id": validation_lot.id,
        "estimated_arrival_date": "2025-06-25",
        "vendor_lot_name": vendor_lot_name,
        "tracking_id": tracking_id,
        "foundry": Foundries.ligentec.value,
        "wafer_names": wafer_ids,
    }
    _ = aclient.post(url_for("apiv2.wafer_receive_requests"), data=wrr_data)
    return {
        "csrf_token": csrf_token,
        "test_type": "Wafer",
        "overview": {
            "csrf_token": csrf_token,
            "mask_id": mask_with_wafer.id,
            "mask_name": mask_with_wafer.name,
            "name": user.username,
            "department": "A",
            "priority": "Medium",
            "needed_by_date": None,
            "description": "Best",
        },
        "run_name": None,
        "test_details": {
            "csrf_token": csrf_token,
            "test_type": "Custom",
            "test_subtype": "Fast Special Test",
            "standard_device_list": standard_test.name + " (#" + str(standard_test.id) + ")",
            "custom_device_list": None,
            "test_instructions": None,
            "test_goal": "Screening - System Build",
        },
        "material_details": {
            "csrf_token": csrf_token,
            "arrival": "2023-02-05",
            "tracking_id": tracking_id,
            "fab_id": "C",
            "validation_lot_id": validation_lot.id,
            "lot_description": validation_lot.name,
            "lot_id": vendor_lot_name,
            "wafer_id": wafer_ids,
            "die_offset": '{"x": -1.0, "y": 0.0}',
            "die_size": '{"x": 26.0, "y": 33.0}',
            "die_selection": json.dumps(die_selection.to_ui_dict()),
            "dies": dies,
        },
    }


@pytest.fixture
def wafer_test_request(database, wafer_form_data, mask_with_wafer, user):
    request = TestRequest(
        updated=func.now(),
        mask_id=mask_with_wafer.id,
        meta={
            "form_data": wafer_form_data,
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.fixture
def mask_with_manifest_test_request(database, wafer_form_data, mask, user):
    request = TestRequest(
        updated=func.now(),
        mask_id=mask.id,
        meta={
            "form_data": wafer_form_data,
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.fixture
def die_form_data(wafer_form_data, mask_with_wafer):
    die_data = deepcopy(wafer_form_data)

    die_data["test_type"] = "Die"
    die_data["test_details"]["preset_temperatures"] = [4.0, 100.0]
    die_data["test_details"]["custom_temperatures"] = "101.25, 22,33"
    die_data["material_details"]["teg_mes_id"] = mask_with_wafer.tegs[0].mes_id

    return die_data


@pytest.fixture
def testsite_without_wafer(database, user, project):
    testsite = Testsite(
        name="TestsiteWithoutWaferSupport",
        project_id=project.id,
    )
    database.session.add(testsite)
    database.session.commit()
    return testsite


@pytest.fixture
def mask_without_wafer(database, project, testsite_without_wafer):
    mask = Mask(
        name="COAX2",
        project_id=project.id,
        testsite_id=testsite_without_wafer.id,
        is_under_active_testing=True,
        subdies=[
            Subdie(
                name="TEG_A",
                mes_id="A",
                lower_left_x=0,
                lower_left_y=0,
                length_x_um=12000,
                length_y_um=12000,
                arena_part_number="11111111",
            )
        ],
        mes_id="CaptainAmerica",
    )
    database.session.add(mask)
    database.session.commit()
    return TestRequestMask.from_db_model(mask)


@pytest.fixture
def form_data_without_wafer(mask_without_wafer, die_form_data):
    form_data = deepcopy(die_form_data)

    form_data["overview"]["mask_id"] = mask_without_wafer.id
    form_data["overview"]["mask_name"] = mask_without_wafer.name
    form_data["material_details"]["teg_mes_id"] = mask_without_wafer.tegs[0].mes_id
    form_data["material_details"]["die_count"] = 2
    form_data["material_details"].pop("dies")
    form_data["material_details"].pop("die_size")
    form_data["material_details"].pop("die_offset")
    form_data["material_details"].pop("die_selection")

    return form_data


@pytest.fixture
def first_testrequest(user, mask):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        mask_id=mask.id,
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def second_testrequest(user, mask):
    request = models.TestRequest(
        updated=func.now(),
        status="test_queue",
        mask_id=mask.id,
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def third_testrequest(user, mask):
    request = models.TestRequest(
        updated=func.now(),
        status="completed",
        mask_id=mask.id,
        meta={
            "form_data": "",
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def die_testrequest(user, mask, form_data_without_wafer):
    request = models.TestRequest(
        updated=func.now(),
        status="completed",
        mask_id=mask.id,
        meta={
            "form_data": form_data_without_wafer,
        },
        requestor=user,
    )
    models.db.session.add(request)
    models.db.session.commit()
    yield request


@pytest.fixture
def wafer_optical_test_request(database, wafer_form_data, mask_with_wafer, user):
    wafer_form_data["test_details"]["test_type"] = "Optical"
    request = TestRequest(
        updated=func.now(),
        mask_id=mask_with_wafer.id,
        meta={
            "form_data": wafer_form_data,
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request


@pytest.fixture
def wafer_electrical_test_request(database, wafer_form_data, mask_with_wafer, user):
    wafer_form_data["test_details"]["test_type"] = "Electrical"
    request = TestRequest(
        updated=func.now(),
        mask_id=mask_with_wafer.id,
        meta={
            "form_data": wafer_form_data,
        },
        requestor=user,
    )
    database.session.add(request)
    database.session.commit()
    return request
