from flask import url_for

from maskhub import models


def test_only_one_por_runfile(aclient, standard_test, runfile, second_runfile):
    aclient.post(
        url_for(
            "frontend.standardtest_mark_runfile_por",
            standardtest_id=standard_test.id,
            runfile_id=standard_test.runfile[0].id,
        )
    )
    assert models.StandardTest.query.get_or_404(standard_test.id).runfile[0].is_por is True

    response = aclient.post(
        url_for(
            "frontend.standardtest_mark_runfile_por",
            standardtest_id=standard_test.id,
            runfile_id=standard_test.runfile[1].id,
        )
    )
    assert response.status_code == 302
    assert models.StandardTest.query.get_or_404(standard_test.id).runfile[1].is_por is True
    assert models.StandardTest.query.get_or_404(standard_test.id).runfile[0].is_por is False


def test_mark_por_runfile_status_change(aclient, standard_test, runfile):
    aclient.post(
        url_for(
            "frontend.standardtest_mark_runfile_por",
            standardtest_id=standard_test.id,
            runfile_id=standard_test.runfile[0].id,
        )
    )

    descriptions = (
        models.StandardTestStatusChange.query.filter(models.StandardTestStatusChange.standard_test_id == standard_test.id)
        .with_entities(models.StandardTestStatusChange.description)
        .all()
    )

    expected_description = "Marked test run file 'runfile' as POR"
    assert any(expected_description in tuple_item[0] for tuple_item in descriptions)


def test_unmark_por_runfile_status_change(aclient, standard_test, runfile):
    aclient.post(
        url_for(
            "frontend.standardtest_mark_runfile_not_por",
            standardtest_id=standard_test.id,
            runfile_id=standard_test.runfile[0].id,
        )
    )

    descriptions = (
        models.StandardTestStatusChange.query.filter(models.StandardTestStatusChange.standard_test_id == standard_test.id)
        .with_entities(models.StandardTestStatusChange.description)
        .all()
    )

    expected_description = "Marked test run file 'runfile' as not POR"
    assert any(expected_description in tuple_item[0] for tuple_item in descriptions)
