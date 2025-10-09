import pytest
from sqlalchemy.exc import IntegrityError

from maskhub import models


@pytest.mark.parametrize(
    "test_software_name, test_software_version, message",
    [
        pytest.param(
            "psiqtest",
            None,
            "CHECK constraint failed: test_software_name_and_version_check",
            id="name_not_null_version_null",
        ),
        pytest.param(
            None,
            "v0.0.1",
            "CHECK constraint failed: test_software_name_and_version_check",
            id="name_null_version_not_null",
        ),
    ],
    ids=lambda data: data[0],
)
def test_invalid_run_record(run, test_software_name, test_software_version, message):
    run = models.Run.query.get_or_404(run.id)
    run.test_software_name = test_software_name
    run.test_software_version = test_software_version

    models.db.session.add(run)

    with pytest.raises(IntegrityError) as excinfo:
        models.db.session.commit()
    assert message in excinfo.value.__str__()


@pytest.mark.parametrize(
    "test_software_name, test_software_version",
    [
        pytest.param(
            "psiqtest",
            "v0.0.1",
            id="name_not_null_version_not_null",
        ),
        pytest.param(
            None,
            None,
            id="name_null_version_null",
        ),
    ],
    ids=lambda data: data[0],
)
def test_valid_run_record(run, test_software_name, test_software_version):
    run = models.Run.query.get_or_404(run.id)
    run.test_software_name = test_software_name
    run.test_software_version = test_software_version

    models.db.session.add(run)

    models.db.session.commit()
    models.db.session.refresh(run)
    assert getattr(run, "test_software_name") == test_software_name
    assert getattr(run, "test_software_version") == test_software_version
