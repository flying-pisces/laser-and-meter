import os
import io
import pytest
import jwt
import json
import unittest

from datetime import datetime

from flask import current_app, url_for
from maskhub import create_app
from maskhub import models
from maskhub.entities.layermap import defaults
from maskhub.core.auth.access import roles
from tests import TEST_DATA_PATH


TEST_DATA = {
    "example": {
        "gds": "example.gds",
        "manifest": "manifests/example.csv",
        "analysis_config": "manifests/analysis_example.csv",
        "runfile": "runfile.xlsx",
    },
    "example_json": {
        "gds": "example.gds",
        "manifest": "manifests/example.json",
        "analysis_config": "manifests/analysis_example.csv",
        "runfile": "runfile.xlsx",
    },
    "example_gds_to_manifest": {
        "gds": "manifest_compatible.gds",
        "runfile": "runfile.xlsx",
    },
    "example_empty_analysis": {
        "analysis_config": "manifests/analysis_updated_and_deleted.csv",
    },
}


@pytest.fixture(scope="session")
def app():
    """Exposes the app"""
    with unittest.mock.patch.dict(
        "os.environ",
        {
            "MASKHUB_CONFIG": "maskhub/core/configs/testing.toml",
            "MASKHUB_DEFAULT_API_VERSION": "2",
        },
    ):
        return create_app()


@pytest.fixture(autouse=True)
def auto_mock_mes_queries(mocker):
    mocker.patch("maskhub.mes.queries.execute_mes_query")


def gds():
    """Make a GDS to test with from scratch"""
    pass


def manifest(gds):
    """Make a manifest from scratch"""
    pass


@pytest.fixture()
def database(app):
    """Exposes an in-memory database"""
    models.db.app = app
    with app.app_context():
        models.db.create_all()
        yield models.db
    models.db.drop_all()


@pytest.fixture()
def jwt_user():
    return jwt.encode(
        {
            "roles": [roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER],
            "username": "testuser@psiquantum.com",
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )


@pytest.fixture()
def jwt_service():
    return jwt.encode(
        {
            "roles": [roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER],
            "username": "testservice",
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )


@pytest.fixture()
def session(database, user):
    """Create a database session"""
    return database.session()


@pytest.fixture()
def user(database, jwt_user):
    """Create a User"""
    user = models.MaskhubUser(
        username="testuser@psiquantum.com",
        name="Test User",
        jwt=jwt_user,
        service_account=False,
        last_login=datetime.utcnow(),
    )
    database.session.add(user)
    database.session.commit()
    return user


@pytest.fixture()
def service_account(database, jwt_service):
    """Create a User"""
    service_user = models.MaskhubUser(
        username="testuser@psiquantum.com",
        jwt=jwt_service,
        service_account=False,
        last_login=datetime.utcnow(),
    )
    database.session.add(service_user)
    database.session.commit()
    return service_user


@pytest.fixture()
def spectrum(app):
    """Get a spectrum to test with"""
    filename = TEST_DATA_PATH / "measurements" / "spectrum_with_test_meta.json"
    with open(filename, "r") as f:
        data_dic = {}
        data_dic["data"] = json.load(f)["data"]
        output = io.BytesIO(json.dumps(data_dic).encode())
        output.filename = "spectrum.json"
        return output


@pytest.fixture(scope="function")
def lot(app, aclient, database, session, project):
    data = dict(name="testlot", project_id=project.id)
    lot = aclient.post(url_for("api.lots"), data=data).json
    return models.Lot.query.get(lot["id"])


@pytest.fixture(scope="function")
def wafer(aclient, lot):
    data = dict(name="testwafer", lot_id=lot.id)
    wafer = aclient.post(url_for("api.wafers"), data=data).json
    return models.Wafer.query.get(wafer["id"])


@pytest.fixture(scope="function")
def die(aclient, wafer):
    x, y = 0, 0
    data = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id)
    die = aclient.post(url_for("api.dies"), data=data).json
    return models.Die.query.get(die["id"])


@pytest.fixture(scope="function")
def second_die(aclient, wafer):
    """Post a second die on the wafer - needed for measurement"""
    x, y = 3, 0
    data = dict(name=f"Die_{x}_{y}", x=x, y=y, wafer_id=wafer.id)
    die = aclient.post(url_for("api.dies"), data=data).json
    return models.Die.query.get(die["id"])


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
def default_layermaps(app):
    """Populate default layermaps"""
    defaults.insert()


@pytest.fixture(params=["example"])
def filenames(app, request):
    """Get filenames for all the relevant test data"""
    test_data = TEST_DATA.get(request.param)
    return {k: os.path.join(app.config["TEST_DATA_ROOT"], v) for k, v in test_data.items()}


@pytest.fixture(params=["example_gds_to_manifest"])
def compatible_gds_file(app, request):
    """Get filenames for all the relevant test data"""
    test_data = TEST_DATA.get(request.param)
    return {k: os.path.join(app.config["TEST_DATA_ROOT"], v) for k, v in test_data.items()}


@pytest.fixture(scope="function")
def device(aclient, mask):
    device = models.Device.query.filter_by(cell_id=mask.top_cell_id).one()
    device.transform_relative = [1.0, 2.0, 3.0, 4.0, 5555.5, 6666.6]
    models.db.session.commit()
    return device


@pytest.fixture(scope="function")
def project(aclient, user):
    project = aclient.post(
        url_for("api.projects"),
        data=dict(name="testproject", owner_id=user.id, is_protected=False),
    ).json
    return models.Project.query.get(project["id"])


@pytest.fixture
def run(aclient, project):
    run = aclient.post(url_for("api.runs"), data=dict(name="testrun", project_id=project.id)).json
    return models.Run.query.get(run["id"])


@pytest.fixture(scope="function")
def mask_empty(aclient, project):
    """Get an empty mask to test with"""
    mask = aclient.post(url_for("api.masks"), data=dict(name="testmask", project_id=project.id)).json
    return models.Mask.query.get(mask["id"])


@pytest.fixture(scope="function")
def mask(aclient, filenames, mask_empty):
    """Get a mask to test with"""
    # Use the mask from empty_mask
    mask = mask_empty

    # Upload the GDS
    data = dict(gds=(open(filenames["gds"], "rb"), "example.gds"))
    upload = aclient.post(url_for("api.mask_gds", id=mask.id), data=data)
    assert upload.status_code == 200

    # Upload the Manifest
    data = dict(manifest=(open(filenames["manifest"], "rb"), filenames["manifest"]))
    upload = aclient.post(url_for("api.mask_manifest", id=mask.id), data=data)
    assert upload.status_code == 200

    # Return the mask object
    return models.Mask.query.get(mask.id)


@pytest.fixture()
def testsite(aclient, project, mask_empty):
    testsite = aclient.post(
        "/api/v2/testsites/",
        data={
            "name": f"testsite_{project.id}_waferless",
            "project_id": project.id,
            "wafermap": json.dumps({"dies": ["0,0"]}),
            "included_tegs": json.dumps(
                [
                    {"name": "TEG_A", "mes_id": "A"},
                ]
            ),
        },
    )
    mask = models.Mask.query.get(mask_empty.id)
    mask.testsite_id = testsite.json.get("id")
    models.db.session.add(mask)
    models.db.session.commit()

    return models.Testsite.query.get(testsite.json.get("id"))


@pytest.fixture(scope="function")
def teststation(aclient):
    """Get a teststation to play with"""
    teststation = aclient.post(url_for("api.teststations"), data=dict(name="teststation_1")).json
    return models.TestStation.query.get(teststation["id"])


@pytest.fixture(scope="function")
def measurement(aclient, run, die, device, spectrum, mocker):
    """Get a measurement to test with"""
    data = dict(
        type="Spectrum",
        device_id=device.id,
        die_id=die.id,
        run_id=run.id,
        sequence=1,
        data=(spectrum, "spectrum.json"),
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
    )
    response = aclient.post(url_for("api.measurements"), data=data)
    return models.Measurement.query.get(response.json["id"])


@pytest.fixture(scope="function")
def second_measurement(aclient, run, second_die, device, spectrum_copy, mocker):
    """Get a second measurement to test with"""

    data = dict(
        type="Spectrum",
        device_id=device.id,
        die_id=second_die.id,
        run_id=run.id,
        sequence=1,
        data=(spectrum_copy, "spectrum.json"),
        meta=json.dumps({"operator": {"name": "Ringo", "organization": "Beatles"}}),
    )
    response = aclient.post(url_for("api.measurements"), data=data)
    return models.Measurement.query.get(response.json["id"])


@pytest.fixture
def aclient(client, jwt_user, database, session, mocker):
    """An authenticated client"""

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
