import pytest
from flask import url_for
from maskhub import models
from maskhub.entities.test_request_group.frontend import associate_test_requests_to_test_request_group
from werkzeug.datastructures import MultiDict


@pytest.fixture()
def test_request_group_associated_with_three_test_requests(
    other_user,
    first_testrequest,
    second_testrequest,
    third_testrequest
):
    test_request_group = models.TestRequestGroup(
        name="test_request_group_name",
        description="description",
        user_id=other_user.id,
    )
    models.db.session.add(test_request_group)
    models.db.session.commit()

    associate_test_requests_to_test_request_group(
        test_request_group.id,
        [first_testrequest.id, second_testrequest.id, third_testrequest.id]
    )
    first_testrequest.test_request_group_order = 1
    second_testrequest.test_request_group_order = 2
    third_testrequest.test_request_group_order = 3

    models.db.session.add_all([first_testrequest, second_testrequest, third_testrequest])
    models.db.session.commit()

    return test_request_group


def test_clear_test_request_ordering_endpoint(aclient, test_request_group_associated_with_three_test_requests):
    test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(test_requests) == 3
    assert all(tr.test_request_group_order is not None for tr in test_requests)

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_clear_test_request_ordering",
                test_request_group_id=test_request_group_associated_with_three_test_requests.id
            ),
            data={"test_request_group_id": test_request_group_associated_with_three_test_requests.id}
        )
    )
    assert response.status_code == 302
    assert all(tr.test_request_group_order is None for tr in test_requests)


@pytest.mark.parametrize(
    "orders, expected_test_request_ordering_result",
    [
        pytest.param([2, 1, 3], [2, 1, 3], id="orders_provided_sort_by_order_field"),
        pytest.param(["", "", 3], [3, 1, 2], id="one_order_provided_sort_by_order_and_id"),
        pytest.param(["", "", ""], [1, 2, 3], id="no_orders_provided_sort_by_id_only"),
        pytest.param(["", 4, 3], [3, 2, 1], id="multiple_orders_provided_sort_by_order_then_id")
    ],
)
def test_save_test_request_ordering_endpoint(
    aclient,
    first_testrequest,
    second_testrequest,
    third_testrequest,
    test_request_group,
    orders,
    expected_test_request_ordering_result
):
    test_request_ids = [tr.id for tr in models.TestRequest.query.all()]
    associate_test_requests_to_test_request_group(test_request_group.id, test_request_ids)

    form_data = MultiDict(
        [("test_request_id", str(tr_id)) for tr_id in test_request_ids] +
        [("order", str(order)) for order in orders]
    )

    response = (
        aclient.post(
            url_for("frontend.test_request_group_save_test_request_ordering",
                    test_request_group_id=test_request_group.id),
            data=form_data
        )
    )
    assert response.status_code == 302

    assert [tr.id for tr in test_request_group.test_requests] == expected_test_request_ordering_result
    assert [tr.test_request_group_order for tr in test_request_group.test_requests] == [1, 2, 3]


def test_group_order_set_all_to_none_if_all_unlinked_from_same_group(
    aclient,
    test_request_group_associated_with_three_test_requests
):
    test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(test_requests) == 3
    form_data = MultiDict([("associate", "true")])

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_post_associate_test_requests_form",
                test_request_group_id=test_request_group_associated_with_three_test_requests.id
            ),
            data=form_data
        )
    )
    assert response.status_code == 302
    assert len(test_request_group_associated_with_three_test_requests.test_requests) == 0
    assert all(tr.test_request_group_order is None for tr in test_requests)


def test_group_order_reorder_and_set_to_none_if_some_are_unlinked_from_same_group(
    aclient,
    test_request_group_associated_with_three_test_requests
):
    test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(test_requests) == 3
    form_data = MultiDict([("test_requests", "2"), ("test_requests", "3")] + [("associate", "true")])

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_post_associate_test_requests_form",
                test_request_group_id=test_request_group_associated_with_three_test_requests.id
            ),
            data=form_data
        )
    )
    assert response.status_code == 302
    assert len(test_request_group_associated_with_three_test_requests.test_requests) == 2
    assert models.TestRequest.query.get(1).test_request_group_order is None
    assert models.TestRequest.query.get(2).test_request_group_order == 1
    assert models.TestRequest.query.get(3).test_request_group_order == 2


def test_group_order_set_all_to_none_if_relinked_to_new_group(
    aclient,
    test_request_group,
    test_request_group_associated_with_three_test_requests
):
    associated_test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(associated_test_requests) == 3
    assert len(test_request_group.test_requests) == 0

    form_data = MultiDict([("test_requests", str(tr.id)) for tr in associated_test_requests] + [("associate", "true")])

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_post_associate_test_requests_form",
                test_request_group_id=test_request_group.id
            ),
            data=form_data
        )
    )
    assert response.status_code == 302
    assert len(test_request_group_associated_with_three_test_requests.test_requests) == 0
    assert len(test_request_group.test_requests) == 3
    assert all(tr.test_request_group_order is None for tr in associated_test_requests)


def test_group_order_reorder_and_set_to_none_if_some_are_relinked_to_new_group(
    aclient,
    test_request_group,
    test_request_group_associated_with_three_test_requests
):
    associated_test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(associated_test_requests) == 3
    assert len(test_request_group.test_requests) == 0

    form_data = MultiDict([("test_requests", "1")] + [("associate", "true")])

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_post_associate_test_requests_form",
                test_request_group_id=test_request_group.id
            ),
            data=form_data
        )
    )
    assert response.status_code == 302
    assert len(test_request_group_associated_with_three_test_requests.test_requests) == 2
    assert len(test_request_group.test_requests) == 1
    assert models.TestRequest.query.get(1).test_request_group_order is None
    assert models.TestRequest.query.get(2).test_request_group_order == 1
    assert models.TestRequest.query.get(3).test_request_group_order == 2


def test_group_order_preserved_if_new_request_is_linked(
    aclient,
    test_request_group_associated_with_three_test_requests,
    fourth_testrequest
):
    all_four_test_requests = models.TestRequest.query.all()
    associated_test_requests = test_request_group_associated_with_three_test_requests.test_requests
    assert len(associated_test_requests) == 3

    form_data = MultiDict([("test_requests", str(tr.id)) for tr in all_four_test_requests] + [("associate", "true")])

    response = (
        aclient.post(
            url_for(
                "frontend.test_request_group_post_associate_test_requests_form",
                test_request_group_id=test_request_group_associated_with_three_test_requests.id
            ),
            data=form_data
        )
    )
    assert response.status_code == 302
    assert len(test_request_group_associated_with_three_test_requests.test_requests) == 4
    assert models.TestRequest.query.get(1).test_request_group_order == 1
    assert models.TestRequest.query.get(2).test_request_group_order == 2
    assert models.TestRequest.query.get(3).test_request_group_order == 3
    assert models.TestRequest.query.get(4).test_request_group_order is None
