from flask import url_for
from maskhub import models, storage
from maskhub.entities.test_request.sub_forms import TestTimeForm
from maskhub.entities.standard_test.runfile import get_test_runfile_duration


def test_runfile_autogeneration(aclient, standard_test):
    assert _get_runfile_count_for_standard_test(standard_test) == 0
    response = aclient.post(url_for("apiv2.standardtest_generate_runfile", id=standard_test.id))
    assert response.status_code == 200
    assert _get_runfile_count_for_standard_test(standard_test) == 1
    standard_test_runfile = models.StandardTestRunFile.query.filter(
        models.StandardTestRunFile.standardtest_id == standard_test.id
    ).first()
    assert standard_test_runfile.test_duration is not None


def _get_runfile_count_for_standard_test(standard_test: models.StandardTest) -> list[models.StandardTestRunFile]:
    return (
        models.StandardTestRunFile.query.join(models.StandardTest)
        .filter(models.StandardTest.id == standard_test.id)
        .count()
    )


def test_manual_test_time_edit(aclient, standard_test, runfile):
    form = TestTimeForm(hours=10, minutes=10, seconds=10)
    response = aclient.post(f"/standardtests/{standard_test.id}/runfile/{runfile.id}/set_run_duration", data=form.data)

    assert response.status_code == 302
    assert runfile.test_duration == form.hours.data * 3600 + form.minutes.data * 60 + form.seconds.data


def test_automated_test_time_edit(aclient, standard_test, runfile):
    response = aclient.post(f"/standardtests/{standard_test.id}/runfile/{runfile.id}/estimate_run_duration")

    assert response.status_code == 302
    raw_file = storage.get_runfile_file(standard_test, runfile)
    assert runfile.test_duration == get_test_runfile_duration(raw_file)
