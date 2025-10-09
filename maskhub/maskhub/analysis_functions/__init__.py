import inspect
import copy
import json
from flask import current_app
from maskhub import jobs, models
from maskhub.entities import spec
from maskhub.analysis_functions.attachment import FUNCTION_LOOKUP as attachment_functions
from maskhub.analysis_functions.dataset import FUNCTION_LOOKUP as dataset_functions
from maskhub.analysis_functions.device import FUNCTION_LOOKUP as device_functions
from maskhub.analysis_functions.device_group import FUNCTION_LOOKUP as device_group_functions
from maskhub.analysis_functions.die import FUNCTION_LOOKUP as die_functions
from maskhub.analysis_functions.measurement import FUNCTION_LOOKUP as measurement_functions
from maskhub.analysis_functions.run import FUNCTION_LOOKUP as run_functions
from maskhub.analysis_functions.subassembly import FUNCTION_LOOKUP as subassembly_functions
from maskhub.analysis_functions.validators import EXACTLY_ONE_KEYS
from maskhub.analysis_functions.wafer import FUNCTION_LOOKUP as wafer_functions
from maskhub.analysis_functions.wrapper import validate_and_commit_analysis


MODEL_FUNCTION_MAPPING = {
    "measurement": measurement_functions,
    "die": die_functions,
    "wafer": wafer_functions,
    "run": run_functions,
    "subassembly": subassembly_functions,
    "dataset": dataset_functions,
    "device": device_functions,
    "devicegroup": device_group_functions,
    "attachment": attachment_functions,
}


def get_default_args(func):
    signature = inspect.signature(func)

    return {k: v.default for k, v in signature.parameters.items() if v.default is not inspect.Parameter.empty}


def trigger_analysis_function_job(model_name: str, model_id: int, function_name: str, parameters: str, default_args: dict = None):
    return _trigger_evaluate_analysis_function_job(
        evaluate_analysis_function, model_name, model_id, function_name, parameters, default_args
    )


def trigger_automatic_analysis_function_job(
    model_name: str,
    model_id: int,
    function_name: str,
    parameters: str,
    default_args: dict = None,
):
    """
    For queue/lambda with no concurrent execution limits.
    """
    return _trigger_evaluate_analysis_function_job(
        evaluate_analysis_function_auto, model_name, model_id, function_name, parameters, default_args
    )


def _trigger_evaluate_analysis_function_job(
    evaluation_function,
    model_name: str,
    model_id: int,
    function_name: str,
    parameters: str,
    default_args: dict = None,
):
    if function_name in MODEL_FUNCTION_MAPPING[model_name]:
        # initalize job_parameters with the defaults
        job_parameters = default_args or get_default_args(MODEL_FUNCTION_MAPPING[model_name][function_name])
        # overwrite the defaults with explicitly set parameters
        for k, v in json.loads(parameters).items():
            if k in job_parameters or k in EXACTLY_ONE_KEYS:
                job_parameters[k] = v
            else:
                # ignore parameters that were not expected
                current_app.logger.warning(f"Analysis function: {function_name} received unexpected parameter '{k}'")
        message_body = dict(
            function_name=function_name,
            parameters=job_parameters,
            job_type=models.CloudJobType.analysis.value,
            target_model=model_name,
        )
        return jobs.enqueue_or_trigger(
            evaluation_function,
            name=f"Triggered {function_name} on {model_name} # {model_id}",
            message_body=message_body,
        )
    else:
        current_app.logger.warning(f"Could not find {model_name} analysis function: {function_name}.")


def evaluate_analysis_function(function_name, target_model, parameters, job_id=None):
    jobs.set_progress(0, "Obtaining function callable", job_id)
    function = MODEL_FUNCTION_MAPPING[target_model][function_name]
    jobs.set_progress(25, "Triggering function call", job_id)
    parameters_copy = copy.deepcopy(parameters)
    results = function(**parameters_copy)
    jobs.set_progress(50, "Validating and pushing to data model", job_id)
    analysis = validate_and_commit_analysis(results, parameters, function.__name__)
    jobs.set_progress(75, "Triggering spec limits", job_id)
    spec.match_specs_and_bin_results(analysis)


def evaluate_analysis_function_auto(function_name, target_model, parameters, job_id=None):
    evaluate_analysis_function(function_name, target_model, parameters, job_id)


def trigger_manifest_configured_die_run_device_group_analysis_by_run_id(run_id: int) -> None:
    die_analysis_configuration = (
        models.Die.query.join(models.Measurement)
        .join(models.Run)
        .join(models.Device)
        .join(models.Cell)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Run.id == run_id)
        .filter(models.Cell.meta["die_analysis"] != "null")
        .with_entities(
            models.Die.id,
            models.Run.id,
            models.DeviceGroup.id,
            models.DeviceGroup.name,
            models.Cell.meta["die_analysis"],
            models.Cell.meta["die_analysis_parameters"],
        )
        .distinct()
        .all()
    )

    default_args_map = {
        k: get_default_args(v)
        for model in [models.Die.model_name, models.DeviceGroup.model_name]
        for k, v in MODEL_FUNCTION_MAPPING.get(model, {}).items()
    }
    for die_id, run_id, device_group_id, device_group, die_analysis, die_analysis_parameters in die_analysis_configuration:
        for analysis, parameters in zip(die_analysis, die_analysis_parameters):
            if analysis in MODEL_FUNCTION_MAPPING[models.Die.model_name]:
                parameters["die_id"] = die_id
                if default_args_map.get(analysis):
                    default_args = default_args_map[analysis]
                    if "run_id" in default_args:
                        parameters["run_id"] = run_id
                    if "device_group_id" in default_args:
                        parameters["device_group_id"] = device_group
                    trigger_automatic_analysis_function_job(
                        models.Die.model_name, die_id, analysis, json.dumps(parameters), default_args=default_args
                    )
            elif analysis in MODEL_FUNCTION_MAPPING[models.DeviceGroup.model_name]:
                parameters["device_group_id"] = device_group_id
                if default_args_map.get(analysis):
                    default_args = default_args_map[analysis]
                    if "run_id" in default_args:
                        parameters["run_id"] = run_id
                    if "die_id" in default_args:
                        parameters["die_id"] = run_id
                    trigger_automatic_analysis_function_job(
                        models.DeviceGroup.model_name, device_group_id, analysis, json.dumps(parameters), default_args=default_args
                    )


def load_maaf_measurement_table(obj, rows: list[models.Measurement]):
    return dict(maaf_table=get_maaf_measurement_table(rows))


def get_maaf_measurement_table(measurements: list[models.Measurement]) -> list[int]:
    ids = [measurement.id for measurement in measurements]
    maaf_measurements = (
        models.Measurement.query.join(
            models.measurement_analysis_association, models.Measurement.id == models.measurement_analysis_association.c.measurement_id
        )  # noqa
        .filter(models.Measurement.id.in_(ids))
        .with_entities(models.Measurement.id)
        .distinct()
        .all()
    )
    return [m.id for m in maaf_measurements]
