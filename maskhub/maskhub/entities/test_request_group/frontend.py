from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy import update
from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.test_request_group.forms import (
    AssociateTestRequestsForm,
)
from maskhub import counting
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.test_request_group.extra_search_data import (
    group_completion_status,
)
from maskhub.entities.test_request_group.crud import edit_test_request_group
from maskhub.entities.test_request_group.ordering import (
    clear_test_request_ordering,
    reindex_test_request_group_order,
    save_test_request_ordering,
    sync_test_request_group_ordering
)
from maskhub.entities.test_request.configuration import get_test_request_status_enum


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/test_request_groups/<int:test_request_group_id>/get_test_requests_form",
            endpoint="test_request_groups_get_test_requests_form",
            view_func=test_request_groups_get_test_requests_form,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/test_request_groups/<int:test_request_group_id>/post_associate_test_requests_form",
            endpoint="test_request_group_post_associate_test_requests_form",
            view_func=post_associate_test_requests_form,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/test_request_groups/<int:test_request_group_id>/save_test_request_ordering",
            endpoint="test_request_group_save_test_request_ordering",
            view_func=save_test_request_ordering,
            methods=["POST"]
        )
        bp.add_url_rule(
            "/test_request_groups/<int:test_request_group_id>/clear_test_request_ordering",
            endpoint="test_request_group_clear_test_request_ordering",
            view_func=clear_test_request_ordering,
            methods=["POST"]
        )
        bp.add_crud_class(TestRequestGroupCrud)


class TestRequestGroupOverviewTab(tabs.OverviewTab):
    """Overview tab"""

    def get_cards(self):
        """Get all the cards"""
        yield ActionsCard()
        yield cards.Card(template="test_request_group/change_info.html")
        yield cards.Card(
            template="test_request_group/test_requests_view.html",
            load=self.test_request_data,
            visibility_key="test_requests"
        )

    def test_request_data(self, test_request_group: models.TestRequestGroup) -> dict:
        return dict(
            order_mapping=sorted(
                [
                    (tr, tr.test_request_group_order)
                    for tr in test_request_group.test_requests
                ],
                key=lambda x: x[1] if x[1] else 10000
            ),
            **get_test_request_status_enum()
        )


class ActionsCard(cards.Card):
    template = "test_request_group/actions.html"

    def load(self, obj):
        return dict(
            group_completion_flag=group_completion_status([obj.id]),
        )


class TestRequestGroupMetadataTab(tabs.BasicTab):
    """Overview tab"""

    title = "Metadata"
    name = "metadata"
    icon = "fas fa-tags"

    def get_cards(self):
        """Get all the cards"""
        yield cards.Card(template="test_request_group/metadata.html")


class TestRequestGroupEditTab(tabs.EditTab):
    def get_cards(self):
        yield TestRequestGroupEditCard()


class TestRequestGroupEditCard(cards.EditCard):

    def action(self, test_request_group, form, *args, **kwargs):
        try:
            edit_test_request_group(test_request_group.id)
        except Exception as e:
            models.db.session.rollback()
            flash(f"Failed updating test request group: {str(e)}", category="warning")
            return redirect(request.referrer)

        flash(
            f"Successfully updated test request group #{test_request_group.id} attributes."
        )
        return redirect(
            url_for(
                "frontend.testrequestgroup", testrequestgroup_id=test_request_group.id
            )
        )


class TestRequestGroupCrud(crud.Crud):
    model = models.TestRequestGroup
    downloadable = False

    def create_populated_object(self, form):
        name = form.name.data
        description = form.description.data
        meta = form.meta.data
        user_id = get_current_user().id
        test_request_group = models.TestRequestGroup(
            name=name, description=description, meta=meta, user_id=user_id
        )
        return test_request_group

    def get_tabs(self):
        """Generates all the tabs"""
        yield TestRequestGroupOverviewTab()
        yield TestRequestGroupMetadataTab()
        yield TestRequestGroupEditTab()
        yield tabs.DeleteTab()


def test_request_groups_get_test_requests_form(test_request_group_id):
    form = AssociateTestRequestsForm(test_request_group_id=test_request_group_id)
    return render_template(
        "test_request_group/associate_test_requests_form.html", form=form
    )


def post_associate_test_requests_form(test_request_group_id):
    if request.form.get("cancel"):
        flash("Canceled linking test requests.", category="warning")
        return redirect(
            url_for(
                "frontend.testrequestgroup", testrequestgroup_id=test_request_group_id
            )
        )

    elif request.form.get("associate"):
        test_request_ids = [int(i) for i in request.form.getlist("test_requests")]
        sync_test_request_group_ordering(test_request_group_id, test_request_ids)
        test_request_groups_to_reindex_order = (
                models.TestRequestGroup.query
                .join(models.TestRequest)
                .filter(models.TestRequest.id.in_(test_request_ids))
                .all()
            )
        remove_test_requests_from_test_request_group(test_request_group_id)
        if test_request_ids:
            associate_test_requests_to_test_request_group(
                test_request_group_id, test_request_ids
            )
            for trg in test_request_groups_to_reindex_order:
                reindex_test_request_group_order(trg)
            flash(
                f"Successfully linked test requests {test_request_ids} to test request group #{test_request_group_id}."
            )
        else:
            flash(
                f"Removed all test requests from test request group #{test_request_group_id} and reset ordering.",
                category="warning",
            )

        return redirect(
            url_for(
                "frontend.testrequestgroup", testrequestgroup_id=test_request_group_id
            )
        )


def associate_test_requests_to_test_request_group(
    test_request_group_id: int, test_request_ids: list[int]
):
    test_requests = (
        models.db.session.query(models.TestRequest.id)
        .filter(models.TestRequest.id.in_(test_request_ids))
        .all()
    )

    if not request.referrer:
        if len(test_request_ids) != len(test_requests):
            abort(
                404,
                f"Some test request IDs were not found in the database: {test_request_ids}.",
            )

    update_statement = (
        update(models.TestRequest)
        .values(test_request_group_id=test_request_group_id)
        .where(models.TestRequest.id.in_(test_request_ids))
    )

    models.db.session.execute(update_statement)
    models.db.session.commit()
    counting.delete_cached(
        models.TestRequestGroup, test_request_group_id, models.TestRequest
    )


def remove_test_requests_from_test_request_group(test_request_group_id: int):
    test_request_group_requests = (
        models.TestRequest.query.join(models.TestRequestGroup)
        .filter(models.TestRequest.test_request_group_id == test_request_group_id)
        .with_entities(models.TestRequest)
        .all()
    )
    if test_request_group_requests:
        test_request_ids = [
            test_request.id for test_request in test_request_group_requests
        ]

        update_statement = (
            update(models.TestRequest)
            .values(test_request_group_id=None)
            .where(models.TestRequest.id.in_(test_request_ids))
        )

        models.db.session.execute(update_statement)
        models.db.session.commit()
        counting.delete_cached(models.TestRequestGroup, None, models.TestRequest)
        counting.delete_cached(models.TestRequest, None, models.TestRequestGroup)
