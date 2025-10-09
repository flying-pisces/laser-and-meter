import json
from flask import flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from maskhub import models
from maskhub.analysis_functions import (
    MODEL_FUNCTION_MAPPING,
    get_default_args,
    trigger_analysis_function_job,
)
from maskhub.entities.data_set.drilldown.forms import (
    DrillDownAnalyzeDataForm,
    DrillDownBatchAnalyzeForm
)
from maskhub.entities.data_set.drilldown.queries import (
    get_die_id_from_drilldown,
    get_drilldown_maaf_analyses,
    get_relevant_dataset_drilldowns
)
from sqlalchemy import update
from urllib.parse import quote, unquote
from werkzeug.wrappers.response import Response


def analyze_data_form():
    try:
        if request.referrer:
            die_x, die_y = [
                int(c) for c in unquote(request.referrer.split("/")[-1]).split(",")
            ]
            wafer_name = request.referrer.split("/")[-2]
            dataset_id = request.referrer.split("/")[-3]
        else:
            wafer_name, die_x, die_y, dataset_id = (None, None, None, None)
    except ValueError:
        wafer_name, die_x, die_y, dataset_id = (None, None, None, None)

    model_name = models.Die.model_name
    model_id = get_die_id_from_drilldown(wafer_name, die_x, die_y)

    form = DrillDownAnalyzeDataForm(
        obj_name=model_name,
        obj_id=model_id,
        wafer_name=wafer_name,
        die_x=die_x,
        die_y=die_y,
        dataset_id=dataset_id,
    )

    if model_name and model_name in MODEL_FUNCTION_MAPPING:
        args_dic = _get_default_function_args(model_name, model_id)
        form.parameters.data = json.dumps(args_dic, indent=4)

    if request.method == "POST" and request.form.get("cancel"):
        die_x = request.form.get("die_x")
        die_y = request.form.get("die_y")
        wafer_name = request.form.get("wafer_name")
        dataset_id = request.form.get("dataset_id")
        return redirect(
            url_for(
                "frontend.get_dataset_drilldown",
                dataset_id=dataset_id,
                wafer_name=wafer_name,
                coordinates=quote(str(die_x) + ',' + str(die_y))
            )
        )

    elif request.method == "POST" and form.validate_on_submit():
        (
            model_name,
            model_id,
            die_x,
            die_y,
            wafer_name,
            dataset_id,
        ) = _get_drilldown_details_from_form()
        _trigger_analysis_from_form(model_name, model_id, form)
        return redirect(
            url_for(
                "frontend.get_dataset_drilldown",
                dataset_id=dataset_id,
                wafer_name=wafer_name,
                coordinates=quote(str(die_x) + ',' + str(die_y))
            )
        )
    model_name = model_name or request.form.get("obj_name")
    form.function_name.choices = sorted(
        [value for value in MODEL_FUNCTION_MAPPING[model_name]], key=str.lower
    )

    return render_template("data_set/drilldown/analyze_data_form.html", form=form)


def get_default_args_for_analysis_function():
    function_name = request.args.get("function_name")
    target_model = request.args.get("obj_name")
    kwargs_dict = get_default_args(MODEL_FUNCTION_MAPPING[target_model][function_name])

    if "wafer_name" in kwargs_dict:
        kwargs_dict["wafer_name"] = request.args.get("wafer_name")

    if "die_x" in kwargs_dict:
        kwargs_dict["die_x"] = int(request.args.get("die_x"))

    if "die_y" in kwargs_dict:
        kwargs_dict["die_y"] = int(request.args.get("die_y"))

    if "dataset_id" in kwargs_dict:
        kwargs_dict["dataset_id"] = int(request.args.get("dataset_id"))

    return json.dumps(kwargs_dict, indent=4)


def get_batch_analysis_confirm_prompt(dataset_id: int):
    dataset = models.DataSet.query.get(dataset_id)

    response = _validate_study_analysis(dataset)
    if isinstance(response, Response):
        return response

    analyses, parameters = response
    drilldowns = get_relevant_dataset_drilldowns(dataset)

    if not drilldowns["drilldowns"]:
        return _flash_and_redirect(
            "Could not find drilldowns for dataset.", dataset.id, "warning"
        )

    form = DrillDownBatchAnalyzeForm()

    return render_template(
        "data_set/drilldown/batch_analysis_prompt.html",
        form=form,
        dataset=dataset,
        drilldowns=drilldowns,
        analyses=analyses,
        parameters=parameters,
    )


def trigger_batch_analysis_drilldowns(dataset_id: int):
    dataset = models.DataSet.query.get(dataset_id)

    analyses, parameters = _validate_study_analysis(dataset)
    drilldowns = get_relevant_dataset_drilldowns(dataset)

    form = request.form
    if form.get("cancel"):
        flash("Canceled batch drilldown analysis triggering.", category="warning")
        return redirect(url_for("frontend.dataset", dataset_id=dataset.id))

    if form.get("trigger_non_completed"):
        non_completed_drilldowns_to_trigger = drilldowns[
            "non_completed_triggerable_drilldowns"
        ]
        if not non_completed_drilldowns_to_trigger:
            flash(
                "Did not find any non-completed drilldowns to trigger.",
                category="warning",
            )
            return redirect(url_for("frontend.dataset", dataset_id=dataset.id))
        else:
            for drilldown in non_completed_drilldowns_to_trigger:
                _trigger_analysis_on_drilldown(drilldown, analyses, parameters)
            flash(
                "Successfully triggered analyses jobs for all non-completed drilldowns.",
                category="success",
            )
            return redirect(url_for("frontend.dataset", dataset_id=dataset.id))

    if form.get("trigger_non_por"):
        non_por_triggerable_drilldowns = drilldowns["non_por_triggerable_drilldowns"]
        if not non_por_triggerable_drilldowns:
            flash(
                "Did not find any drilldowns to trigger. All drilldowns marked as POR.",
                category="warning",
            )
            return redirect(url_for("frontend.dataset", dataset_id=dataset.id))
        else:
            for drilldown in non_por_triggerable_drilldowns:
                _trigger_analysis_on_drilldown(drilldown, analyses, parameters)
            flash(
                "Successfully triggered analyses jobs for all non-por drilldowns.",
                category="success",
            )
            return redirect(url_for("frontend.dataset", dataset_id=dataset.id))

    if form.get("trigger_por"):
        triggerable_drilldowns = drilldowns["drilldowns"]
        dataset_ids, wafer_names, die_ids, die_xs, die_ys = list(
            zip(*triggerable_drilldowns)
        )
        previous_analyses = get_drilldown_maaf_analyses(
            dataset_ids, wafer_names, die_xs, die_ys, multi=True
        )
        previous_analyses_ids = [analysis.id for analysis in previous_analyses]
        query = (
            update(models.Analysis)
            .values(is_por=False)
            .where(models.Analysis.id.in_(previous_analyses_ids))
        )
        models.db.session.execute(query)
        models.db.session.commit()

        for drilldown in triggerable_drilldowns:
            _trigger_analysis_on_drilldown(drilldown, analyses, parameters)
        flash(
            "Marked previous drilldown analyses as non-POR, set drilldown statuses to analysis completed non-POR, and triggered new analyses.",  # noqa
            category="success",
        )
        return redirect(url_for("frontend.dataset", dataset_id=dataset.id))


def _get_drilldown_details_from_form():
    model_name = request.form.get("obj_name")
    model_id = int(request.form.get("obj_id")) if request.form.get("obj_id") else None
    die_x = request.form.get("die_x")
    die_y = request.form.get("die_y")
    wafer_name = request.form.get("wafer_name")
    dataset_id = request.form.get("dataset_id")

    return model_name, model_id, die_x, die_y, wafer_name, dataset_id


def _get_default_function_args(model_name: str, model_id: int):
    args_dic = get_default_args(list(MODEL_FUNCTION_MAPPING[model_name].values())[0])
    args_dic[f"{model_name}_id"] = model_id

    return args_dic


def _trigger_analysis_from_form(model_name: str, model_id: int, form: FlaskForm):
    form.parameters.data = request.form.get("parameters")
    function_name = request.form.get("function_name") or form.function_name.data
    parameters = json.loads(form.parameters.data)
    parameters[f"{model_name}_id"] = model_id

    job_id = trigger_analysis_function_job(
        model_name, model_id, function_name, json.dumps(parameters)
    )
    if job_id:
        cloud_jobs_url = url_for("frontend.cloudjob", cloudjob_id=job_id)
        flash(
            f'Successfully triggered {function_name} on {model_name} #{model_id}. '
            f'Job ID: <a href="{cloud_jobs_url}" target="_blank">{job_id}.</a>',
        )
    else:
        flash(
            f"Successfully triggered {function_name} on {model_name} #{model_id}. Job ID {job_id}"
        )


def _validate_study_analysis(dataset: models.DataSet) -> Response | list[list[str], list[dict]]:
    if not dataset.study_meta:
        return _flash_and_redirect(
            "Dataset has no study_meta defined.", dataset.id, "warning"
        )

    analyses = dataset.study_meta.get("da2_analysis")
    parameters = dataset.study_meta.get("da2_analysis_parameters")

    if (analyses and not parameters) or (parameters and not analyses):
        return _flash_and_redirect(
            "You must provide both 'da2_analysis' and 'da2_analysis_parameters' or neither in the dataset study meta.",
            dataset.id,
            "danger",
        )

    if not isinstance(analyses, list):
        return _flash_and_redirect(
            f"The specified 'da2_analysis' for the dataset is not a valid list ({analyses}).",
            dataset.id,
            "danger",
        )

    if not isinstance(parameters, list):
        return _flash_and_redirect(
            f"The specified 'da2_analysis_parameters' for the dataset is not a valid list ({parameters}).",
            dataset.id,
            "danger",
        )

    validated_analyses = []
    for analysis_function in analyses:
        if (
            analysis_function.strip()
            not in MODEL_FUNCTION_MAPPING[models.Die.model_name]
        ):
            return _flash_and_redirect(
                f"Invalid die analysis function found in the dataset study meta: {analysis_function}.",
                dataset.id,
                "danger",
            )

        validated_analyses.append(analysis_function.strip())

    if len(validated_analyses or []) != len(parameters or []):
        return _flash_and_redirect(
            "You must provide the same number of list elements for 'da2_analysis' and 'da2_analysis_parameters'.",
            dataset.id,
            "danger",
        )

    modified_analysis_parameters = []

    for function_name, function_parameters in zip(validated_analyses, parameters):
        function_default_parameters = get_default_args(
            MODEL_FUNCTION_MAPPING[models.Die.model_name][function_name]
        )

        if not isinstance(function_parameters, dict):
            return _flash_and_redirect(
                f"The function parameters must be specified as a dictionary - problem value: {function_parameters}.",
                dataset.id,
                "danger",
            )

        for key in function_parameters.keys():
            if key not in function_default_parameters:
                return _flash_and_redirect(
                    f"The parameters passed to the function {function_name} are invalid - problem key: {key}.",
                    dataset.id,
                    "danger",
                )

        if not function_parameters:
            function_parameters = function_default_parameters
            for key in ["wafer_name", "dataset_id", "die_x", "die_y"]:
                if key in function_default_parameters:
                    function_parameters.pop(key, None)
        else:
            for k, v in function_default_parameters.items():
                if k not in function_parameters and k not in [
                    "wafer_name",
                    "dataset_id",
                    "die_x",
                    "die_y",
                ]:
                    function_parameters[k] = v
        modified_analysis_parameters.append(function_parameters)

        return validated_analyses, modified_analysis_parameters


def _trigger_analysis_on_drilldown(drilldown: tuple, analyses: list[str], parameters: list[dict]):
    for analysis, params in zip(analyses, parameters):
        analysis_default_args = get_default_args(MODEL_FUNCTION_MAPPING[models.Die.model_name][analysis])
        key_drilldown_key_mapping = {"wafer_name": drilldown[1], "die_x": drilldown[3], "die_y": drilldown[4]}
        params["dataset_id"] = drilldown[0]
        params["die_id"] = drilldown[2]
        for key, value in key_drilldown_key_mapping.items():
            if key in analysis_default_args:
                params[key] = value

    trigger_analysis_function_job(models.Die.model_name, drilldown[2], analysis, json.dumps(params))


def _flash_and_redirect(message: str, dataset_id: int, category: str):
    flash(message=message, category=category)

    if request.referrer:
        return redirect(request.referrer)

    return redirect(url_for("frontend.dataset", dataset_id=dataset_id))
