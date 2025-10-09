"""
Functions to handle the ordering of test requests within test request groups.
"""
from flask import (
    flash,
    redirect,
    request,
    url_for
)
from maskhub import models
from sqlalchemy import update


def clear_test_request_ordering(test_request_group_id: int) -> None:
    test_request_ids = [tr[0] for tr in (
        models.db.session.query(models.TestRequest.id)
        .join(models.TestRequestGroup)
        .filter(models.TestRequestGroup.id == test_request_group_id)
        .all()
    )]
    if test_request_ids:
        _remove_test_request_ordering_from_test_requests(test_request_ids)
        flash("Removed test request orders within group.")
    return redirect(url_for("frontend.testrequestgroup", testrequestgroup_id=test_request_group_id))


def save_test_request_ordering(test_request_group_id: int) -> None:
    form = request.form
    test_request_group = models.TestRequestGroup.query.get_or_404(test_request_group_id)

    test_request_ids = form.getlist("test_request_id")
    orders = form.getlist("order")

    if test_request_ids and orders:
        request_order_pairs = list(zip(test_request_ids, orders))
        sorted_request_order_pairs = sorted(
            request_order_pairs,
            key=lambda x: (int(x[1]) if x[1] else 1000000, x[0])
        )
        enumerated_request_order_pairs = [
            (idx + 1, test_request_id) for idx, (test_request_id, _) in enumerate(sorted_request_order_pairs)
        ]

        for tr in test_request_group.test_requests:
            tr.test_request_group_order = None

        test_request_records_to_update = []
        for idx, test_request_id in enumerated_request_order_pairs:
            test_request = models.TestRequest.query.get_or_404(test_request_id)
            test_request.test_request_group_order = idx
            test_request_records_to_update.append(test_request)

        models.db.session.add_all(test_request_records_to_update)
        models.db.session.commit()
        flash("Updated test request orders within group.")

    return redirect(url_for("frontend.testrequestgroup", testrequestgroup_id=test_request_group_id))


def sync_test_request_group_ordering(test_request_group_id: int, test_request_ids: list[int]) -> None:
    """
    Uses the test request IDs passed to set null order for requests that are or will be no longer in the group.
    """
    test_request_group = models.TestRequestGroup.query.get_or_404(test_request_group_id)
    old_test_request_ids_assigned_to_group = {tr.id for tr in test_request_group.test_requests}
    new_test_request_ids = set(test_request_ids)

    test_requests_to_remove_group_ordering = old_test_request_ids_assigned_to_group - new_test_request_ids

    if test_requests_to_remove_group_ordering or new_test_request_ids:
        mismatched_test_requests = models.TestRequest.query.filter(
            models.TestRequest.id.in_(new_test_request_ids),
            models.TestRequest.test_request_group != test_request_group
        ).with_entities(models.TestRequest.id).all()
        test_requests_to_remove_group_ordering.update(tr.id for tr in mismatched_test_requests)

    if test_requests_to_remove_group_ordering:
        _remove_test_request_ordering_from_test_requests(test_requests_to_remove_group_ordering)


def reindex_test_request_group_order(test_request_group: models.TestRequestGroup):
    test_requests_to_reorder = []
    ordered_test_requests = sorted(
        [tr for tr in test_request_group.test_requests if tr.test_request_group_order],
        key=lambda tr: tr.test_request_group_order
    )
    for index, test_request in enumerate(ordered_test_requests, start=1):
        test_request.test_request_group_order = index
        test_requests_to_reorder.append(test_request)

    models.db.session.add_all(test_requests_to_reorder)
    models.db.session.commit()


def _remove_test_request_ordering_from_test_requests(test_request_ids: list[int]):
    remove_ordering_statement = (
        update(models.TestRequest)
        .where(models.TestRequest.id.in_(test_request_ids))
        .values(test_request_group_order=None)
    )
    models.db.session.execute(remove_ordering_statement)
    models.db.session.commit()
