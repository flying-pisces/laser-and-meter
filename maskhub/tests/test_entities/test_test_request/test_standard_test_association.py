from werkzeug.datastructures import ImmutableMultiDict
from sqlalchemy import select, delete

from maskhub import models
from maskhub.delete import delete_object
from tests.test_entities.test_test_request.test_frontend import _flatten_form_data


def test_standard_test_association(
    wafer_form_data, standard_test, aclient, ignored_csrf
):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )
    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    assert models.TestRequest.query.first().standard_tests == [standard_test]


def test_edit_standard_test_association_from_null(
    aclient, form_data_without_wafer, database, standard_test, ignored_csrf
):
    del form_data_without_wafer["test_details"]["standard_device_list"]

    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(form_data_without_wafer)),
        content_type="application/x-www-form-urlencoded",
    )
    test_request = models.TestRequest.query.get(models.TestRequest.query.one().id)

    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    assert test_request.standard_tests == []

    form_data_without_wafer["test_details"]["standard_device_list"] = (
        standard_test.name + " (#" + str(standard_test.id) + ")"
    )

    response = aclient.post(
        f"/testrequests/{test_request.id}/edit",
        data=ImmutableMultiDict(_flatten_form_data(form_data_without_wafer)),
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 302
    assert models.TestRequest.query.get(test_request.id).standard_tests == [
        standard_test
    ]


def test_edit_standard_test_association_update_standard_test(
    aclient,
    form_data_without_wafer,
    database,
    standard_test,
    second_standard_test,
    ignored_csrf,
):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(form_data_without_wafer)),
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    assert models.TestRequest.query.get(
        models.TestRequest.query.one().id
    ).standard_tests == [standard_test]

    form_data_without_wafer["test_details"]["standard_device_list"] = (
        second_standard_test.name + " (#" + str(second_standard_test.id) + ")"
    )

    original = models.TestRequest(
        meta={
            "form_data": form_data_without_wafer,
        },
        mask_id=form_data_without_wafer["overview"]["mask_id"]
    )
    database.session.add(original)
    database.session.commit()

    response = aclient.post(f"/testrequests/{original.id}/edit")

    assert response.status_code == 302

    assert models.TestRequest.query.get(original.id).standard_tests == [
        second_standard_test
    ]


def test_npi_flags(
    aclient, form_data_without_wafer, wafer_form_data, runfile, ignored_csrf
):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )

    assert response.status_code == 302

    test_request_with_standard_test = models.TestRequest.query.one()

    assert test_request_with_standard_test.is_npi is False

    del form_data_without_wafer["test_details"]["standard_device_list"]

    response_second_tr = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(form_data_without_wafer)),
        content_type="application/x-www-form-urlencoded",
    )

    assert models.TestRequest.query.count() == 2
    assert response_second_tr.status_code == 302

    test_request_without_standard_test = None
    for tr in models.TestRequest.query.all():
        if tr != test_request_with_standard_test:
            test_request_without_standard_test = tr

    assert test_request_without_standard_test.is_npi is True


def test_delete_association_record(aclient, wafer_form_data, ignored_csrf):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )
    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    query = select(
        models.test_request_standard_test_association.c.test_request_id,
        models.test_request_standard_test_association.c.standard_test_id,
    ).distinct()
    test_request_standard_test_ids = [
        (t[0], t[1]) for t in models.db.session.execute(query).fetchall()
    ]
    test_request_id = test_request_standard_test_ids[0][0]
    standard_test_id = test_request_standard_test_ids[0][1]

    delete_query = delete(models.test_request_standard_test_association).where(
        models.test_request_standard_test_association.c.test_request_id
        == test_request_id
    )
    models.db.session.execute(delete_query)
    models.db.session.commit()

    assert models.TestRequest.query.get(test_request_id) is not None
    assert models.StandardTest.query.get(standard_test_id) is not None


def test_delete_test_request(aclient, wafer_form_data, ignored_csrf):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )
    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    query = select(
        models.test_request_standard_test_association.c.test_request_id,
        models.test_request_standard_test_association.c.standard_test_id,
    )
    test_request_standard_test_ids = [
        (t[0], t[1]) for t in models.db.session.execute(query.distinct()).fetchall()
    ]
    test_request_id = test_request_standard_test_ids[0][0]
    standard_test_id = test_request_standard_test_ids[0][1]
    delete_object(models.TestRequest.query.get(test_request_id))

    assert models.TestRequest.query.get(test_request_id) is None
    association_query = query.where(
        models.test_request_standard_test_association.c.test_request_id
        == test_request_id
    )
    assert models.db.session.execute(association_query).fetchall() == []
    assert models.StandardTest.query.get(standard_test_id) is not None


def test_delete_standard_test(aclient, wafer_form_data, ignored_csrf):
    assert models.TestRequest.query.count() == 0
    response = aclient.post(
        "/testrequests/new",
        data=ImmutableMultiDict(_flatten_form_data(wafer_form_data)),
        content_type="application/x-www-form-urlencoded",
    )
    assert response.status_code == 302
    assert models.TestRequest.query.count() == 1
    query = select(
        models.test_request_standard_test_association.c.test_request_id,
        models.test_request_standard_test_association.c.standard_test_id,
    )
    test_request_standard_test_ids = [
        (t[0], t[1]) for t in models.db.session.execute(query.distinct()).fetchall()
    ]
    test_request_id = test_request_standard_test_ids[0][0]
    standard_test_id = test_request_standard_test_ids[0][1]
    delete_object(models.StandardTest.query.get(standard_test_id))

    assert models.StandardTest.query.get(standard_test_id) is None
    association_query = query.where(
        models.test_request_standard_test_association.c.standard_test_id
        == standard_test_id
    )
    assert models.db.session.execute(association_query).fetchall() == []
    assert models.TestRequest.query.get(test_request_id) is not None
