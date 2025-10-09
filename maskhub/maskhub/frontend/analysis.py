import io
import json

from botocore.exceptions import ClientError
from flask_wtf import FlaskForm
from flask import current_app, flash, render_template, request, redirect, send_file, url_for

from maskhub import models, storage
from maskhub.analysis_functions import (
    MODEL_FUNCTION_MAPPING,
    get_default_args,
    trigger_analysis_function_job,
)
from maskhub.core.frontend import cards, crud, tabs
from maskhub.core.frontend.filters import plural
from maskhub.entities.analysis.downloaders import maaf_downloader, maaf_da2_downloader
from maskhub.entities.analysis.forms import MAAFDownloaderForm, MAAFDA2DownloaderForm
from maskhub.entities.measurement.frontend import load_analysis_data
from maskhub.entities import spec
from maskhub.forms.analysis import AnalyzeDataForm
from docstring_parser import parse as parse_docstring
from sqlalchemy.orm import lazyload, joinedload, load_only


def init(bp):
    bp.add_url_rule("/analysis/analyze_data", view_func=analyze_data_form, methods=["GET", "POST"])
    bp.add_url_rule(
        "/analysis/get_default_args",
        view_func=get_default_args_for_analysis_function,
        endpoint="get_default_args_for_analysis_function",
        methods=["GET"],
    )
    bp.add_url_rule(
        "/analysis/<int:analysis_id>/thumbnail",
        view_func=get_analysis_thumbnail,
        endpoint="analysis_thumbnail",
        methods=["GET"],
    )
    bp.add_url_rule(
        "/analysis/<int:analysis_id>/supplementary_plot/<string:plot_name>",
        view_func=get_analysis_supplementary_plot,
        endpoint="analysis_supplementary_plot",
        methods=["GET"],
    )
    bp.add_url_rule(
        "/analysis/<int:analysis_id>/report",
        view_func=get_analysis_report,
        endpoint="analysis_report",
        methods=["GET"],
    )
    bp.add_url_rule(
        "/analysis/<int:analysis_id>/trigger_spec",
        view_func=analysis_trigger_spec,
        endpoint="analysis_trigger_spec",
        methods=["POST"],
    )
    bp.add_url_rule(
        "/analysis/maaf_downloader",
        view_func=analysis_maaf_downloader,
        endpoint="analysis_maaf_downloader",
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/analysis/maaf_da2_downloader",
        view_func=analysis_maaf_da2_downloader,
        endpoint="analysis_maaf_da2_downloader",
        methods=["GET", "POST"],
    )
    bp.add_crud_class(Analysis)


def analyze_data_form():
    form = AnalyzeDataForm(obj_name=request.args.get("obj_name"), obj_id=request.args.get("obj_id"))
    model_name, model_id = _get_model_details_from_request()

    if model_name and model_name in MODEL_FUNCTION_MAPPING:
        args_dic = _get_default_function_args(model_name, model_id)
        form.parameters.data = json.dumps(args_dic, indent=4)

    if request.method == "POST" and request.form.get("cancel"):
        model_name, model_id = _get_model_details_from_request()
        return redirect(f"/{plural(model_name)}/{model_id}")

    elif request.method == "POST" and form.validate_on_submit():
        model_name, model_id = _get_model_details_from_request()
        _trigger_analysis_from_form(model_name, model_id, form)
        return redirect(f"/{plural(model_name)}/{model_id}")

    model_name = model_name or request.form.get("obj_name")
    form.function_name.choices = sorted([value for value in MODEL_FUNCTION_MAPPING[model_name]], key=str.lower)

    return render_template("crud/analyze_data_form.html", form=form)


def load_maaf_download_forms():
    form = MAAFDownloaderForm()
    form_da2 = MAAFDA2DownloaderForm()
    return render_template("analysis/maaf_downloader_form.html", form=form, form_da2=form_da2)


def analysis_maaf_downloader():
    form = MAAFDownloaderForm()
    if form.validate_on_submit():  # checks POST + CSRF + our custom validate()
        try:
            function_names = form.analysis_function_names.data
            cols_to_flatten = form.cols_to_flatten.data
            latest = bool(getattr(form, "latest_measurement", None) and form.latest_measurement.data)
            expand = bool(getattr(form, "expand_df", None) and form.expand_df.data)

            # If explicit measurement IDs are provided, ignore the 'latest' flag.
            if getattr(form, "measurement_ids_parsed", None) is not None:
                return maaf_downloader(
                    measurement_ids=form.measurement_ids_parsed,
                    function_names=function_names,
                    cols_to_flatten=cols_to_flatten,
                    return_latest_measurement=False,  # explicit list wins
                    expand_df=expand,
                )

            if getattr(form, "run_ids_parsed", None) is not None:
                return maaf_downloader(
                    run_ids=form.run_ids_parsed,
                    function_names=function_names,
                    cols_to_flatten=cols_to_flatten,
                    return_latest_measurement=latest,
                    expand_df=expand,
                )

            if getattr(form, "validation_lots_parsed", None) is not None:
                return maaf_downloader(
                    validation_lot_ids=form.validation_lots_parsed,
                    function_names=function_names,
                    cols_to_flatten=cols_to_flatten,
                    return_latest_measurement=latest,
                    expand_df=expand,
                )

            # else: masks
            return maaf_downloader(
                mask_ids=form.mask_ids_parsed,  # already normalized to ints in form.validate()
                function_names=function_names,
                cols_to_flatten=cols_to_flatten,
                return_latest_measurement=latest,
                expand_df=expand,
            )

        except Exception as e:
            flash(f"There was an error trying to download the MAAF data: {str(e)}", category="danger")

    # GET or validation error falls through to render the form
    return load_maaf_download_forms()


def analysis_maaf_da2_downloader():
    form = MAAFDA2DownloaderForm()
    if request.method == "POST" and form.validate_on_submit():
        try:
            mask_ids = [int(i) for i in request.form.getlist("mask_ids")]
            function_names = request.form.getlist("analysis_function_names")
            cols_to_flatten = request.form.getlist("cols_to_flatten")
            return maaf_da2_downloader(mask_ids, function_names, cols_to_flatten)
        except Exception as e:
            flash(f"There was an error trying to download the MAAF DA2 data: {str(e)}", category="danger")

    return load_maaf_download_forms()


def _get_model_details_from_request():
    if request.method == "GET":
        model_name = request.args.get("obj_name")
        model_id = int(request.args.get("obj_id")) if request.args.get("obj_id") else None

    elif request.method == "POST":
        model_name = request.form.get("obj_name")
        model_id = int(request.form.get("obj_id")) if request.form.get("obj_id") else None

    return model_name, model_id


def _get_default_function_args(model_name: str, model_id: int):
    args_dic = get_default_args(list(MODEL_FUNCTION_MAPPING[model_name].values())[0])
    args_dic[f"{model_name}_id"] = model_id

    return args_dic


def _trigger_analysis_from_form(model_name: str, model_id: int, form: FlaskForm):
    form.parameters.data = request.form.get("parameters")
    function_name = request.form.get("function_name") or form.function_name.data
    parameters = json.loads(form.parameters.data.replace("'", '"').replace("True", "true").replace("False", "false"))
    parameters[f"{model_name}_id"] = model_id

    job_id = trigger_analysis_function_job(model_name, model_id, function_name, json.dumps(parameters))
    if job_id:
        cloud_jobs_url = url_for("frontend.cloudjob", cloudjob_id=job_id)
        flash(
            f"Successfully triggered {function_name} on {model_name} #{model_id}. "
            f'Job ID: <a href="{cloud_jobs_url}" target="_blank">{job_id}.</a>',
        )
    else:
        flash(f"Successfully triggered {function_name} on {model_name} #{model_id}.")


def get_default_args_for_analysis_function():
    function_name = request.args.get("function_name")
    target_model = request.args.get("obj_name")

    return json.dumps(get_default_args(MODEL_FUNCTION_MAPPING[target_model][function_name]), indent=4)


def get_analysis_thumbnail(analysis_id: int):
    analysis = models.Analysis.query.get_or_404(analysis_id)

    return send_file(storage.get_analysis_file(analysis, analysis.summary_plot), mimetype="image/png")


def get_analysis_supplementary_plot(analysis_id: int, plot_name: str):
    analysis = models.Analysis.query.get_or_404(analysis_id)
    path = f"supplementary_plots/{plot_name}"

    try:
        return send_file(storage.get_analysis_file(analysis, path), mimetype="image/png")
    except (FileNotFoundError, ClientError):
        return ""


def get_analysis_report(analysis_id: int):
    analysis = models.Analysis.query.get_or_404(analysis_id)

    return send_file(
        storage.get_analysis_file(analysis, "report_contents.xlsx"),
        as_attachment=True,
        download_name=f"analysis_{analysis.id}_report.xlsx",
        mimetype="application/octet-stream",
    )


class TraceabilityCard(cards.Card):
    template = "analysis/traceability.html"

    def load(self, analysis):
        try:
            git_hash = self._decode_text_file(storage.get_version_file(analysis.version, "hash"))
            env = self._decode_text_file(storage.get_version_file(analysis.version, "env"))
        except (FileNotFoundError, ClientError):
            git_hash = None
            env = None

        return dict(git_hash=git_hash, env=env, gitlab_url=current_app.config["GITLAB_BASE_URL"])

    @staticmethod
    def _decode_text_file(text_file: io.BytesIO):
        return text_file.read().decode("utf-8")


class TraceabilityTab(tabs.Tab):
    name = "traceability"
    title = "Traceability"
    icon = "fas fa-share-alt"

    def get_cards(self):
        yield TraceabilityCard()


class SupplementaryPlotTab(tabs.Tab):
    name = "supplementary_plots"
    title = "Supplementary Plots"
    icon = "fas fa-chart-bar"

    def is_visible(self, obj):
        return obj.supplementary_plots

    def get_cards(self):
        yield cards.Card(template="analysis/supplementary_plots_tab.html")


class QueryReportTab(tabs.Tab):
    name = "query_report"
    title = "Query Report"
    icon = "fa fa-flag"

    def is_visible(self, analysis: models.Analysis):
        return bool(analysis.output.get("analyses"))

    def get_cards(self):
        yield cards.Card(template="analysis/multi_cards.html", load=self.get_sub_template)

    def get_sub_template(self, obj):
        return {"sub_template": "analysis/report.html", "sub_cat": "analyses"}


class FomTab(tabs.Tab):
    name = "foms"
    title = "FOMs"
    icon = "fa fa-bullseye"

    def is_visible(self, analysis: models.Analysis):
        return bool(analysis.output.get("foms"))

    def get_cards(self):
        yield cards.Card(template="analysis/multi_cards.html", load=self.get_sub_template)

    def get_sub_template(self, obj):
        return {"sub_template": "analysis/foms.html", "sub_cat": "foms"}


class AnalysisOverviewTab(tabs.OverviewTab):
    def load(self, obj):
        # Collect up all related objects
        query = models.Measurement.query
        query = query.join(models.Measurement.analysis)
        query = query.filter(models.Analysis.id == obj.id)
        query = query.options(lazyload("*"))
        query = query.options(load_only(models.Measurement.id))
        query = query.options(
            joinedload(models.Measurement.run).load_only(models.Run.id, models.Run.name, models.Run.timestamp, models.Run.description)
        )
        query = query.options(
            joinedload(models.Measurement.devices)
            .load_only(models.Device.id)
            .joinedload(models.Device.cell)
            .load_only(models.Cell.name, models.Cell.description)
            .joinedload(models.Cell.mask)
            .load_only(models.Mask.id)
        )
        query = query.options(
            joinedload(models.Measurement.dies)
            .load_only(models.Die.id, models.Die.name, models.Die.x, models.Die.y)
            .joinedload(models.Die.wafer)
            .load_only(models.Wafer.id, models.Wafer.name)
            .joinedload(models.Wafer.lot)
            .load_only(models.Lot.id, models.Lot.name)
        )
        query = query.distinct()
        measurements = set(query.all())
        om = models.Measurement.query.get(obj.measurement_id) if obj.measurement_id else None
        measurements = measurements | set([om]) if om else measurements
        devices = set(m.device for m in measurements)
        devices = (devices | set([obj.device]) if obj.device else devices) - {None}
        dies = set(m.die for m in measurements)
        dies = dies | set([obj.die]) if obj.die else dies
        wafers = set(m.die.wafer for m in measurements if m.die)
        wafers = wafers | set([obj.wafer]) if obj.wafer else wafers
        lots = set(m.die.wafer.lot for m in measurements if m.die)
        lots = lots | set([obj.wafer.lot]) if obj.wafer else lots
        runs = set(m.run for m in measurements)
        runs = runs | set([obj.run]) if obj.run else runs
        subdies = set([obj.subdie]) if obj.subdie else set()
        subassemblies = set(m.subassembly for m in measurements)
        subassemblies = (subassemblies | set([obj.subassembly]) if obj.subassembly else subassemblies) - {None}
        attachments = set([obj.attachment]) if obj.attachment else {}

        # Find the function
        model_name = "measurement" if obj.measurement_id else None
        for key in "die", "wafer", "run":
            if getattr(obj, key, model_name):
                model_name = key
        function = MODEL_FUNCTION_MAPPING.get(model_name, {}).get(obj.function_name)
        docs = function.__doc__ if function else None
        docstring = parse_docstring(docs)
        description = f"{docstring.long_description or ''} {docstring.short_description or ''}".strip()
        arg_docs = {param.arg_name: param.description for param in docstring.params}
        return dict(
            docs=docs,
            description=description,
            arg_docs=arg_docs,
            sources=dict(
                measurement=measurements,
                device=devices,
                die=dies,
                wafer=wafers,
                lot=lots,
                subassembly=subassemblies,
                run=runs,
                subdie=subdies,
                attachment=attachments,
            ),
        )

    def get_cards(self):
        yield cards.Card("analysis/overview.html")
        yield cards.Card(
            "analysis/supplementary_plots_overview.html",
            visibility_key="supplementary_plots",
        )
        yield cards.Card("analysis/docs.html")


class AnalysesReferenceTab(tabs.InfiniteScrollTab):
    title = "Reference Analyses"
    name = "Reference Analyses"
    endpoint = "analyses_reference_tab"
    child_model = models.Analysis
    target_model = models.Analysis

    def count(self, analysis: models.Analysis):
        return len(analysis.reference_analyses)

    def get_cards(self):
        yield AnalysesReferenceCard(target_model=self.target_model)


class AnalysesDependentTab(tabs.InfiniteScrollTab):
    title = "Dependent Analyses"
    name = "Dependent Analyses"
    endpoint = "analyses_dependents_tab"
    child_model = models.Analysis
    target_model = models.Analysis

    def count(self, analysis: models.Analysis):
        return len(analysis.dependent_analyses)

    def get_cards(self):
        yield AnalysesDependentCard(target_model=self.target_model)


class AnalysesReferenceCard(cards.InfiniteScrollCard):
    target_model = models.Analysis
    row_template = "analysis/preview.html"
    title = "Reference Analyses"
    model_name_overwrite = "reference analyses"

    def query(self, analysis: models.Analysis):
        query = models.Analysis.query.join(
            models.analysis_analysis_association, models.analysis_analysis_association.c.reference_analysis_id == models.Analysis.id
        ).filter(models.analysis_analysis_association.c.dependent_analysis_id == analysis.id)
        return query


class AnalysesDependentCard(cards.InfiniteScrollCard):
    target_model = models.Analysis
    row_template = "analysis/preview.html"
    title = "Dependent Analyses"
    model_name_overwrite = "dependent analyses"

    def query(self, analysis: models.Analysis):
        query = models.Analysis.query.join(
            models.analysis_analysis_association, models.analysis_analysis_association.c.dependent_analysis_id == models.Analysis.id
        ).filter(models.analysis_analysis_association.c.reference_analysis_id == analysis.id)
        return query


class Analysis(crud.Crud):
    model = models.Analysis
    downloadable = False
    button_template = "analysis/buttons.html"

    def get_tabs(self):
        yield AnalysisOverviewTab()
        yield FomTab()
        yield QueryReportTab()
        yield tabs.BasicTab("metadata", "Metadata", icon="fas fa-tags")
        yield SupplementaryPlotTab()
        yield AnalysesReferenceTab()
        yield AnalysesDependentTab()
        yield tabs.InfiniteScrollTab(models.Measurement, load_analysis_data)
        yield tabs.InfiniteScrollTab(models.SpecLimitResult)
        yield TraceabilityTab()
        yield tabs.DeleteTab()


def analysis_trigger_spec(analysis_id):
    try:
        analysis = models.Analysis.query.get(analysis_id)
        starting_results = len(analysis.spec_limit_results)
        spec.trigger_evaluate_specs_job(analysis)
        num_results = len(analysis.spec_limit_results) - starting_results
        if num_results:
            flash(f"Found {num_results} spec limits and graded them successfully", category="success")
        else:
            flash("Did not find any new spec limits to calculate", category="secondary")
    except Exception as e:
        flash(f"Error occured with triggering spec: {str(e)}", category="danger")
    return redirect(url_for("frontend.analysis", analysis_id=analysis_id))
