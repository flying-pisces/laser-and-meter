import json
from flask import abort, request
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.analysis_functions import (
    die_functions,
    device_group_functions,
    get_default_args,
    trigger_automatic_analysis_function_job,
    MODEL_FUNCTION_MAPPING,
)
from maskhub.analysis_functions.device import DEVICE_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
from maskhub.analysis_functions.measurement import MEASUREMENT_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
from maskhub.core.api.v2.crud import default_model_search
from maskhub.core.auth.startup import require_api_token
from maskhub.core.upsert import upsert
from maskhub.entities.die.api import parsers, schemas


die_api = Namespace("dies", "Die data")


@die_api.route("/", endpoint="dies")
class DiesResource(Resource):
    """All dies"""

    @die_api.expect(parsers.die_query)
    def get(self):
        return default_model_search(models.Die, parsers.die_query, schemas.Die)

    @die_api.expect(parsers.die)
    @die_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Create a new Die or return existing based on name and wafer id"""
        args = parsers.die.parse_args()
        meta = args.get("meta") or "{}"
        try:
            meta_dict = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse die metadata as JSON: {str(e)}.")

        args["meta"] = meta_dict
        die = upsert(models.Die, args, "name", "wafer_id", "meta")
        return schemas.Die().dump(die)


@die_api.route("/<int:id>/runs/<int:run_id>/analysis")
class TriggerDieRunDeviceGroupAnalysis(Resource):
    """
    Searches for the mask analysis configuration for device groups that
    have been measured for the given die ID and run ID and triggers the corresponding analyses.
    """

    @die_api.expect(parsers.die_analysis)
    @die_api.doc(security="apikey")
    @require_api_token()
    def post(self, id, run_id):
        device_group_names = request.form.get("device_group_names")
        device_group_names = [d.strip() for d in device_group_names.split(",")]

        die = models.Die.query.get(id)
        if not die:
            abort(404, f"Could not find die with id {id} in the database.")

        run = models.Run.query.get(run_id)
        if not run:
            abort(404, f"Could not find run with id {run_id} in the database.")

        query = (
            models.Die.query.join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .filter(models.Run.id == run_id)
            .filter(models.Die.id == id)
        )
        die_analysis_configuration = (
            query.filter(models.DeviceGroup.name.in_(device_group_names))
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
        measurement_analysis_configuration = (
            query.filter(models.Cell.meta["measurement_analysis"] != "null")
            .with_entities(
                models.Measurement.id,
                models.Device.id,
                models.Cell.meta["measurement_analysis"],
                models.Cell.meta["measurement_analysis_parameters"],
            )
            .distinct()
            .all()
        )

        for die_id, run_id, device_group_id, device_group, die_analysis, die_analysis_parameters in die_analysis_configuration:
            for analysis, parameters in zip(die_analysis, die_analysis_parameters):
                if analysis in MODEL_FUNCTION_MAPPING[models.Die.model_name]:
                    parameters["die_id"] = die_id
                    default_args = get_default_args(die_functions[analysis])
                    if "run_id" in default_args:
                        parameters["run_id"] = run_id
                    if "device_group_id" in default_args:
                        parameters["device_group_id"] = device_group
                    trigger_automatic_analysis_function_job(
                        models.Die.model_name,
                        die_id,
                        analysis,
                        json.dumps(parameters),
                    )
                elif analysis in MODEL_FUNCTION_MAPPING[models.DeviceGroup.model_name]:
                    parameters["device_group_id"] = device_group_id
                    default_args = get_default_args(device_group_functions[analysis])
                    if "run_id" in default_args:
                        parameters["run_id"] = run_id
                    if "die_id" in default_args:
                        parameters["die_id"] = die_id
                    trigger_automatic_analysis_function_job(
                        models.DeviceGroup.model_name,
                        device_group_id,
                        analysis,
                        json.dumps(parameters),
                    )

        for m_id, d_id, measurement_analysis, measurement_analysis_parameters in measurement_analysis_configuration:
            for analysis, parameters in zip(measurement_analysis, measurement_analysis_parameters):
                if analysis in MODEL_FUNCTION_MAPPING[models.Device.model_name] and analysis in DEVICE_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER:
                    parameters["device_id"] = d_id
                    trigger_automatic_analysis_function_job(
                        models.Device.model_name,
                        d_id,
                        analysis,
                        json.dumps(parameters),
                    )
                elif (
                    analysis in MODEL_FUNCTION_MAPPING[models.Measurement.model_name]
                    and analysis in MEASUREMENT_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER
                ):
                    parameters["measurement_id"] = m_id
                    trigger_automatic_analysis_function_job(
                        models.Measurement.model_name,
                        m_id,
                        analysis,
                        json.dumps(parameters),
                    )
        return {"Success": die.id}
