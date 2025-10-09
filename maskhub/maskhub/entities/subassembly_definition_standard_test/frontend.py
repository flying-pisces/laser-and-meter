from flask import flash, redirect, send_file, url_for, render_template, request
from hashlib import md5
import sqlalchemy
from sqlalchemy import insert, delete
from sqlalchemy.orm import load_only
from werkzeug.datastructures import MultiDict

from maskhub import models, counting
from maskhub.core.frontend import cards, crud, filters, tabs, ModelBlueprints
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.subassembly_definition_standard_test.forms import (
    AddCompatibleStationForm,
    SubassemblyDefinitionStandardTestForm,
)
from maskhub.entities.subassembly_test_request.search import load_total_subassemblies
from maskhub.entities.subassembly_definition_standard_test.storage import (
    get_subassembly_definition_standard_test_runfile_file,
    store_subassembly_definition_standard_test_runfile_file,
    delete_subassembly_definition_standard_test_runfile_file,
)
from maskhub.core.associations import (
    associate_dependents_to_reference_model,
    get_object_ids_to_link,
)


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/expandable/<field_name>",
            endpoint="subassembly_definition_standard_test_expand_fieldlist",
            view_func=_show_expandable_list,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/<int:runfile_id>/get",
            endpoint="subassembly_definition_standard_test_get_runfile",
            view_func=get_runfile,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/get_por_runfile",
            endpoint="subassembly_definition_standard_test_get_por_runfile",
            view_func=get_por_runfile,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/post",
            endpoint="subassembly_definition_standard_test_post_runfile",
            view_func=post_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/<int:runfile_id>/update",
            endpoint="subassembly_definition_standard_test_update_runfile",
            view_func=update_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/<int:runfile_id>/delete",
            endpoint="subassembly_definition_standard_test_delete_runfile",
            view_func=delete_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/<int:runfile_id>/mark_runfile_por", # noqa
            endpoint="subassembly_definition_standard_test_mark_runfile_por",
            view_func=mark_runfile_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/runfile/<int:runfile_id>/mark_runfile_not_por", # noqa
            endpoint="subassembly_definition_standard_test_mark_runfile_not_por",
            view_func=mark_runfile_not_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/subassemblydefinitionstandardtests/<int:subassembly_definition_standard_test_id>/add_compatible_station",
            endpoint="subassembly_definition_standard_test_add_compatible_station",
            view_func=add_compatible_station,
            methods=["POST"],
        )
        bp.add_crud_class(SubassemblyDefinitionStandardTestCrud)


class SubassemblyDefinitionStandardTestCrud(crud.Crud):
    model = models.SubassemblyDefinitionStandardTest
    form = SubassemblyDefinitionStandardTestForm
    downloadable = False

    def get_tabs(self):
        """Define tabs"""
        yield SubassemblyDefinitionStandardTestOverviewTab()
        yield tabs.InfiniteScrollTab(
            models.SubassemblyTestRequest,
            row_template="subassembly_test_request/preview.html",
            extra_data=load_total_subassemblies,
        )
        yield tabs.InfiniteScrollTab(
            models.SubassemblyDefinitionStandardTestStatusChange,
            row_template="subassembly_definition_standard_test_status_change/preview.html"
        )
        yield tabs.EditTab(form=self.form)
        yield tabs.DeleteTab()

    def new(self):
        form = self._get_model_form()
        if request.method == "POST" and form.validate():
            obj = self.model()
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            obj.approval_status = None
            obj.creator_id = get_current_user().id
            models.db.session.add(obj)
            try:
                models.db.session.commit()

                association_rows = [
                    {
                        "dependent_model": models.TestStation,
                        "dependent_ids": get_object_ids_to_link(models.TestStation)
                    },
                    {
                        "dependent_model": models.SubassemblyDefinition,
                        "dependent_ids": get_object_ids_to_link(models.SubassemblyDefinition)
                    }
                ]
                associate_dependents_to_reference_model(reference=obj, association_rows=association_rows)

                return redirect(self.url("overview", obj.id))
            except (LookupError, sqlalchemy.exc.IntegrityError) as e:
                models.db.session.rollback()
                flash(f"Error creating {self.model_name}")
                flash(str(e))
                return render_template(self.new_template, form=form, crud=self)
        return self.render_form_template_with_hidden_fields(form=form)

    def edit(self, obj, form, *args, **kwargs):
        try:
            for key, val in form.data.items():
                if hasattr(obj, key) and val and val != getattr(obj, key):
                    setattr(obj, key, val)
            models.db.session.add(obj)

            association_rows = [
                {"dependent_model": models.TestStation, "dependent_ids": get_object_ids_to_link(models.TestStation)},
                {"dependent_model": models.SubassemblyDefinition, "dependent_ids": get_object_ids_to_link(models.SubassemblyDefinition)}
            ]
            associate_dependents_to_reference_model(reference=obj, association_rows=association_rows)

            models.db.session.commit()
            message = f"Updated {obj.model_name}: {obj.name}"
            flash(message)
            make_sad_standard_test_status_change(obj.id, message, get_current_user().id)
            counting.delete_cached(models.SubassemblyDefinitionStandardTest, obj.id, None)
            return redirect(self.url("overview", obj.id))
        except (LookupError, sqlalchemy.exc.IntegrityError) as e:
            models.db.session.rollback()
            flash(f"Error creating {self.model_name}")
            flash(str(e))
            return redirect(request.referrer)

    def _get_model_form(self):
        model_form_items = {
            key: value
            for key, value in request.form.items()
            if (
                not (key.startswith("subassembly_definition_id-") and (key.endswith("-subassembly_definition_id")))
                and not (key.startswith("compatible_station_id-") and (key.endswith("-compatible_station_id")))
            )
        }
        model_form = self.form
        return model_form(**model_form_items)


class SubassemblyDefinitionStandardTestOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card("subassembly_definition_standard_test/buttons.html", load=self.load_additional_data)
        yield cards.Card("subassembly_definition_standard_test/info.html")
        yield RunfilesCard()

    @staticmethod
    def load_additional_data(obj):
        return {
            "compatible_station_form": AddCompatibleStationForm(subassembly_definition_standard_test_id=obj.id),
            "test_team_list": filters.TEST_TEAM_LIST,
        }


class RunfilesCard(cards.Card):
    template = "subassembly_definition_standard_test/runfiles.html"
    empty_message = "No runfiles found for this subaseembly definition standard test."

    def load(self, standardtest):
        return dict(runfiles=get_runfiles(standardtest))

    def is_empty(self, obj, data):
        return not bool(data.get("runfiles"))


def get_runfiles(obj):
    """Get runfiles for a Subassembly Definition Standard Test"""
    sorted_runfile = sorted(obj.runfiles, key=lambda x: x.is_por, reverse=True)
    return sorted_runfile


def post_runfile(subassembly_definition_standard_test_id):
    subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(
        subassembly_definition_standard_test_id
    )
    runfile = request.files.get("runfile")

    sadrunfile = models.SubassemblyDefinitionStandardTestRunfile(
        filename=runfile.filename,
        hash=md5(runfile.read()).hexdigest(),
        standard_test_id=subassembly_definition_standard_test.id,
    )
    models.db.session.add(sadrunfile)
    models.db.session.commit()

    runfile.seek(0)
    store_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, runfile.filename, runfile)

    message = f"Posted test run file '{runfile.filename}'"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)
    flash(message)
    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def get_runfile(subassembly_definition_standard_test_id, runfile_id):
    subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(
        subassembly_definition_standard_test_id
    )
    runfile = models.SubassemblyDefinitionStandardTestRunfile.query.get_or_404(runfile_id)

    file = get_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, runfile.filename)

    return send_file(
        file,
        as_attachment=True,
        download_name=runfile.filename,
    )


def get_por_runfile(subassembly_definition_standard_test_id):
    subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(
        subassembly_definition_standard_test_id
    )
    por_runfile = (
        models.SubassemblyDefinitionStandardTestRunfile.query.filter(
            models.SubassemblyDefinitionStandardTestRunfile.standard_test_id == subassembly_definition_standard_test_id
        )
        .filter(models.SubassemblyDefinitionStandardTestRunfile.is_por.is_(True))
        .first()
    )

    if not por_runfile:
        flash("Could not find POR runfile for subassembly definition standard test.", category="warning")
        if request.referrer:
            return redirect(request.referrer)
        else:
            return ""

    file = get_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, por_runfile.filename)

    return send_file(
        file,
        as_attachment=True,
        download_name=por_runfile.filename,
    )


def update_runfile(subassembly_definition_standard_test_id, runfile_id):
    subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(
        subassembly_definition_standard_test_id
    )
    runfile = models.SubassemblyDefinitionStandardTestRunfile.query.get_or_404(runfile_id)
    new_runfile = request.files.get(f"updaterunfile{runfile_id}")

    runfile.hash = md5(new_runfile.read()).hexdigest()
    models.db.session.add(runfile)
    models.db.session.commit()

    new_runfile.seek(0)
    store_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, runfile.filename, new_runfile)
    message = f"Updated test run file '{runfile.filename}'"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)
    flash(message)
    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def delete_runfile(subassembly_definition_standard_test_id, runfile_id):
    subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(
        subassembly_definition_standard_test_id
    )
    runfile = models.SubassemblyDefinitionStandardTestRunfile.query.get_or_404(runfile_id)

    delete_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, runfile.filename)

    models.db.session.delete(runfile)
    models.db.session.commit()

    message = f"Deleted test run file '{runfile.filename}'"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)
    flash(message)
    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def mark_runfile_por(subassembly_definition_standard_test_id, runfile_id):
    runfile = models.SubassemblyDefinitionStandardTestRunfile.query.get_or_404(runfile_id)

    old_por_runfile = (
        models.SubassemblyDefinitionStandardTestRunfile.query.filter(
            models.SubassemblyDefinitionStandardTestRunfile.standard_test_id == subassembly_definition_standard_test_id
        )
        .filter(models.SubassemblyDefinitionStandardTestRunfile.is_por.is_(True))
        .first()
    )
    if old_por_runfile:
        old_por_runfile.is_por = False
        models.db.session.add(old_por_runfile)
    runfile.is_por = True
    models.db.session.add(runfile)
    models.db.session.commit()

    message = f"Marked test run file '{runfile.filename}' as POR"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)
    flash(message,  "info")

    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def mark_runfile_not_por(subassembly_definition_standard_test_id, runfile_id):
    runfile = models.SubassemblyDefinitionStandardTestRunfile.query.get_or_404(runfile_id)

    runfile.is_por = False
    models.db.session.add(runfile)
    models.db.session.commit()

    message = f"Marked test run file '{runfile.filename}' as not POR"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)
    flash(message)
    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def add_compatible_station(subassembly_definition_standard_test_id):
    form = request.form

    compatible_station_ids = form.getlist("compatible_stations")

    _remove_all_compatible_stations(subassembly_definition_standard_test_id)
    _add_compatible_stations(subassembly_definition_standard_test_id, compatible_station_ids)

    test_stations = (
        models.TestStation.query.filter(
            models.TestStation.id.in_(compatible_station_ids)
        ).options(load_only(models.TestStation.name)).all()
    )
    message = f"Updated compatible test stations: {[ts.name for ts in test_stations]}"
    make_sad_standard_test_status_change(subassembly_definition_standard_test_id, message, get_current_user().id)

    return redirect(
        url_for(
            "frontend.subassemblydefinitionstandardtest", subassemblydefinitionstandardtest_id=subassembly_definition_standard_test_id
        )
    )


def _add_compatible_stations(subassembly_definition_standard_test_id, compatible_station_ids):
    insert_rows = [
        {
            "subassembly_definition_standard_test_id": subassembly_definition_standard_test_id,
            "test_station_id": compatible_station_id,
        }
        for compatible_station_id in compatible_station_ids
    ]

    insert_statement = insert(models.subassembly_definition_standard_test_test_station_association).values(
        insert_rows
    )

    models.db.session.execute(insert_statement)
    models.db.session.commit()


def _remove_all_compatible_stations(subassembly_definition_standard_test_id):

    delete_statement = (
            delete(models.subassembly_definition_standard_test_test_station_association)
            .where(models.subassembly_definition_standard_test_test_station_association.c.subassembly_definition_standard_test_id == subassembly_definition_standard_test_id) # noqa
        )

    models.db.session.execute(delete_statement)
    models.db.session.commit()


def make_sad_standard_test_status_change(standard_test_id, message, user_id):
    status_change = models.SubassemblyDefinitionStandardTestStatusChange(
        standard_test_id=standard_test_id,
        description=message,
        user_id=user_id,
    )
    models.db.session.add(status_change)
    models.db.session.commit()


def _show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_dynamic_field(field_name, index):
    form = _build_definition_form(request.args, index=index)
    return getattr(form, field_name)


def _build_definition_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return SubassemblyDefinitionStandardTestForm(formdata=form_data, index=index)
    return SubassemblyDefinitionStandardTestForm(formdata=None, index=index, **form_data)
