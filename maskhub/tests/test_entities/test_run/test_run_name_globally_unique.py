import pytest
from maskhub import models
from sqlalchemy.exc import IntegrityError


@pytest.fixture()
def project_2(user):
    project = models.Project(name="testproject2", is_protected=False, owner_id=user.id)
    models.db.session.add(project)
    models.db.session.commit()
    yield project


def test_unique_run_name(project, project_2):
    name = "dummy"
    run = models.Run(name=name, project_id=project.id)
    models.db.session.add(run)
    models.db.session.commit()

    with pytest.raises(IntegrityError):
        run2 = models.Run(name=name, project_id=project_2.id)
        models.db.session.add(run2)
        models.db.session.commit()
