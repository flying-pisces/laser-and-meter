import io
from collections import defaultdict

from copy import deepcopy
from PIL import Image, ImageChops
from flask import (
    send_file,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
)
from flask_sqlalchemy.query import Query
from wtforms import validators
from sqlalchemy.exc import IntegrityError
from sqlalchemy import or_
from sqlalchemy.orm import selectinload, undefer
from wtforms import ValidationError
from maskhub import models, storage, jobs, forms
from maskhub.core.auth.startup import get_current_user
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.mask.upload import analyze_gds, analyze_manifest, evaluate_analysis_config
from maskhub.entities.test_request.configuration import get_test_request_status_enum
from maskhub.entities.study.frontend import (
    add_studies_to_mask,
    get_study_file,
    StudiesTab,
)
from maskhub.entities.mask.manifest import MaskAttachments
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.mes.api_calls import submit_mask_chip_and_wafer_maps_to_mes
from maskhub.entities.mask.manifest import reconstruct_analysis_config_file, mask_analysis_count, reconstruct_manifest_file
import json
from maskhub.entities.mask.forms import MaskManifestCreateDeviceForm
from sqlalchemy.orm import defaultload, load_only, raiseload, joinedload
from sqlalchemy.orm.attributes import flag_modified


class ManifestHistoryCard(cards.InfiniteScrollCard):
    title = "Manifest History"
    name = "manifest_history_infinite_scroll"

    def query(self, obj):
        return (
            models.Attachment.query.filter(models.Attachment.target_model_name == models.Mask.model_name)
            .filter(models.Attachment.target_model_id == obj.id)
            .filter(models.Attachment.name.ilike(f"%_{MaskAttachments.MANIFEST.value}_%"))
            .distinct()
            .order_by(models.Attachment.updated_date.desc())
        )


class AnalysisConfigHistoryCard(cards.InfiniteScrollCard):
    title = "Analysis Config History"
    name = "analysis_config_history_infinite_scroll"

    def query(self, obj):
        return (
            models.Attachment.query.filter(models.Attachment.target_model_name == models.Mask.model_name)
            .filter(models.Attachment.target_model_id == obj.id)
            .filter(models.Attachment.name.ilike(f"_%{MaskAttachments.ANALYSIS_CONFIG.value}%_"))
            .distinct()
            .order_by(models.Attachment.updated_date.desc())
        )


NEW_DEVICE_NEW_CELL = """Will create a new device and a new \
cell called '<tt>{{ name }}</tt>'"""
NEW_DEVICE_OLD_CELL = """Will create a new device using \
existing cell <tt>#{{ id }}</tt>. Metadata will be ignored."""


class MaskOverviewTab(tabs.OverviewTab):
    """Overview tab for masks"""

    def get_cards(self):
        yield cards.MAAFJobsCard()
        yield cards.Card("mask/actions.html", load=self.load_extra_data)
        yield cards.Card("mask/gdsview.html")
        yield cards.Card("subdie/actions.html", load=self.load_extra_data)
        yield ManifestHistoryCard(target_model=models.Attachment, template="crud/infinite/card_collapse_table.html")
        yield AnalysisConfigHistoryCard(target_model=models.Attachment, template="crud/infinite/card_collapse_table.html")
        yield cards.InfiniteScrollCard(
            models.StandardTest,
            row_template="standard_test/preview.html",
            extra_data=self.load_standard_tests_runfile_data,
        )

    def load_extra_data(self, obj):
        subdie_optical_paths_mapping = dict()
        subdie_optical_paths = (
            models.OpticalPath.query.join(models.optical_path_segment_association)
            .join(models.Port)
            .join(models.Subdie, models.Subdie.id == models.Port.subdie_id)
            .filter(models.Subdie.id.in_([subdie.id for subdie in obj.subdies]))
            .with_entities(
                models.Subdie.id.label("subdie_id"),
                models.OpticalPath.name.label("optical_path_name"),
                models.OpticalPath.id.label("optical_path_id"),
            )
            .distinct()
            .all()
        )
        if subdie_optical_paths:
            subdie_optical_paths_mapping = defaultdict(list)
            for sop in subdie_optical_paths:
                subdie_optical_paths_mapping[sop.subdie_id].append((sop.optical_path_name, sop.optical_path_id))

        analysis_config_count = mask_analysis_count(obj)

        return dict(
            subdie_form=SubdieForm,
            subdie_optical_paths_mapping=subdie_optical_paths_mapping,
            analysis_config_count=analysis_config_count,
        )

    def load_standard_tests_runfile_data(self, obj, rows):
        standard_tests = models.StandardTest.query.filter(models.StandardTest.mask_id == obj.id).all()
        por_runfiles_flag = dict()

        standardtest_ids = [standard_test.id for standard_test in standard_tests]

        por_runfiles_list = (
            models.StandardTest.query.join(
                models.StandardTestRunFile,
                models.StandardTest.id == models.StandardTestRunFile.standardtest_id,
            )
            .filter(models.StandardTest.id.in_(standardtest_ids))
            .filter(models.StandardTestRunFile.is_por.is_(True))
            .with_entities(models.StandardTest.id, models.StandardTestRunFile.is_por)
        ).all()

        por_runfiles_flag = {item[0]: item[1] for item in por_runfiles_list}

        return dict(por_runfiles_flag=por_runfiles_flag)


class ManifestCreateDeviceCard(cards.FormCard):
    """Manifest create card"""

    name = "create_device"
    template = "manifest/create_device.html"
    form = MaskManifestCreateDeviceForm

    def load(self, obj, form=None, **kwargs):
        """Data to load to display the editor"""
        # List of cells for autofill
        query = models.Cell.query
        query = query.options(load_only(models.Cell.name, models.Cell.id))
        query = query.filter(models.Cell.mask_id == obj.id)
        query = query.options(defaultload(models.Device.cell))
        query = query.enable_eagerloads(False)
        query = query.limit(1000)
        cells = query.all()

        # List of device groups for autofill
        query = models.DeviceGroup.query
        query = query.options(load_only(models.DeviceGroup.name, models.DeviceGroup.id))
        query = query.filter(models.DeviceGroup.mask_id == obj.id)
        query = query.enable_eagerloads(False)
        query = query.limit(1000)
        device_groups = query.all()

        # Form
        form = MaskManifestCreateDeviceForm()
        return dict(cells=cells, device_groups=device_groups, form=form)

    def action(self, obj, form, **kwargs):
        """Code which runs on success"""
        cell = lookup_matching_cell(obj.id, form.name.data)
        if not cell:
            cell = models.Cell(
                mask_id=obj.id,
                name=form.name.data,
                description=form.description.data,
                meta=form.metadata.data,
            )
            models.db.session.add(cell)
            models.db.session.commit()
            flash(f"Created a new cell '{cell.name}' (#{cell.id})")

        # Create the device
        device = models.Device(cell=cell, x=form.x.data, y=form.y.data)
        models.db.session.add(device)
        models.db.session.commit()

        # Device groups
        device.device_groups = find_or_create_device_groups(obj.id, form.device_group.data)
        models.db.session.add(device)
        models.db.session.commit()
        flash(f"Created a new device (#{device.id})")
        return redirect(self.tab.get_url(obj.id))


class ManifestDeviceListCard(cards.AsyncCard):
    """Manifest list of devices"""

    name = "list_devices"
    template = "manifest/list.html"
    has_endpoint = True
    allow_post = True

    def load(self, obj, form=None, **kwargs):
        """Data to load to display the editor"""
        query = models.Device.query
        query = query.join(models.Device.cell)
        query = query.filter(models.Cell.mask_id == obj.id)
        query = query.options(raiseload("*"))
        query = query.options(joinedload(models.Device.cell))
        query = query.options(selectinload(models.Device.device_groups))
        query = query.options(defaultload(models.Device.cell).undefer(models.Cell.meta))

        query = query.order_by(models.Cell.id.desc())
        return dict(devices=query.all())


class ManifestTab(tabs.Tab):
    """A tab which renders the entire manifest"""

    name = "manifest_editor"
    title = "Manifest"
    template = "manifest/view.html"
    icon = "fas fa-list"
    allow_post = True

    def get_cards(self):
        yield ManifestCreateDeviceCard()
        yield ManifestDeviceListCard()


GeneratedSubdieForm = forms.get_form(models.Subdie, additional_excludes={"mask_id"})


class SubdieForm(GeneratedSubdieForm):
    def __init__(self, subdie=None, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if subdie:
            for field in self:
                try:
                    field.data = getattr(subdie, field.name)
                except AttributeError:
                    pass


class AnalysisConfigurationCard(cards.Card):
    """Analysis Configuration Card"""

    template = "mask/analysis_configuration.html"

    def load(self, mask):
        show_args = request.args.get("show_args", "yes") == "yes"
        analysis_cells = (
            models.Cell.query.join(models.Mask)
            .filter(models.Cell.mask_id == mask.id)
            .filter(
                or_(
                    models.Cell.meta["measurement_analysis"] != "null",  # noqa
                    models.Cell.meta["die_analysis"] != "null",  # noqa
                )
            )
            .order_by(models.Cell.name)
            .options(selectinload(models.Cell.devices))
            .options(selectinload(models.Cell.devices, models.Device.device_groups))
            .options(undefer(models.Cell.meta))
            .all()
        )

        formatted_data = []
        for cell in analysis_cells:
            meas_methods = cell.meta.get("measurement_analysis", [])
            meas_params = cell.meta.get("measurement_analysis_parameters", {})
            meas_type = cell.meta.get("measurement_analysis_type")
            meas_config = {key: params for key, params in zip(meas_methods, meas_params)}

            die_methods = cell.meta.get("die_analysis", [])
            die_params = cell.meta.get("die_analysis_parameters", {})
            die_type = cell.meta.get("die_analysis_type")
            die_config = {key: params for key, params in zip(die_methods, die_params)}
            row = dict(
                cell=cell,
                meas_type=meas_type,
                die_type=die_type,
                meas_config=meas_config,
                die_config=die_config,
            )
            formatted_data.append(row)

        return dict(analysis_cells=formatted_data, show_args=show_args)


class AnalysisConfigurationTab(tabs.BasicTab):
    """Analysis configuration tab for a mask"""

    title = "Analysis config"
    icon = "fas fa-cogs"
    name = "analysis_configuration"

    def get_cards(self):
        yield AnalysisConfigurationCard()

    def count(self, mask):
        # TODO use counting.py instead once analysis configuration is a proper model
        return mask_analysis_count(mask)


class ReadyForTestValidator(validators.Optional):
    def __call__(self, form, field):
        if not form.is_under_active_testing.data:
            # If the mask is not supposed to be under active testing, TEGs are optional
            return super().__call__(form, field)
        if not form.testsite_id.data:
            raise ValidationError("Masks must have Test Site to be used in Test Requests")


# Start from the auto-generated form
GeneratedMaskForm = forms.get_form(models.Mask, additional_excludes={"mes_id"})
MESSubmittedMaskEditForm = forms.get_form(models.Mask, additional_excludes={"mes_id", "project_id", "name", "testsite_id"})


class MaskForm(GeneratedMaskForm):
    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)

        # This is not on is_under_active_testing
        # bootstrap-wtf does not render errors or help text on checkboxes
        self.is_under_active_testing.validators = [ReadyForTestValidator()]
        self.home_device_id.description = models.Mask.home_device_id.__doc__
        self.notch_angle_rotation.description = models.Mask.notch_angle_rotation.__doc__
        self.mask_to_dft_rotation.description = models.Mask.mask_to_dft_rotation.__doc__


class MaskWafersCard(cards.InfiniteScrollCard):
    def query(self, mask):
        return _get_wafers_for_mask_query(mask).order_by(models.Wafer.id.desc())


class MaskWafersTab(tabs.InfiniteScrollTab):
    target_model = models.Wafer

    def get_cards(self):
        yield MaskWafersCard(target_model=self.target_model)

    def count(self, mask):
        return _get_wafers_for_mask_query(mask).count()


class MaskCrud(crud.Crud):
    """Define crud for layermap"""

    model = models.Mask
    downloadable = False
    form = MaskForm
    extra_buttons = "mask/extra_buttons.html"

    def get_tabs(self):
        """Define tabs"""
        yield MaskOverviewTab()
        yield ManifestTab()
        yield AnalysisConfigurationTab()
        yield tabs.InfiniteScrollTab(models.Device)
        yield tabs.InfiniteScrollTab(models.Cell)
        yield tabs.InfiniteScrollTab(models.DeviceGroup, row_template="device_group/preview.html")
        yield tabs.InfiniteScrollTab(models.ValidationLot, row_template="validation_lot/preview.html")
        yield MaskWafersTab()
        yield tabs.InfiniteScrollTab(models.TestRequest, extra_data=get_test_request_status_enum, row_template="test_request/preview.html")
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield StudiesTab()
        yield MaskEditTab(form=self.form)
        yield MaskDeleteTab()

    def create_populated_object(self, form):
        obj = self.model()
        form.populate_obj(obj)
        obj.mes_id = obj.name
        return obj


class MaskEditTab(tabs.EditTab):
    def get_cards(self):
        yield MaskEditCard(form=self.form)


class MaskEditCard(cards.EditCard):
    def get_form(self, obj):
        if obj.chip_map_submitted_to_mes:
            return MESSubmittedMaskEditForm(obj=obj)
        return self.form(obj=obj)

    def post(self, obj, **kwargs):
        form = self.get_form(obj)
        if form.validate():
            obj_name = obj.name if hasattr(obj, "name") else obj.id
            if (obj.mes_id and obj.mes_id == obj.name) or not obj.mes_id:
                try:
                    obj.mes_id = form.name.data or obj.name
                except AttributeError:
                    obj.mes_id = obj.name
            else:
                obj.mes_id = obj.mes_id
            form.populate_obj(obj)
            models.db.session.commit()
            flash(f"Updated {obj.model_name}: {obj_name}")
            return redirect(self.crud.url("overview", obj.id))
        else:
            for key, value in form.errors.items():
                msg = f"{key.title()}: {', '.join(value)}"
                if isinstance(value, dict):
                    flash(value, category="danger")
                else:
                    flash(msg, category="danger")
            id_key = {self.crud.id_key: obj.id}
            request.method = "GET"
            return self.tab.view(**id_key)


class MaskDeleteTab(tabs.DeleteTab):
    def is_visible(self, mask):
        return not mask.chip_map_submitted_to_mes


class Blueprints(ModelBlueprints):
    def init(bp):
        """Attach my URL rules to a blueprint"""
        bp.add_url_rule(
            "/masks/<int:mask_id>/thumbnail",
            endpoint="mask_thumbnail",
            view_func=mask_thumbnail,
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/fullscreen",
            endpoint="mask_fullscreen",
            view_func=mask_fullscreen,
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/gds",
            endpoint="mask_gds",
            methods=["GET", "POST"],
            view_func=mask_gds,
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/analysis_config",
            endpoint="mask_analysis_config",
            methods=["GET", "POST"],
            view_func=mask_analysis_config,
        )
        bp.add_url_rule(
            "/masks/<mask_id>/manifest",
            endpoint="mask_manifest",
            methods=["GET", "POST"],
            view_func=mask_manifest,
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/studies",
            endpoint="mask_get_studies",
            view_func=get_study_file,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/studies",
            endpoint="mask_post_studies",
            view_func=add_studies_to_mask,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/masks/<mask_id>/add_subdie",
            endpoint="mask_add_subdie",
            methods=["POST"],
            view_func=mask_add_subdie,
        )
        bp.add_url_rule(
            "/masks/<mask_id>/update_subdie/<subdie_id>",
            endpoint="mask_update_subdie",
            methods=["POST"],
            view_func=mask_update_subdie,
        )
        bp.add_url_rule(
            "/masks/<mask_id>/mask_delete_subdie/<subdie_id>",
            endpoint="mask_delete_subdie",
            methods=["POST"],
            view_func=mask_delete_subdie,
        )
        bp.add_url_rule(
            "/masks/<mask_id>/submit_chip_wafer_map_to_mes",
            endpoint="mask_submit_chip_wafer_map_to_mes",
            methods=["POST"],
            view_func=mask_submit_chip_wafer_map_to_mes,
        )
        bp.add_url_rule(
            "/masks/<int:mask_id>/manifest/edit_row/<int:device_id>",
            endpoint="mask_manifest_edit_row",
            view_func=mask_manifest_edit_row,
            methods=["GET", "POST"],
        )
        bp.add_crud_class(MaskCrud)


def mask_thumbnail(mask_id):
    """Get a thumbnail image of a mask"""
    size = request.args.get("size")
    mask = models.Mask.query.get_or_404(mask_id)
    data = io.BytesIO(mask.screenshot)
    if size is None:
        return send_file(data, mimetype="image/png")

    size = int(size)
    thumbnail = Image.open(data)
    thumbnail.thumbnail((size, size), Image.BICUBIC)
    thumbnail = ImageChops.invert(thumbnail)
    f = io.BytesIO()
    thumbnail.save(f, format="PNG")
    f.seek(0)
    response = send_file(f, mimetype="image/png")
    response.headers["Cache-Control"] = "max-age=604800"
    return response


def mask_fullscreen(mask_id):
    """Fullscreen GDS viewer"""
    mask = models.Mask.query.get_or_404(mask_id)
    return render_template("mask/fullscreen.html", mask=mask)


def mask_gds(mask_id):
    """Upload a GDS"""
    mask = models.Mask.query.get_or_404(mask_id)
    if request.method == "GET":
        return send_file(
            storage.get_gds_file(mask),
            as_attachment=True,
            download_name=f"mask-{mask.id}.gds",
            mimetype="application/octet-stream",
        )
    elif request.method == "POST":
        storage.store_gds_file(mask, request.files["gds"])
        analyze_gds(mask)
        flash(f"Uploaded {request.files['gds'].filename}")
        return redirect(url_for("frontend.mask", mask_id=mask_id))


def trigger_evaluate_analysis_config_job(mask: models.Mask):
    job_type = models.CloudJobType.storage.value

    if current_app.config["TESTING"]:
        user_id = models.MaskhubUser.query.first().id
    else:
        user_id = get_current_user().id

    message_body = dict(
        mask_id=mask.id,
        user_id=user_id,
        job_type=job_type,
        target_model=models.Mask.model_name,
    )

    jobs.enqueue_or_trigger(
        evaluate_analysis_config,
        name=f"Analyze {mask.name} analysis config",
        message_body=message_body,
    )


def trigger_analyze_manifest_job(mask: models.Mask):
    job_type = models.CloudJobType.storage.value

    if current_app.config["TESTING"]:
        user_id = models.MaskhubUser.query.first().id
    else:
        user_id = get_current_user().id

    message_body = dict(
        mask_id=mask.id,
        user_id=user_id,
        job_type=job_type,
        target_model=models.Mask.model_name,
    )

    jobs.enqueue_or_trigger(
        analyze_manifest,
        name=f"Analyze {mask.name} manifest",
        message_body=message_body,
    )


def mask_manifest(mask_id):
    """Upload a manifest"""
    mask = models.Mask.query.get_or_404(mask_id)
    if request.method == "GET":
        csv_data = storage.get_manifest_file(mask)

        try:
            output = reconstruct_manifest_file(mask)
            csv_data = io.BytesIO(output.getvalue().encode())
        except Exception as e:
            print(e)
        return send_file(
            csv_data,
            as_attachment=True,
            download_name=f"{mask.name}_mask-{mask.id}.csv",
            mimetype="text/csv",
        )
    elif request.method == "POST":
        manifest_file = request.files.get("manifest") or request.files.get("updatemanifest")
        storage.store_manifest_file(mask, manifest_file)
        trigger_analyze_manifest_job(mask)
        manifest_file = request.files.get("manifest") or request.files.get("updatemanifest")
        flash(f"Uploaded {manifest_file.filename}")
        return redirect(url_for("frontend.mask", mask_id=mask_id))


def mask_analysis_config(mask_id):
    mask = models.Mask.query.get_or_404(mask_id)

    if request.method == "GET":
        output = reconstruct_analysis_config_file(mask)

        return send_file(
            io.BytesIO(output.getvalue().encode()),
            as_attachment=True,
            download_name=f"analysis-config-{mask.id}.csv",
            mimetype="text/csv",
        )
    elif request.method == "POST":
        analysis_config = request.files.get("analysisconfig")
        storage.store_analysis_config_file(mask, analysis_config)
        trigger_evaluate_analysis_config_job(mask)
        analysis_config = request.files.get("analysisconfig")
        flash(f"Uploaded {analysis_config.filename}")
        return redirect(url_for("frontend.mask", mask_id=mask_id))


def mask_add_subdie(mask_id: int):
    try:
        subdie = models.Subdie(
            name=request.form.get("name"),
            description=request.form.get("description"),
            mes_id=request.form.get("mes_id"),
            mask_id=mask_id,
            lower_left_x=request.form.get("lower_left_x"),
            lower_left_y=request.form.get("lower_left_y"),
            length_x_um=request.form.get("length_x_um"),
            length_y_um=request.form.get("length_y_um"),
            arena_part_number=request.form.get("arena_part_number"),
        )
        models.db.session.add(subdie)
        models.db.session.commit()
        flash(f"Created new subdie '{subdie.name}' under mask.")
    except IntegrityError as e:
        flash(f"Failed to create subdie: {str(e)}", category="danger")
    return redirect(url_for("frontend.mask", mask_id=mask_id))


def check_sad_approval_and_bom(subdie_id: int) -> bool:
    subdie = models.Subdie.query.get(subdie_id)
    for sad in subdie.subassembly_definitions:
        if sad.approval_status and sad.bom_name:
            return True
    return False


def mask_update_subdie(mask_id: int, subdie_id: int):
    if not check_sad_approval_and_bom(subdie_id):
        try:
            subdie = models.Subdie.query.get_or_404(subdie_id)
            for key, val in request.form.items():
                if val:
                    setattr(subdie, key, val)
            models.db.session.add(subdie)
            models.db.session.commit()
            flash(f"Updated subdie '{subdie.name}'.")
        except IntegrityError as e:
            flash(f"Failed to update subdie: {str(e)}", category="danger")
    else:
        flash("Subdie is associated to an approved Subassembly Definition and can no longer be modified.", category="danger")
    return redirect(url_for("frontend.mask", mask_id=mask_id))


def mask_delete_subdie(mask_id: int, subdie_id: int):
    if not check_sad_approval_and_bom(subdie_id):
        subdie = models.Subdie.query.get_or_404(subdie_id)
        models.db.session.delete(subdie)
        models.db.session.commit()
        flash(f"Deleted subdie: {subdie.name}")
    else:
        flash("Subdie is associated to an approved Subassembly Definition and can no longer be modified.", category="danger")
    return redirect(url_for("frontend.mask", mask_id=mask_id))


def mask_submit_chip_wafer_map_to_mes(mask_id: int):
    mask = models.Mask.query.get_or_404(mask_id)
    testsite = mask.testsite

    mes_chip_wafer_map_submission_params = {
        "mask_name": mask.name,
        "mask_id": mask.id,
        "project_id": mask.project_id,
        "testsite_id": testsite.id,
        "chip_die_map_url": url_for("frontend.download_wafer_map", testsite_id=testsite.id, _external=True),
        "subdie_json": _get_subdie_json(mask),
        "wafer_dies_json": [{"diepositionx": die["x"], "diepositiony": die["y"], "mes_id": die["mes_id"]} for die in testsite.wafer_dies],
    }

    try:
        response = submit_mask_chip_and_wafer_maps_to_mes(mes_chip_wafer_map_submission_params)
        if response.status_code != 200:
            raise ValueError(response.text)
        mask.chip_map_submitted_to_mes = True
        testsite.wafer_map_submitted_to_mes = True
        models.db.session.add(mask)
        models.db.session.add(testsite)
        models.db.session.commit()
        flash("Successfully submitted the die and chip maps to MES!")

    except Exception as e:
        flash(f"There was a problem submitting the chip and die maps to MES: {str(e)}", category="warning")

    return redirect(url_for("frontend.mask", mask_id=mask_id))


def lookup_matching_cell(mask_id, name):
    """See if a cell already exists"""
    query = models.Cell.query
    query = query.filter(models.Cell.mask_id == mask_id)
    query = query.filter(models.Cell.name == name)
    return query.one_or_none()


def lookup_matching_device_group(mask_id, name):
    """See if a device group already exists"""
    query = models.DeviceGroup.query
    query = query.filter(models.DeviceGroup.mask_id == mask_id)
    query = query.filter(models.DeviceGroup.name == name)
    return query.one_or_none()


def find_or_create_device_groups(mask_id, s):
    """Finds or creates device groups"""
    output = []
    if s.strip():
        for name in s.split(","):
            name = name.strip()
            match = lookup_matching_device_group(mask_id, name)
            if match:
                output.append(match)
                continue
            device_group = models.DeviceGroup(mask_id=mask_id, name=name)
            models.db.session.add(device_group)
            models.db.session.commit()
            flash(f"Created device group {name}")
            output.append(device_group)
    return output


def mask_manifest_edit_row(mask_id, device_id):
    """Get a form to edit a manifest row"""
    mask = models.Mask.query.get_or_404(mask_id)
    device = models.Device.query.get_or_404(device_id)
    if request.args.get("cancel"):
        return render_template("manifest/row.html", obj=mask, device=device)
    form = MaskManifestCreateDeviceForm(request.form)
    if request.method == "POST" and form.validate():
        device.cell.name = form.name.data
        device.cell.description = form.description.data
        device.device_groups = find_or_create_device_groups(mask_id, form.device_group.data)
        device.x = form.x.data
        device.y = form.y.data
        device.cell.meta = form.metadata.data
        flag_modified(device.cell, "meta")
        models.db.session.add(device)
        models.db.session.commit()
        return render_template("manifest/row.html", obj=mask, device=device)
    form.name.data = device.cell.name
    form.description.data = device.cell.description
    form.device_group.data = ", ".join(i.name for i in device.device_groups)
    form.x.data = device.x
    form.y.data = device.y
    form.metadata.data = json.dumps(device.cell.meta, indent=2)
    return render_template("manifest/row_edit.html", obj=mask, device=device, form=form)


def _get_subdie_json(mask: models.Mask) -> dict:
    subdie_json = []
    for subdie in mask.subdies:
        subdie_data = deepcopy(subdie.__dict__)
        subdie_data.pop("_sa_instance_state")
        subdie_data.pop("mask_id")
        subdie_json.append(subdie_data)
    return subdie_json


def _get_wafers_for_mask_query(mask: models.Mask) -> Query:
    wafer_ids = [
        wafer_id[0]
        for wafer_id in (
            models.db.session.query(models.Wafer.id)
            .join(models.Die)
            .join(models.Measurement)
            .join(models.Device)
            .join(models.Cell)
            .join(models.Mask)
            .filter(models.Mask.id == mask.id)
            .distinct()
            .all()
        )
    ]
    return models.Wafer.query.filter(models.Wafer.id.in_(wafer_ids))
