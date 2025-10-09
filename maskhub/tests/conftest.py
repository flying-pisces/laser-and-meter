"""
Pytest configuration for testing Maskhub
"""

import boto3
import io
import json
import jwt
import os
import uuid
import maskhub.entities.subassembly_test_request.enums as subassembly_test_request_enums
import pytest
import tempfile
import unittest

from flask import current_app, request, url_for
from maskhub import create_app
from maskhub import models
from maskhub import populator
from maskhub.core.auth.access import roles
from maskhub.core.aws import get_queue_name
from maskhub.core.configs import AWS_REGION
from maskhub.core.cloud_jobs.tracking import submit_and_get_cloud_job_id
from maskhub.entities.metrology_request.utils import create_metrology_step
from maskhub.core.associations import associate_dependents_to_reference_model
from maskhub.entities.subassembly_request.enums import SubassemblyProcess, Systems
from maskhub.entities.mask.frontend import mask_gds, mask_manifest, mask_analysis_config
from maskhub.entities.attachment.frontend import create_attachments
from maskhub.entities.circuit.types import CircuitTypes
from maskhub.entities.measurement.save import save
from maskhub.entities.validation_lot.enums import WaferTypes
from maskhub.entities.wafer_receive_request.enums import Foundries

from moto import mock_aws
from pathlib import Path
from PIL import Image
from sqlalchemy import create_engine, func, insert
from tests import TEST_DATA_PATH
from werkzeug.datastructures import MultiDict, FileStorage

USER_ROLES = [roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER]
SERVICE_ROLES = [roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER]


@pytest.fixture(scope="module")
def app():
    """Fixture for the main application"""
    with unittest.mock.patch.dict("os.environ", {"MASKHUB_CONFIG": "maskhub/core/configs/testing.toml"}):
        return create_app()


@pytest.fixture(autouse=True)
def auto_mock_mes_queries(mocker):
    mocker.patch("maskhub.mes.queries.execute_mes_query")


@pytest.fixture()
def database(app):
    """Fixture for an in-memory database"""
    models.db.app = app
    with app.app_context():
        models.db.create_all()
        yield models.db
    models.db.drop_all()


@pytest.fixture()
def jwt_user():
    """Fixture for a dummy JWT user token"""
    user = dict(roles=USER_ROLES, username="testuser@psiquantum.com")
    return jwt.encode(user, current_app.config["SECRET_KEY"], algorithm="HS256")


@pytest.fixture()
def other_jwt_user():
    """Fixture for a dummy JWT user token"""
    user = dict(roles=USER_ROLES, username="ignoreduser@psiquantum.com")
    return jwt.encode(user, current_app.config["SECRET_KEY"], algorithm="HS256")


@pytest.fixture()
def jwt_service():
    """Fixture for a dummy JWT service token"""
    user = dict(roles=SERVICE_ROLES, username="testservice@psiquantum.com")
    return jwt.encode(user, current_app.config["SECRET_KEY"], algorithm="HS256")


@pytest.fixture()
def user(database, jwt_user):
    # Main database user - aclient jwt is this user
    user = models.MaskhubUser(
        username="testuser@psiquantum.com",
        name="Pytest User",
        jwt=jwt_user,
        service_account=False,
        last_login=func.now(),
    )
    database.session.add(user)
    database.session.commit()
    return user


@pytest.fixture()
def other_user(database, other_jwt_user):
    # Another user to test with
    user = models.MaskhubUser(
        username="ignoreduser@psiquantum.com",
        name="Other Pytest User",
        jwt=other_jwt_user,
        service_account=False,
        last_login=func.now(),
    )
    database.session.add(user)
    database.session.commit()
    return user


@pytest.fixture()
def aclient(client, jwt_user, user, database, mocker):
    """Fixture for a pre-authenticated API client"""

    with client.session_transaction() as session:
        session["user"] = {"preferred_username": user.username}
        session["roles"] = USER_ROLES

    class AuthenticatedClient(object):
        def __init__(self, client, jwt_user):
            self.client = client
            self.token = jwt_user

        def call(self, method, endpoint, **kwargs):
            method = getattr(self.client, method)
            return method(endpoint, headers={"X-API-KEY": self.token}, **kwargs)

        def get(self, endpoint, **kwargs):
            return self.call("get", endpoint, **kwargs)

        def post(self, endpoint, **kwargs):
            return self.call("post", endpoint, **kwargs)

        def put(self, endpoint, **kwargs):
            return self.call("put", endpoint, **kwargs)

        def delete(self, endpoint, **kwargs):
            return self.call("delete", endpoint, **kwargs)

    return AuthenticatedClient(client, jwt_user)


@pytest.fixture()
def ignored_csrf(mocker):
    mocker.patch("flask_wtf.csrf.validate_csrf", return_value=None)


@pytest.fixture()
def teststation():
    """Get a teststation to play with"""
    teststation = models.TestStation(name="teststation_1")
    teststation.spc_days_overdue = -2
    models.db.session.add(teststation)
    models.db.session.commit()
    yield teststation


@pytest.fixture()
def project(user):
    project = models.Project(name="testproject", is_protected=False, owner_id=user.id)
    models.db.session.add(project)
    models.db.session.commit()
    yield project


@pytest.fixture()
def testsite(project):
    data = {
        "name": f"testsite_{project.id}",
        "project_id": project.id,
        "wafer_dies": [
            {"x": 0, "y": 0, "mes_id": 1},
            {"x": 0, "y": 1, "mes_id": 2},
            {"x": 2, "y": 1, "mes_id": 3},
            {"x": -1, "y": 2, "mes_id": 4},
        ],
        "die_size_x": "26",
        "die_size_y": "33",
        "die_offset_x": "-1",
        "die_offset_y": "0",
        "die_selection_presets": [
            {
                "name": "Default (2 Dies)",
                "value": [(0, 0), (2, 1)],
            }
        ],
    }
    testsite = models.Testsite(**data)
    models.db.session.add(testsite)
    models.db.session.commit()
    yield testsite


@pytest.fixture()
def testsite_with_empty_coords(project):
    data = {
        "name": f"testsite_{project.id}",
        "project_id": project.id,
        "wafer_dies": [],
        "die_size_x": "26",
        "die_size_y": "33",
        "die_offset_x": "-1",
        "die_offset_y": "0",
        "die_selection_presets": [],
    }
    testsite = models.Testsite(**data)
    models.db.session.add(testsite)
    models.db.session.commit()
    yield testsite


@pytest.fixture()
def dataset(project, user):
    dataset = models.DataSet(name="testdataset", project_id=project.id, owner_id=user.id)
    models.db.session.add(dataset)
    models.db.session.commit()
    return dataset


@pytest.fixture()
def run(project, testrequest):
    run = models.Run(project_id=project.id, test_request_id=testrequest.id, name="testrun")
    models.db.session.add(run)
    models.db.session.commit()
    yield run


@pytest.fixture()
def mask_empty_no_testsite(project):
    mask = models.Mask(project_id=project.id, name="testmask_no_testsite")
    models.db.session.add(mask)
    models.db.session.commit()
    yield mask


@pytest.fixture()
def mask_empty(project, testsite):
    mask = models.Mask(
        project_id=project.id,
        name="testmask",
        testsite_id=testsite.id,
    )
    models.db.session.add(mask)
    models.db.session.commit()
    yield mask


@pytest.fixture()
def validation_lot(mask_empty):
    validation_lot = models.ValidationLot(
        mask_id=mask_empty.id,
        name="validation_lot_1",
        box_thickness_um=10,
        tox_thickness_um=15,
        wafer_type=WaferTypes.full_flow.value,
        expected_number_of_wafers=5,
        estimated_arrival_date=func.now(),
    )
    models.db.session.add(validation_lot)
    models.db.session.commit()
    yield validation_lot


@pytest.fixture()
def wafer_receive_request(validation_lot, lot, wafer, user):
    wafer_receive_request = models.WaferReceiveRequest(
        validation_lot_id=validation_lot.id,
        vendor_lot_name=lot.name,
        estimated_arrival_date=func.now(),
        foundry=Foundries.skywater.value,
        tracking_id="123456789",
        wafers=[wafer],
        maskhub_user_id=user.id,
    )
    models.db.session.add(wafer_receive_request)
    models.db.session.commit()
    yield wafer_receive_request


@pytest.fixture()
def subdie(mask_empty):
    subdie = models.Subdie(
        name="Subdie Name",
        description="this is a subdie description",
        mes_id="A",
        lower_left_x=0,
        lower_left_y=0,
        length_x_um=12000,
        length_y_um=12000,
        arena_part_number="11111111",
        mask_id=mask_empty.id,
    )
    models.db.session.add(subdie)
    models.db.session.commit()
    yield subdie


@pytest.fixture
def port(subdie):
    port = models.Port(
        name="Port Name",
        port_group_name="Group Port Name",
        x=0,
        y=0,
        subdie_id=subdie.id,
    )
    models.db.session.add(port)
    models.db.session.commit()
    yield port


@pytest.fixture
def fiber_array_unit():
    fau = models.FiberArrayUnit(
        fau_model="Model",
        part_number="part_number",
        description="FAU description",
    )
    models.db.session.add(fau)
    models.db.session.commit()
    yield fau


@pytest.fixture
def fiber(fiber_array_unit):
    fiber = models.Fiber(
        channel="1",
        connector_index="A",
        fiber_in_connector_index="A",
        ribbon_index="A",
        fiber_in_ribbon_index="A",
        connector_type="connector_type",
        fau_id=fiber_array_unit.id,
    )
    models.db.session.add(fiber)
    models.db.session.commit()
    yield fiber


@pytest.fixture
def subassembly_definition(user):
    subassembly_definition = models.SubassemblyDefinition(
        name="SAD-1",
        description="SAD",
        purpose=Systems.pa2.value,
        creator_id=user.id,
        bom_name="0833-0001-22",
        workflow_name="SA-011-EC[F1-C1]",
        mes_last_changed_date=func.now(),
        last_changed_date=func.now(),
    )
    models.db.session.add(subassembly_definition)
    models.db.session.commit()
    yield subassembly_definition


@pytest.fixture
def subassembly_request(user, subassembly_definition):
    subassembly_request = models.SubassemblyRequest(
        name="SAR-1",
        description="A description for this SAR",
        quantity=3,
        subassembly_definition_id=subassembly_definition.id,
        validation_lot_name="VTP-2",
        system=Systems.gen_0_alpha.value,
        subassembly_process=SubassemblyProcess.room_temperature.value,
        chip_selector_id=user.id,
        maskhub_user_id=user.id,
        updated_maskhub_user_id=user.id,
    )
    models.db.session.add(subassembly_request)
    models.db.session.commit()
    yield subassembly_request


@pytest.fixture
def subassembly(subassembly_request):
    subassembly = models.Subassembly(
        container_id="0004108000002152",
        container_name="SA-SAR-1-1",
        product_name="0833-0001-22",
        mes_last_changed_date=func.now(),
        last_changed_date=func.now(),
        subassembly_request_id=subassembly_request.id,
    )
    models.db.session.add(subassembly)
    models.db.session.commit()
    yield subassembly


@pytest.fixture
def subassembly_test_request(user, subassembly):
    subassembly_test_request = models.SubassemblyTestRequest(
        priority=subassembly_test_request_enums.Priorities.low.value,
        test_objective="An objective for this subassembly test request",
        test_instructions="Instructions for the test to be performed.",
        maskhub_user_id=user.id,
        updated_maskhub_user_id=user.id,
        status=subassembly_test_request_enums.Statuses.to_review.value,
    )
    models.db.session.add(subassembly_test_request)
    models.db.session.flush()
    association_rows = [{"dependent_model": models.Subassembly, "dependent_ids": [subassembly.id]}]
    associate_dependents_to_reference_model(subassembly_test_request, association_rows)
    yield subassembly_test_request


@pytest.fixture
def box(user, subassembly):
    box = models.Box(
        name="PytestValdiationBox",
        description="pytest box instance",
        maskhub_user_id=user.id,
        updated_maskhub_user_id=user.id,
        meta={},
        arena_part_number="XXX-XXXX-XX",
    )
    models.db.session.add(box)
    models.db.session.flush()
    insert_row = [{"box_id": box.id, "subassembly_id": subassembly.id}]
    insert_statement = insert(models.box_subassembly_association).values(insert_row)
    models.db.session.execute(insert_statement)
    models.db.session.commit()
    yield box


@pytest.fixture
def optical_path():
    optical_path = models.OpticalPath(
        name="Optical Path",
        description="this is an optical path",
    )
    models.db.session.add(optical_path)
    models.db.session.commit()
    yield optical_path


@pytest.fixture
def optical_path_subassembly_definition_link(subassembly_definition, optical_path):
    association_rows = [{"dependent_model": models.SubassemblyDefinition, "dependent_ids": [subassembly_definition.id]}]
    associate_dependents_to_reference_model(optical_path, association_rows)


@pytest.fixture()
def mask(mask_empty):
    request.method = "POST"

    request.files = {"gds": open(TEST_DATA_PATH / "example.gds", "rb")}
    setattr(request.files.get("gds"), "filename", "example.gds")
    mask_gds(mask_empty.id)

    request.files = {"manifest": open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")}
    setattr(request.files.get("manifest"), "filename", "manifest.csv")
    mask_manifest(mask_empty.id)

    request.files = {"analysisconfig": open(TEST_DATA_PATH / "manifests" / "analysis_example.csv", "rb")}
    setattr(request.files.get("analysisconfig"), "filename", "analysis_example.csv")
    mask_analysis_config(mask_empty.id)

    mask = models.Mask.query.get(mask_empty.id)
    yield mask


@pytest.fixture()
def test_method():
    """Creates dummy test method"""
    test_method = models.TestMethod(
        name="Name",
        description="test method description",
        is_active=True,
        test_duration=1000,
    )
    models.db.session.add(test_method)
    models.db.session.commit()

    return test_method


@pytest.fixture()
def test_setting(test_method):
    """Creates dummy test setting"""
    test_setting = models.TestSetting(
        name="Name",
        description="test setting description",
        test_method_id=test_method.id,
        test_setting={},
        is_ready_for_test=False,
    )
    models.db.session.add(test_setting)
    models.db.session.commit()

    return test_setting


@pytest.fixture()
def device(mask):
    device = models.Device.query.filter_by(cell_id=mask.top_cell_id).one()
    device.transform_relative = [1.0, 2.0, 3.0, 4.0, 5555.5, 6666.6]
    models.db.session.commit()
    yield device


@pytest.fixture()
def device_group(user, device, test_setting):
    """Creates dummy device group"""
    device_group = models.DeviceGroup(
        name="testdevicegroup",
        description="test device group",
        type="OPCM",
        owner=user.name,
        mask_id=device.cell.mask.id,
        mask=device.cell.mask,
        test_setting_id=test_setting.id,
        test_setting=test_setting,
    )
    device_group.devices = [device]
    models.db.session.add(device_group)
    models.db.session.commit()

    return device_group


@pytest.fixture()
def standard_test(mask, device_group, teststation):
    """Creates dummy standard test"""
    standard_test = models.StandardTest(
        name="teststandardtest",
        description="Standard test description",
        device_groups=[device_group],
        mask_id=mask.id,
        mask=mask,
        compatible_stations=[teststation],
    )
    models.db.session.add(standard_test)
    models.db.session.commit()

    return standard_test


@pytest.fixture()
def second_standard_test(mask, device_group):
    """Creates second dummy standard test"""
    standard_test = models.StandardTest(
        name="teststandardtest_second",
        description="Standard test description",
        device_groups=[device_group],
        mask_id=mask.id,
        mask=mask,
    )
    models.db.session.add(standard_test)
    models.db.session.commit()

    return standard_test


@pytest.fixture(scope="function")
def runfile(aclient, database, standard_test):
    """Adds dummy por standard test runfile to standard test"""

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfile.xlsx")
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (runfile_filename, "runfile")},
    )
    standard_test_runfile = models.StandardTestRunFile.query.get(standard_test.runfile[0].id)
    standard_test_runfile.is_por = True
    standard_test_runfile.test_duration = 10
    models.db.session.add(standard_test_runfile)
    models.db.session.commit()

    return standard_test.runfile[0]


@pytest.fixture()
def test_request_group(other_user):
    """Get a test request group to play with"""
    test_request_group = models.TestRequestGroup(
        name="test_request_group_name",
        description="description",
        user_id=other_user.id,
    )
    models.db.session.add(test_request_group)
    models.db.session.commit()

    yield test_request_group


@pytest.fixture()
def testrequest():
    """Get a testrequest to test with"""
    filename = TEST_DATA_PATH / "request.json"
    with open(filename, "rb") as f:
        testrequest = models.TestRequest(**json.loads(f.read())[0])

    models.db.session.add(testrequest)
    models.db.session.commit()
    yield testrequest


@pytest.fixture()
def lot(project):
    """Post a project lot - needed for measurement"""
    args = dict(name="testlot", project_id=project.id)
    lot = models.Lot(**args)
    models.db.session.add(lot)
    models.db.session.commit()
    return lot


@pytest.fixture()
def wafer(lot):
    """Post a lot wafer - needed for measurement"""
    meta = (json.dumps({"wafer details": {"name": "wafer1", "type": "Silicon"}}),)
    args = dict(name="testwafer", lot_id=lot.id, meta=meta)
    wafer = models.Wafer(**args)
    models.db.session.add(wafer)
    models.db.session.commit()
    yield wafer


@pytest.fixture()
def die(wafer):
    """Post a die on the wafer - needed for measurement"""
    x, y = 0, 0
    meta = (json.dumps({"die details": {"name": "die1", "type": "edge"}}),)
    args = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id, meta=meta)
    die = models.Die(**args)
    models.db.session.add(die)
    models.db.session.commit()
    yield die


@pytest.fixture()
def spectrum():
    """Get a spectrum to test with"""
    filename = TEST_DATA_PATH / "measurements" / "spectrum_with_test_meta.json"
    with open(filename, "r") as f:
        data_dic = {}
        data_dic["data"] = json.load(f)["data"]
        output = io.BytesIO(json.dumps(data_dic).encode())
        output.filename = "spectrum.json"
        return output


@pytest.fixture()
def spectrum_copy(app):
    """Get a copy of the spectrum to test with"""
    filename = TEST_DATA_PATH / "measurements" / "spectrum_with_test_meta.json"
    with open(filename, "r") as f:
        data_dic = {}
        data_dic["data"] = json.load(f)["data"]
        output = io.BytesIO(json.dumps(data_dic).encode())
        output.filename = "spectrum.json"
        return output


@pytest.fixture()
def spectrum_parquet():
    filename = TEST_DATA_PATH / "measurements" / "spectrum.parquet"
    with open(filename, "rb") as f:
        output = io.BytesIO(f.read())
        output.filename = "spectrum.parquet"
        return output


@pytest.fixture()
def measurement(run, die, device, spectrum, teststation, mocker):
    """Get a measurement to test with"""
    data = dict(
        type="spectrum",
        device_id=device.id,
        devices=[device],
        die_id=die.id,
        dies=[die],
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        teststation_id=teststation.id,
        idempotency_hash=1,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.flush()

    request.method = "POST"
    data = spectrum
    request.files = {"data": data}
    setattr(request.files.get("data"), "filename", "data.json")
    save(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def subassembly_measurement(run, subassembly, spectrum, mocker):
    data = dict(
        type="spectrum",
        subassembly_id=subassembly.id,
        subassemblies=[subassembly],
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        idempotency_hash=1,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.flush()

    request.method = "POST"
    data = spectrum
    request.files = {"data": data}
    setattr(request.files.get("data"), "filename", "data.json")
    save(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def optical_path_measurement(
    run,
    subassembly,
    optical_path,
    optical_path_subassembly_definition_link,
    spectrum,
    mocker,
):
    data = dict(
        type="spectrum",
        subassembly_id=subassembly.id,
        subassemblies=[subassembly],
        optical_path_id=optical_path.id,
        optical_paths=[optical_path],
        run_id=run.id,
        sequence=1,
        test_meta={"test_station_metadata": {"measurement_status": 1}},
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
        idempotency_hash=1,
        format="json",
    )
    measurement = models.Measurement(**data)
    models.db.session.add(measurement)
    models.db.session.flush()

    request.method = "POST"
    data = spectrum
    request.files = {"data": data}
    setattr(request.files.get("data"), "filename", "data.json")
    save(measurement)
    models.db.session.commit()
    yield measurement


@pytest.fixture()
def heuristic():
    heuristic = models.Heuristic(
        name="TestHeuristic",
        message="Something passed",
        function="measurement_status",
        criteria=dict(type="spectrum"),
        parameters=dict(),
    )
    models.db.session.add(heuristic)
    models.db.session.commit()
    yield heuristic


@pytest.fixture(scope="function")
def measurement_analysis(aclient, measurement):
    """Get an analysis that was run on the measurement level"""
    data = dict(
        ids=[measurement.id],
        parameters=json.dumps({"col_name": "wavelength_m", "device_group_names": ["ALL"]}),
    )

    return aclient.post(
        url_for(
            "apiv2.analysis_batch",
            function_name="device_group_column_mean",
            target_model="measurement",
        ),
        data=data,
    )


@pytest.fixture()
def circuit(subdie):
    """Get a circuit to test with"""
    args = dict(name="circuit_1", subdie_id=subdie.id, circuit_type=CircuitTypes.mzi.value)
    circuit = models.Circuit(**args)
    models.db.session.add(circuit)
    models.db.session.commit()
    yield circuit


@pytest.fixture()
def coord_radius_map(database):
    _coord_radius_map = models.CoordRadiusMap(
        name="Name",
        num_indices=1,
        meta=[
            {
                "die": [1],
                "x_mm": 0.0,
                "y_mm": 0.0,
                "radius_mm": 0.0,
            },
            {
                "die": [2],
                "x_mm": 3.0,
                "y_mm": 4.0,
                "radius_mm": 5.0,
            },
            {
                "die": [3],
                "x_mm": 5.0,
                "y_mm": 12.0,
                "radius_mm": 13.0,
            },
        ],
    )
    models.db.session.add(_coord_radius_map)
    models.db.session.commit()
    yield _coord_radius_map


@pytest.fixture()
def metrology_request_die_association(die, metrology_request, coord_radius_map):
    metrology_request_die_association = models.MetrologyRequestDieAssociation(
        die_id=die.id,
        subdie_mes_id="A",
        metrology_request_id=metrology_request.id,
        coord_radius_map_id=coord_radius_map.id,
        coord_radius_map_die_x=coord_radius_map.meta[0]["die"][0],
        coord_radius_map_die_y=coord_radius_map.meta[0]["die"][1] if len(coord_radius_map.meta[0]["die"]) > 1 else None,
    )
    models.db.session.add(metrology_request_die_association)
    models.db.session.commit()
    yield metrology_request_die_association


@pytest.fixture()
def sample_tiff() -> io.BytesIO:
    image = Image.new("RGB", (100, 100), color="blue")
    tiff_image_io = io.BytesIO()
    image.save(tiff_image_io, format="TIFF")
    tiff_image_io.seek(0)
    return tiff_image_io


@pytest.fixture()
def sample_json() -> io.BytesIO:
    sample_data = {"name": "Sample", "type": "Example", "items": [1, 2, 3, 4, 5]}
    json_data = json.dumps(sample_data)
    json_bytes_io = io.BytesIO(json_data.encode("utf-8"))
    json_bytes_io.seek(0)
    return json_bytes_io


@pytest.fixture()
def project_attachment(project, user, sample_tiff, mocker):
    mocker.patch("maskhub.entities.attachment.crud.get_current_user", return_value=user)

    return _create_attachment_helper(
        sample_tiff,
        "sample.tiff",
        "image/tiff",
        "project_tiff",
        models.Project.model_name,
        project.id,
    )


@pytest.fixture()
def mask_attachment(user, sample_json, mocker, mask):
    mocker.patch("maskhub.entities.attachment.crud.get_current_user", return_value=user)
    return _create_attachment_helper(
        sample_json,
        "sample.json",
        "application/json",
        "mask_json",
        models.Mask.model_name,
        mask.id,
    )


@pytest.fixture()
def metrology_station(database):
    _station = models.MetrologyStation(name="MyStation")
    database.session.add(_station)
    database.session.commit()
    yield _station


@pytest.fixture()
def metrology_step(metrology_request, metrology_station):
    return create_metrology_step(
        recipe="",
        instruction="",
        status_code=models.MetrologyTestStatusCode.waiting_for_wafer_test.value,
        metrology_request_id=metrology_request.id,
        station_name=metrology_station.name,
    )


@pytest.fixture()
def metrology_request(database):
    _metrology_request = models.MetrologyRequest(
        request_name="request",
        wafer_name="WAFERWAFER",
        priority=1,
        status_code=models.MetrologyTestStatusCode.completed.value,
    )
    models.db.session.add(_metrology_request)
    models.db.session.commit()
    yield _metrology_request


@pytest.fixture
def mock_metrology_s3(mocker):
    """Pre-populates the database with mock data"""
    mocker.patch(
        "maskhub.entities.metrology_request.s3.get_s3_client",
        return_value=__MockS3Client(),
    )
    mocker.patch("maskhub.entities.metrology_data.apiv2.trigger_measurement_data_parsing")


@pytest.fixture()
def logs_client(app):
    with mock_aws():
        client = boto3.client("logs", region_name=AWS_REGION)

    return client


@pytest.fixture()
def sqs_client(app):
    with mock_aws():
        client = boto3.client("sqs", region_name=AWS_REGION)

    return client


@pytest.fixture()
def sqs_resource(app):
    with mock_aws():
        resource = boto3.resource("sqs", region_name=AWS_REGION)

    return resource


@pytest.fixture
def queue_name():
    return str(uuid.uuid4())


@pytest.fixture
def test_queue(sqs_client, sqs_resource, queue_name):
    with mock_aws():
        formatted_queue_name = get_queue_name(queue_name, current_app.config["ENVIRONMENT"])
        response = sqs_client.create_queue(QueueName=formatted_queue_name)

        yield sqs_resource.Queue(response["QueueUrl"])


@pytest.fixture
def cloud_job(user):
    data = {
        "job_type": "Storage",
        "target_model": models.Mask.model_name,
        "name": "TestStorageJob",
        "submitter_id": user.id,
    }
    submit_and_get_cloud_job_id(data)
    return models.CloudJob.query.one()


@pytest.fixture(scope="session")
def populated_database_location():
    return tempfile.mkdtemp()


@pytest.fixture(scope="session")
def populated_db_file(populated_database_location):
    return Path(populated_database_location) / "maskhub.db"


@pytest.fixture
def populated(aclient, user, mock_metrology_s3, populated_database_location, populated_db_file):
    if not any(Path(populated_database_location).iterdir()):
        populator.populate(pytest_client=aclient)
        _save_populated_database_to_location(populated_db_file)
    else:
        _load_populated_database_from_location(populated_db_file)


def _save_populated_database_to_location(db_file: Path) -> None:
    file_engine = create_engine(f"sqlite:///{Path(db_file).resolve()}")
    models.db.metadata.create_all(bind=file_engine)

    sa_conn = models.db.engine.connect()
    file_conn = file_engine.raw_connection()
    sa_conn.connection.connection.backup(file_conn.connection)
    file_conn.close()
    file_engine.dispose()


def _load_populated_database_from_location(db_file: Path) -> None:
    file_engine = create_engine(f"sqlite:///{db_file}")
    file_conn = file_engine.raw_connection()
    sa_conn = models.db.engine.connect()
    file_conn.backup(sa_conn.connection.connection)
    file_conn.close()
    file_engine.dispose()


class __MockS3Client:
    def get_object(self, **kwargs):
        return {"Body": None}

    def list_objects(self, **kwargs):
        return {"Body": None}


def _create_attachment_helper(
    file_stream: io.BytesIO,
    filename: str,
    content_type: str,
    name: str,
    target_model_name: str,
    target_model_id: int,
) -> models.Attachment:
    file_data = FileStorage(stream=file_stream, filename=filename, content_type=content_type)
    files_data = MultiDict([("files", file_data)])

    form_data = MultiDict(
        [
            ("name", name),
            ("target_model_name", target_model_name),
            ("target_model_id", target_model_id),
        ]
    )

    request.method = "POST"
    request.form = form_data
    request.files = files_data
    attachments = create_attachments()

    return attachments[0]


@pytest.fixture
def chip(subassembly, die, subdie):
    chip = models.Chip(
        name=f"{die.wafer.name}.{die.x}.{die.y}.{subdie.mes_id}",
        description="This is a chip description",
        subassembly_id=subassembly.id,
        die_id=die.id,
        subdie_id=subdie.id,
        status="Issued",
    )
    models.db.session.add(chip)
    models.db.session.commit()
    yield chip
