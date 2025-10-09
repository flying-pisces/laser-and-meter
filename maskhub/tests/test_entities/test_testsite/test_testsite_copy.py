from maskhub import models
from maskhub.entities.testsite.frontend import (
    _create_and_redirect_to_testsite,
    _map_wafer_dies_to_valid_value,
    _normalize_die_offsets,
    TestsiteForm
)


def test_frontend_copy(aclient, testsite, mocker):
    assert models.Testsite.query.count() == 1
    models.db.session.refresh(testsite)
    form = TestsiteForm(obj=testsite)
    form.name.data = "different_name"
    _map_wafer_dies_to_valid_value(form)
    _normalize_die_offsets(form)
    _create_and_redirect_to_testsite(form)
    assert models.Testsite.query.count() == 2
    testsite_2 = models.Testsite.query.get(testsite.id + 1)
    for k in testsite.__dict__.keys():
        if k != "name" and k != "id" and k in [c.name for c in models.Testsite.__table__.columns]:
            assert getattr(testsite, k) == getattr(testsite_2, k)
