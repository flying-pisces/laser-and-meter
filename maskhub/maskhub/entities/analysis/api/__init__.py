import base64
import io
import json
from flask import abort, request
from flask_restx import Namespace, Resource
from json.decoder import JSONDecodeError
from maskhub import models
from maskhub.analysis_functions import MODEL_FUNCTION_MAPPING, trigger_analysis_function_job
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.wrapper import validate_and_commit_analysis
from maskhub.entities.analysis.api import parsers, schemas
from maskhub.entities.attachment.crud import validate_target_model_instance
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.storage import get_analysis_file
from sqlalchemy import update

analysis_api = Namespace("analysis", "Analysis generated from maskhub")


@analysis_api.route("/", endpoint="analysis")
class AnalysisResource(Resource):
    @analysis_api.expect(parsers.analysis_post)
    @analysis_api.doc(security="apikey")
    @require_api_token(roles=[roles.USER, roles.MEASUREMENT_ADMIN, roles.ADMIN])
    def post(self):
        args = parsers.analysis_post.parse_args()
        software_name = args.get("software_name")
        software_version = args.get("version")

        if software_version and not software_name:
            abort(400, "You must provide a software name if a software version is supplied.")

        if software_name and software_name != "maskhub" and not software_version:
            abort(400, "You must provide a software version if the software name is not 'maskhub'.")

        try:
            validate_target_model_instance(args["target_model_name"].lower(), args["target_model_id"])
            target_model_key_val = {f"{args['target_model_name'].lower()}_id": args["target_model_id"]}
            summary_plot, supplementary_plots = _extract_plots_from_request_files()
            result = AnalysisFunctionOutput(
                **json.loads(args["result"]), summary_plot=summary_plot, supplementary_plots=supplementary_plots, **target_model_key_val
            )
            analysis = validate_and_commit_analysis(result, parameters=json.loads(args["parameters"]), function_name=args["function_name"])
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.Analysis().dump(analysis)


@analysis_api.route("/<id>")
class GetAnalysisByID(Resource):
    def get(self, id):
        analysis = models.Analysis.query.get(id)

        if not analysis:
            abort(404, "Could not find the given analysis ID in the database.")

        analysis_dict = schemas.Analysis().dump(analysis)

        plots = {}
        if analysis.supplementary_plots:
            for sp_title, sp_png in analysis.supplementary_plots.items():
                file_content = get_analysis_file(analysis, sp_png).read()
                encoded_content = base64.b64encode(file_content).decode("utf-8")
                plots[sp_title] = encoded_content

        summary_plot_content = get_analysis_file(analysis, analysis.summary_plot).read()
        encoded_summary_content = base64.b64encode(summary_plot_content).decode("utf-8")
        plots["Summary"] = encoded_summary_content

        analysis_dict["plots"] = plots

        return analysis_dict


@analysis_api.route("/batch", endpoint="analysis_batch")
class AnalysisBatchResource(Resource):
    """Trigger analysis on many target model ids"""

    def _get_batch_params(self):
        target_model = request.args.get("target_model")
        function_name = request.args.get("function_name")
        parameters = request.form.get("parameters")
        ids = request.form.get("ids")

        return target_model, function_name, parameters, ids

    @analysis_api.expect(parsers.analysis)
    def post(self):
        target_model, function_name, parameters, ids = self._get_batch_params()
        id_list = self._get_id_list(ids)
        parameters = self._get_parameters(parameters)

        jobs = []
        for model_id in id_list:
            specific_params = parameters.copy()
            specific_params[f"{target_model}_id"] = model_id
            jobs.append(
                trigger_analysis_function_job(
                    target_model,
                    model_id,
                    function_name,
                    json.dumps(specific_params),
                )
            )

        if [job for job in jobs if job]:
            return {"Successfully Triggered Jobs": jobs}

        return {"Successfully Triggered Jobs": True}

    @staticmethod
    def _get_id_list(ids: str) -> list[int]:
        return [int(v) for v in ids.split(",")]

    @staticmethod
    def _get_parameters(parameters: str):
        try:
            return json.loads(parameters)
        except JSONDecodeError:
            raise ValueError(f"Malformed parameters passed to function: {parameters}.")


@analysis_api.route("/flag", endpoint="analysis_mark_flags")
class AnalysisMarkFlagsResource(Resource):
    @analysis_api.expect(parsers.analysis_flag)
    @analysis_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self):
        args = parsers.analysis_flag.parse_args()
        ids = args.get("ids", [])
        flag = args.get("flag").lower().strip()

        if flag not in ["por", "bad", "clear"]:
            abort(400, "Valid values for flag are 'por', 'bad', or 'clear'.")

        por_flag = True if flag == "por" else False
        bad_flag = True if flag == "bad" else False

        analyses = models.Analysis.query.filter(models.Analysis.id.in_(args.get("ids"))).with_entities(models.Analysis.id).all()
        found_ids = {a.id for a in analyses}
        provided_ids = set(ids)
        missing_ids = provided_ids - found_ids
        if missing_ids:
            abort(400, "Could not find some analyses ids in the database.")

        update_statement = update(models.Analysis).where(models.Analysis.id.in_(args.get("ids"))).values(is_bad=bad_flag, is_por=por_flag)
        try:
            models.db.session.execute(update_statement)
            models.db.session.commit()
        except Exception as e:
            models.db.session.rollback()
            abort(500, f"An error occurred while updating the database: {str(e)}")

        return {"statusCode": 200}


@analysis_api.route("/model_mapping_functions", endpoint="analysis_model_mapping_functions")
class AnalysisModelMappingFunctions(Resource):
    """return analysis functions in model mapping"""

    @analysis_api.expect(parsers.analysis_model_function_mapping)
    def get(self):
        args = parsers.analysis_model_function_mapping.parse_args()
        target_model = args.get("target_model")
        try:
            function_list = list(MODEL_FUNCTION_MAPPING[target_model].keys())
        except KeyError:
            abort(400, description="target_model is invalid")
        return function_list


def _extract_plots_from_request_files():
    files = request.files.getlist("files")

    summary_plot = None
    supplementary_plots = {}

    for f in files:
        filename = f.filename
        file_content = io.BytesIO(f.read())

        if filename == "summary_plot":
            if summary_plot is not None:
                abort(400, "Multiple summary_plot files found. Only one is allowed.")
            summary_plot = file_content
        else:
            supplementary_plots[filename] = file_content

    if summary_plot is None:
        abort(400, "A file named summary_plot is required in the files provided.")

    return summary_plot, supplementary_plots
