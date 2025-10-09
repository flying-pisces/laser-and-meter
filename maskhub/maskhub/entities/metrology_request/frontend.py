import mimetypes
from pathlib import Path

from flask import redirect, render_template, request, flash, send_file, url_for
from markupsafe import Markup
from werkzeug.datastructures import MultiDict

from maskhub import models
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from maskhub.entities.metrology_request.forms import MetrologyRequestForm
from maskhub.entities.metrology_request.post_metrology_request import (
    create_metrology_request_with_steps,
    ordered_metrology_steps
)
from maskhub.entities.metrology_request.linked_files import (
    update_linked_files,
    linked_files,
    relink_file,
    unlink_file,
)
from maskhub.entities.metrology_request.metrology_data import is_image_file
from maskhub.entities.metrology_request.s3 import (
    get_metrology_data_file_contents,
    s3_files_matching_station,
)
from maskhub.entities.metrology_request.utils import get_metrology_request
from maskhub.storage import (
    get_metrology_data_json,
    get_metrology_data_jpg,
    get_metrology_data_jpg_filename,
)


def show_expandable_list(field_name):
    target_index = request.args.get("target_index")
    expandable_list = _get_dynamic_field(field_name, target_index)

    return expandable_list.resize_and_render(request.args.get("action", None))


def _get_metrology_request_id(wafer_name, chip):
    chip_ = chip if chip != '' else None
    metrology_request = get_metrology_request(wafer_name, chip_)
    return getattr(metrology_request, 'id', None)


def get_edit_confirmation_text():
    wafers = [
        wafer.strip()
        for wafer in request.form['wafer_ids'].split(',')
    ]
    if len(request.form['chip_ids'].strip()):
        chips = [
            int(chip.strip()) for chip in request.form['chip_ids'].split(',')
        ]
    else:
        chips = ['']

    all_wafer_chip_ids = [
        (wafer, chip, _get_metrology_request_id(wafer, chip))
        for wafer in wafers
        for chip in chips
    ]
    waferMissing = request.form['wafer'] not in wafers
    chipMissing = request.form['chip'] not in chips

    markup = ''

    if waferMissing or chipMissing:
        markup += "<div>" \
            "Note: these changes will not affect the current Metrology Request" \
            "</div>"

    markup += '<ul class="unstyled">'
    for wafer, chip, _ in filter(lambda w_c_id: w_c_id[2] is None, all_wafer_chip_ids):
        markup += '<li class="text-success">' \
            f'Creating Metrology Request for {wafer}{f"-{chip}" if chip else ""}' \
            '</li>'
    for wafer, chip, id_ in filter(lambda w_c_id: w_c_id[2] is not None, all_wafer_chip_ids):
        markup += '<li class="text-danger">' \
            f'<a href="/metrology_requests/{id_}">' \
            f'Metrology Request #{id_}' \
            '</a>' \
            f' ({wafer}{f"-{chip}" if chip else ""})' \
            ' will be modified' \
            '</li>'
    markup += '</ul>'

    markup += "<tt class='mt-4 help-block' style='opacity:.5'>" \
        "Note: all of these indicators assume the form is valid, " \
        "but the actual validation occurs after this step" \
        "</tt>"

    return Markup(markup)


def _get_dynamic_field(field_name, index):
    form = _build_request_form(request.args, index=index)
    return getattr(form, field_name)


def _build_request_form(form_data, index):
    if isinstance(form_data, MultiDict):
        return MetrologyRequestForm(formdata=form_data, index=index)
    return MetrologyRequestForm(formdata=None, index=index, **form_data)


def _replace_extension_with_jpeg(filename):
    ext_start_idx = filename.rfind(".") + 1
    return filename[:ext_start_idx] + "jpg"


def download_metrology_data_json_frontend(metrology_data_id: int) -> object:
    return send_file(
        get_metrology_data_json(metrology_data_id),
        as_attachment=True,
        download_name=f"metrologydata_{metrology_data_id}.json",
        mimetype="application/json",
    )


def display_metrology_data_image_frontend(metrology_data_id: int):
    metrology_data = models.db.session.query(models.MetrologyData).get_or_404(
        metrology_data_id
    )

    image_filename = Path(metrology_data.filename).name
    jpeg_filename = _replace_extension_with_jpeg(image_filename)
    contents = get_metrology_data_jpg(metrology_data.id)
    mimetype, _ = mimetypes.guess_type(jpeg_filename)

    return send_file(
        contents,
        as_attachment=False,
        download_name=jpeg_filename,
        mimetype=mimetype,
    )


def download_metrology_data_other_frontend(metrology_data_id: int):
    metrology_data = models.db.session.query(models.MetrologyData).get_or_404(
        metrology_data_id
    )

    contents = get_metrology_data_file_contents(metrology_data.filename)
    filename = Path(metrology_data.filename).name
    mimetype, _ = mimetypes.guess_type(metrology_data.filename)

    return send_file(
        contents,
        as_attachment=True,
        download_name=filename,
        mimetype=mimetype,
    )


def get_html_to_display_metrology_data_image(metrology_data_id: int):
    url = url_for(
        "frontend.metrologyrequest_send_image", metrology_data_id=metrology_data_id
    )
    return f"""<img src="{url}" style="width:100%;">"""


def get_metrology_data_other_frontend(metrology_data_id: int):
    metrology_data = models.db.session.query(models.MetrologyData).get_or_404(
        metrology_data_id
    )

    return get_metrology_data_file_contents(metrology_data.filename).read()


def get_request_names():
    request_names = list(zip(
        *models.db.session
        .query(models.MetrologyRequest.request_name)
        .with_entities(models.MetrologyRequest.request_name)
        .distinct()
        .order_by(models.MetrologyRequest.request_name)
        .all()
    ))[0]

    return _to_html_options(request_names)


def get_program_names():
    programs = list(zip(
        *models.db.session
        .query(models.MetrologyRequest.program)
        .with_entities(models.MetrologyRequest.program)
        .distinct()
        .order_by(models.MetrologyRequest.program)
        .all()
    ))[0]

    return _to_html_options(programs)


def _to_html_options(list_):
    return "".join(
        map(
            lambda item: f'<option>{item}</option>',
            list_
        )
    )


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_url_rule(
            "/metrologyrequest/update_linked_files",
            endpoint="metrologyrequest_update_linked_files",
            view_func=update_linked_files,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologyrequest/relink_file",
            endpoint="metrologyrequest_relink_file",
            view_func=relink_file,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologyrequest/delete_unlink_file",
            endpoint="metrologyrequest_unlink_file",
            view_func=unlink_file,
            methods=["POST"],
        )
        bp.add_url_rule(
            "/metrologyrequest/<int:metrology_data_id>/metrologyrequest_download_json",
            endpoint="metrologyrequest_download_json",
            view_func=download_metrology_data_json_frontend,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/<int:metrology_data_id>/metrologyrequest_send_image",
            endpoint="metrologyrequest_send_image",
            view_func=display_metrology_data_image_frontend,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/<int:metrology_data_id>/metrologyrequest_download_other",
            endpoint="metrologyrequest_download_other",
            view_func=download_metrology_data_other_frontend,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/<int:metrology_data_id>/metrologyrequest_display_other",
            endpoint="metrologyrequest_display_other",
            view_func=get_metrology_data_other_frontend,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/<int:metrology_data_id>/metrologyrequest_display_image",
            endpoint="metrologyrequest_display_image",
            view_func=get_html_to_display_metrology_data_image,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/expandable/<field_name>",
            endpoint="metrologyrequest_show_expandable_list",
            view_func=show_expandable_list,
            methods=["GET"],
        )
        bp.add_url_rule(
            "/metrologyrequest/workflows",
            endpoint="metrologyrequest_workflows",
            view_func=get_request_names,
            methods=["GET"]
        )
        bp.add_url_rule(
            "/metrologyrequest/programs",
            endpoint="metrologyrequest_programs",
            view_func=get_program_names,
            methods=["GET"]
        )
        bp.add_url_rule(
            "/metrologyrequest/edit_confirmation",
            endpoint="metrologyrequest_edit_confirmation",
            view_func=get_edit_confirmation_text,
            methods=["POST"]
        )
        bp.add_crud_class(MetrologyRequestCrud)


class MetrologyRequestEditCard(cards.EditCard):
    name = "edit"
    template = "metrologyrequest/edit.html"

    def get_form(self, metrology_request):
        form_data = {
            'wafer_ids': metrology_request.wafer_name,
            'chip_ids': metrology_request.chip,
            'program': metrology_request.program,
            'update_existing_metrology_requests': True,
            'update_existing_metrology_steps': True,
            'steps': ordered_metrology_steps(metrology_request.id)
        }
        return MetrologyRequestForm(obj=metrology_request, **form_data)

    def get_template(self, is_async, is_empty):
        return "metrologyrequest/edit.html"


class StepInfiniteScrollCard(cards.InfiniteScrollCard):
    def __init__(self, target_model, **kwargs):
        super().__init__(target_model=target_model, **kwargs)
        self.title = "Steps in this metrology request"

    def load_extra_data(self, obj, rows):
        _station_names = set((step.station_name for step in rows))
        station_files = {
            name: s3_files_matching_station(name) for name in _station_names
        }
        step_linked_metrology_data = {step.id: linked_files(step) for step in rows}
        step_linked_files = {
            step_id: list(files.keys())
            for step_id, files in step_linked_metrology_data.items()
        }
        step_images = {
            metrology_data.id: get_metrology_data_jpg_filename(metrology_data.id)
            for step, metrology_data_dict in step_linked_metrology_data.items()
            for metrology_data in metrology_data_dict.values()
            if is_image_file(metrology_data.filename)
        }

        return dict(
            station_files=station_files,
            step_linked_metrology_data=step_linked_metrology_data,
            step_linked_files=step_linked_files,
            step_images=step_images,
        )

    def query(self, obj: models.MetrologyRequest):
        return (
            models.db.session
            .query(models.MetrologyStep)
            .join(models.metrology_request_step_association)
            .filter(models.metrology_request_step_association.c.metrology_request_id == obj.id)
            .order_by(models.metrology_request_step_association.c.step_number)
        )


class StepsTab(tabs.Tab):
    name = "steps"
    title = "Steps"
    icon = "fa fa-list-ol"

    def get_cards(self):
        yield StepInfiniteScrollCard(
            models.MetrologyRequest,
            row_template="metrologyrequest/step.html",
        )


class OverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="metrologyrequest/overview.html")


class EditFormTab(tabs.EditTab):
    def get_cards(self):
        yield MetrologyRequestEditCard()


class MetrologyRequestCrud(crud.Crud):
    model = models.MetrologyRequest
    extra_buttons = "metrologyrequest/buttons.html"
    form = MetrologyRequestForm
    new_template = "metrologyrequest/new.html"

    def get_tabs(self):
        yield OverviewTab()
        yield EditFormTab()
        yield StepsTab()
        yield tabs.DeleteTab()

    def name(self, obj):
        return "Metrology Request"

    def new(self):
        if request.method == "POST":
            form = self.form()
            if form.validate():
                return self._post_new(form, request.referrer)
            else:
                return render_template(self.new_template, form=form)

        return self._get_new()

    def _get_new(self):
        return self.form(**request.args).render_form()

    def _post_new(self, form, referrer):
        errors = create_metrology_request_with_steps()
        flash(errors, category="error")
        return redirect(referrer)
