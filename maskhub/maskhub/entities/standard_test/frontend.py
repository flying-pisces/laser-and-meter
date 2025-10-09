import io
from flask import flash, redirect, request, render_template, send_file, url_for
from hashlib import md5
from openpyxl import load_workbook
import sqlalchemy
import pandas as pd
from io import BytesIO
from werkzeug.datastructures import FileStorage
from sqlalchemy import insert, delete

from maskhub import models, links, counting, storage
from maskhub.core.frontend import cards, crud, filters, tabs, ModelBlueprints
from maskhub.entities.standard_test.forms import (
    SelectTestRequestForm,
    StandardTestForm,
    StandardTestNewForm,
    TestDurationForm,
    AddCompatibleStationForm,
)
from maskhub.entities.standard_test.runfile import generate_runfile, get_test_runfile_duration, get_por_runfile
from maskhub.entities.standard_test.status_changes import (
    make_standard_test_status_change,
)
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.test_request.configuration import get_test_request_status_enum
from maskhub.storage import get_runfile_file
from maskhub.testrunfile_autogen.generator import INHERITED_MATERIAL_SHEET_HEADERS, get_runfile_sheet
from maskhub.entities.test_request.frontend import trigger_runfile_generation_job
from maskhub.core.frontend.filters import TEST_TEAM_LIST, DETECTOR_TEAM_LIST


class Blueprints(ModelBlueprints):
    def init(bp):
        """Add my URL rules to a blueprint"""
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/get",
            endpoint="standardtest_get_runfile",
            view_func=get_runfile,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/get_por_runfile",
            endpoint="standardtest_get_por_runfile",
            view_func=get_por_runfile,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/post",
            endpoint="standardtest_post_runfile",
            view_func=post_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/update",
            endpoint="standardtest_update_runfile",
            view_func=update_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/delete",
            endpoint="standardtest_delete_runfile",
            view_func=delete_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/generate",
            endpoint="standardtest_generate_runfile",
            view_func=generate_runfile,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/mark_runfile_por",
            endpoint="standardtest_mark_runfile_por",
            view_func=mark_runfile_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/mark_runfile_not_por",
            endpoint="standardtest_mark_runfile_not_por",
            view_func=mark_runfile_not_por,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/estimate_run_duration",
            endpoint="standardtest_estimate_runfile_test_duration",
            view_func=estimate_runfile_test_duration,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/<int:runfile_id>/set_run_duration",
            endpoint="standardtest_set_runfile_test_duration",
            view_func=set_runfile_test_duration,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/runfile/regenerate_test_runfiles",
            endpoint="standardtest_regenerate_test_runfiles",
            view_func=regenerate_test_runfiles,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/standardtests/<int:standardtest_id>/add_compatible_station",
            endpoint="standardtest_add_compatible_station",
            view_func=add_compatible_station,
            methods=["POST"],
        )
        bp.add_crud_class(StandardTestCrud)


class StandardTestCrud(crud.Crud):
    model = models.StandardTest
    form = StandardTestNewForm
    downloadable = False

    def get_tabs(self):
        """Define tabs"""
        yield StandardTestOverviewTab()
        yield tabs.InfiniteScrollTab(models.StandardTestStatusChange, row_template="standard_test_status_change/preview.html")
        yield tabs.InfiniteScrollTab(models.DeviceGroup, row_template="device_group/preview.html")
        yield tabs.InfiniteScrollTab(models.TestRequest, extra_data=get_test_request_status_enum, row_template="test_request/preview.html")
        yield StandardTestEditTab(form=self.form)
        yield tabs.DeleteTab()

    def new(self):
        if request.method == "POST":
            return self._post_new()

        return self._get_new()

    def _get_new(self):
        return render_template(
            "standard_test/new.html",
            form=self.form(),
            action="/standardtests/new",
            crud=self,
        )

    def _post_new(self):
        standard_test = models.StandardTest(
            name=request.form["name"],
            description=request.form["description"],
            device_groups=[],
            mask_id=int(request.form["mask_names"]),
            mask=models.Mask.query.filter(models.Mask.id == request.form["mask_names"]).one(),
        )
        models.db.session.add(standard_test)
        try:
            models.db.session.commit()
            flash(f"Created {standard_test.model_name} {standard_test.name}")
            return redirect(f"/standardtests/{standard_test.id}")
        except sqlalchemy.exc.IntegrityError as e:
            models.db.session.rollback()
            flash(f"Error creating Standard Test: {str(e)}")
            return render_template(
                "standard_test/new.html",
                form=StandardTestNewForm(**request.form),
                obj=standard_test,
                crud=self,
            )

    @staticmethod
    def _build_standard_test_form(form_data):
        return StandardTestNewForm(
            name=form_data["name"],
            description=form_data["description"],
            mask_names=int(form_data["mask_names"]),
        )


class StandardTestOverviewTab(tabs.OverviewTab):
    target_model = None
    child_model = None  # TOOD: get rid of this
    row_template = None
    extra_data = None

    def __init__(self, target_model=None, extra_data=None, row_template=None):
        self.target_model = self.target_model or target_model
        self.name = self.name or filters.plural(self.target_model.model_name)
        self.row_template = row_template or self.row_template
        self.title = self.title or filters.desql(filters.plural(self.target_model.model_name))
        self.icon = self.icon or links.icon_class(self.target_model.model_name)
        self.extra_data = extra_data or self.extra_data
        super().__init__()

    def get_cards(self):
        yield cards.Card("standard_test/home_device_info_banner.html")
        yield cards.Card("standard_test/buttons.html", load=self.load_additional_data)
        yield cards.Card("standard_test/info.html")
        yield RunfilesCard()

    @staticmethod
    def load_additional_data(obj):
        return {
            "test_request_form": SelectTestRequestForm(obj.id),
            "compatible_station_form": AddCompatibleStationForm(standard_test_id=obj.id),
            "test_team_list": TEST_TEAM_LIST,
            "detector_team_list": DETECTOR_TEAM_LIST,
        }


class RunfilesCard(cards.Card):
    template = "standard_test/runfiles.html"
    empty_message = "No runfiles found for this standard test."

    def load(self, standardtest):
        return dict(
            runfiles=get_runfiles(standardtest),
            time_form=TestDurationForm,
            test_team_list=TEST_TEAM_LIST,
            detector_team_list=DETECTOR_TEAM_LIST,
        )

    def is_empty(self, obj, data):
        return not bool(data.get("runfiles"))


class StandardTestEditTab(tabs.EditTab):
    def get_cards(self):
        yield StandardTestEditCard(form=self.form)


class StandardTestEditCard(cards.EditCard):
    template = "standard_test/edit.html"

    def get_form(self, obj):
        """Form is different from crud because the edit includes device groups"""
        return StandardTestForm(standard_test=obj)

    def action(self, obj, form, **kwargs):
        """Code which runs on success"""
        message = ""
        obj_name = obj.name if hasattr(obj, "name") else obj.id
        if obj_name != request.form.get("name"):
            message += f"<div>Updated name from '{obj_name}' to '{request.form.get('name')}'</div>"
        obj_desc = obj.description
        if obj_desc != request.form.get("description"):
            message += f"<div>Updated description from: </div><div>'{obj_desc}'</div> to <div>\n'{request.form.get('description')}'</div>"
        key_val = {
            "name": request.form.get("name"),
            "description": request.form.get("description"),
        }
        models.StandardTest.query.filter(models.StandardTest.id == obj.id).update(key_val)
        added_groups, removed_groups = create_device_group_association(obj, form=request.form)
        models.db.session.commit()

        if added_groups:
            message += f"<div>Added {len(added_groups)} groups to test.</div><div>{added_groups}</div>"
        if removed_groups:
            message += f"<div>Removed {len(removed_groups)} groups from test.</div><div>{removed_groups}</div>"
        make_standard_test_status_change(obj.id, message, get_current_user().id)
        counting.delete_cached(models.StandardTest, obj.id, None)
        flash(f"Updated {obj.model_name}: {obj_name}")
        return redirect(self.crud.url("overview", obj.id))

    def post(self, obj, **kwargs):
        """Handle posting"""
        form = self.get_form(obj)
        try:
            return self.action(obj, form, **kwargs)
        except Exception:
            flash("Name already exists.", category="danger")
            return redirect(self.crud.url("edit", obj.id))


def get_runfiles(obj):
    """Get runfiles for a Standard Test"""
    sorted_runfile = sorted(obj.runfile, key=lambda x: x.is_por, reverse=True)
    return sorted_runfile


def create_device_group_association(obj, form=None, groups=None):
    if form:
        group_ids = [int(group) for group in form.getlist("device_group_list")]
    else:
        group_ids = groups
    device_groups = models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == obj.mask_id).enable_eagerloads(False).all()

    selected_groups = [g for g in device_groups if g.id in group_ids]
    added_groups = [g.name for g in selected_groups if g not in obj.device_groups]
    removed_groups = [g.name for g in obj.device_groups if g not in selected_groups]

    standard_test = models.StandardTest.query.filter(models.StandardTest.id == obj.id).one()
    standard_test.device_groups = selected_groups
    models.db.session.add(standard_test)
    models.db.session.commit()
    return added_groups, removed_groups


def post_runfile(standardtest_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)
    content = request.files.get("runfile")

    inherited_material_sheet_headers_present_flag = _check_if_inherited_material_sheet_headers_present(content)

    if not inherited_material_sheet_headers_present_flag:
        flash(
            message=f"""One of the {",".join(INHERITED_MATERIAL_SHEET_HEADERS)} field is not
        present in Material sheet. [Required for Wafer tests] """,
            category="warning",
        )

    try:
        test_duration = get_test_runfile_duration(content)
    except Exception as e:
        flash(f"Failed to estimate test duration. {str(e)}", category="danger")
        test_duration = 0
    runfile = models.StandardTestRunFile(
        filename=content.filename,
        hash=md5(content.read()).hexdigest(),
        standardtest_id=standardtest.id,
        test_duration=test_duration,
    )
    models.db.session.add(runfile)
    models.db.session.commit()

    content.seek(0)
    storage.store_runfile_file(standardtest, runfile, content)

    message = f"Posted test run file '{content.filename}'"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    flash(message)
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def get_runfile(standardtest_id, runfile_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)

    file = storage.get_runfile_file(standardtest, runfile)

    return send_file(
        file,
        as_attachment=True,
        download_name=runfile.filename,
    )


def get_runfile_object(standardtest_id, runfile_id) -> pd.DataFrame | None:
    standard_test = models.StandardTest.query.get_or_404(standardtest_id)
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)

    if runfile:
        file_ = get_runfile_file(standard_test, runfile)
        return load_workbook(io.BytesIO(file_.read()))


def update_runfile(standardtest_id, runfile_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)
    new_content = request.files.get(f"updaterunfile{runfile_id}")

    inherited_material_sheet_headers_present_flag = _check_if_inherited_material_sheet_headers_present(new_content)

    if not inherited_material_sheet_headers_present_flag:
        flash(
            message=f"""One of the {",".join(INHERITED_MATERIAL_SHEET_HEADERS)} field is not
        present in Material sheet. [Required for Wafer tests] """,
            category="warning",
        )

    if not runfile.test_duration:
        try:
            runfile.test_duration = get_test_runfile_duration(new_content)
        except Exception as e:
            flash(f"Failed to estimate test duration. {str(e)}", category="danger")
    runfile.hash = md5(new_content.read()).hexdigest()
    models.db.session.add(runfile)
    models.db.session.commit()

    new_content.seek(0)
    storage.store_runfile_file(standardtest, runfile, new_content)
    message = f"Updated test run file '{runfile.filename}'"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    flash(message)
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def delete_runfile(standardtest_id, runfile_id):
    standardtest = models.StandardTest.query.get_or_404(standardtest_id)
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)

    storage.delete_runfile_file(standardtest, runfile)

    models.db.session.delete(runfile)
    models.db.session.commit()

    message = f"Deleted test run file '{runfile.filename}'"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    flash(message)
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def mark_runfile_por(standardtest_id, runfile_id):
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)
    standard_test = models.StandardTest.query.get_or_404(standardtest_id)

    if standard_test.compatible_stations and runfile.test_duration:
        standard_test_runfile = get_runfile_object(standardtest_id, runfile_id)
        inherited_header_present_flag = _check_if_inherited_material_sheet_headers_present(standard_test_runfile)

        all_runfile_for_standardtest = models.StandardTestRunFile.query.filter(
            models.StandardTestRunFile.standardtest_id == standardtest_id
        ).all()

        for other_runfile in all_runfile_for_standardtest:
            other_runfile.is_por = False
            models.db.session.add(other_runfile)
        runfile.is_por = True
        models.db.session.add(runfile)
        models.db.session.commit()

        message = f"Marked test run file '{runfile.filename}' as POR"
        category = "info"
        make_standard_test_status_change(standardtest_id, message, get_current_user().id)

        if not inherited_header_present_flag:
            flash(
                f"""One of the {",".join(INHERITED_MATERIAL_SHEET_HEADERS)} field is not
            present in Material sheet. [Required for Wafer tests] """,
                "warning",
            )
    else:
        message = "Either compatible stations or the test time has not been set. Please set it to Mark runfile POR."
        category = "danger"

    flash(message, category)

    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def mark_runfile_not_por(standardtest_id, runfile_id):
    runfile = models.StandardTestRunFile.query.get_or_404(runfile_id)

    runfile.is_por = False
    models.db.session.add(runfile)
    models.db.session.commit()

    message = f"Marked test run file '{runfile.filename}' as not POR"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    flash(message)
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def estimate_runfile_test_duration(standardtest_id, runfile_id):
    standardtest = models.StandardTest.query.get(standardtest_id)
    runfile = models.StandardTestRunFile.query.get(runfile_id)
    raw_file = storage.get_runfile_file(standardtest, runfile)
    try:
        runfile.test_duration = get_test_runfile_duration(raw_file)
        models.db.session.add(runfile)
        models.db.session.commit()
        message = f"Re-estimated test run file test duration for '{runfile.filename}'"
    except Exception as e:
        message = f"Failed to estimate test duration. {str(e)}"
    make_standard_test_status_change(standardtest_id, message, get_current_user().id)
    flash(message)
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def set_runfile_test_duration(standardtest_id, runfile_id):
    runfile = models.StandardTestRunFile.query.get(runfile_id)
    form = TestDurationForm(**request.form)
    test_duration = (form.hours.data * 60 * 60) + (form.minutes.data * 60) + form.seconds.data
    if test_duration:
        runfile.test_duration = test_duration
        models.db.session.add(runfile)
        models.db.session.commit()
        message = f"Manually set test run file test duration for '{runfile.filename}' to "
        message += filters.duration(runfile.test_duration) + " per die"
        make_standard_test_status_change(standardtest_id, message, get_current_user().id)
        flash(message)
    else:
        message = "Test Duration cannot be zero."
        flash(message, category="danger")
    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def _check_if_inherited_material_sheet_headers_present(standard_test_runfile):
    if isinstance(standard_test_runfile, FileStorage):
        try:
            file_stream = BytesIO(standard_test_runfile.read())
            standard_test_runfile = load_workbook(file_stream)

        except Exception as e:
            flash(f"Error processing the file: {e}")

    material_sheet = get_runfile_sheet(standard_test_runfile, "Material")

    data = {}
    inherited_headers_present_flag = True

    for row in material_sheet.iter_rows(values_only=True):
        if row[0] is not None and row[1] is not None:
            data[row[0]] = row[1]

    for item in INHERITED_MATERIAL_SHEET_HEADERS:
        if data.get(item) in ([None, "--", "No default home device under mask", "No default DFT angle under mask"]):
            inherited_headers_present_flag = False

    return inherited_headers_present_flag


def regenerate_test_runfiles(standardtest_id):
    form = request.form

    test_request_ids = form.getlist("test_requests")
    for test_request_id in test_request_ids:
        trigger_runfile_generation_job(int(test_request_id))

    search_string = """target_model="testrequest" name:"Generate Runfile" """
    flash(f"""Autogenerated runfile for {len(test_request_ids)} test requests.
        <a href="{url_for("frontend.cloudjob_search", search=search_string)}" target="_blank">Jobs.</a>""")

    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def add_compatible_station(standardtest_id):
    form = request.form

    compatible_station_ids = form.getlist("compatible_stations")

    _remove_all_compatible_stations(standardtest_id)
    _add_compatible_stations(standardtest_id, compatible_station_ids)

    return redirect(url_for("frontend.standardtest", standardtest_id=standardtest_id))


def _add_compatible_stations(standardtest_id, compatible_station_ids):
    insert_rows = [
        {
            "standard_test_id": standardtest_id,
            "test_station_id": compatible_station_id,
        }
        for compatible_station_id in compatible_station_ids
    ]

    insert_statement = insert(models.standard_test_test_station_association).values(insert_rows)

    models.db.session.execute(insert_statement)
    models.db.session.commit()


def _remove_all_compatible_stations(standardtest_id):
    delete_statement = delete(models.standard_test_test_station_association).where(
        models.standard_test_test_station_association.c.standard_test_id == standardtest_id
    )

    models.db.session.execute(delete_statement)
    models.db.session.commit()
