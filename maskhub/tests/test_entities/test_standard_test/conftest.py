import os
from flask import current_app, url_for
import pytest

from maskhub import models


@pytest.fixture(scope="function")
def second_runfile(aclient, database, standard_test):
    """Adds dummy standard test runfile to standard test"""

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfile.xlsx")
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (runfile_filename, "runfile_(1)")},
    )
    return standard_test.runfile[0]


@pytest.fixture(scope="function")
def bad_runfile(aclient, database, standard_test):
    """Adds dummy standard test runfile to standard test"""

    test_data_root = current_app.config["TEST_DATA_ROOT"]
    runfile_filename = os.path.join(test_data_root, "runfiles/run_30781.xlsx")
    aclient.post(
        url_for("apiv2.standardtest_runfiles", id=standard_test.id),
        data={"runfile": (runfile_filename, "runfile")},
    )
    return standard_test.runfile[2]


@pytest.fixture()
def second_teststation():
    """Get a teststation to play with"""
    teststation = models.TestStation(name="teststation_2")
    teststation.spc_days_overdue = -2
    models.db.session.add(teststation)
    models.db.session.commit()
    yield teststation
