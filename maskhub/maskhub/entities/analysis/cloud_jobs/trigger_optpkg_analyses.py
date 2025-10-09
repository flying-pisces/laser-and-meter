import requests
from flask import current_app
from maskhub import models
from datetime import datetime, timedelta
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from maskhub.analysis_functions.run import (
    optpkg_f2c_attach_extraction,
    optpkg_PCL_extraction,
    optpkg_cryo_cycling_extraction
)


PROJECT_ANALYSIS_MAPPING = {
    89: [optpkg_f2c_attach_extraction],
    86: [optpkg_PCL_extraction, optpkg_cryo_cycling_extraction]
}


def lambda_handler(event, context):
    """
    Triggers a run analysis for any runs within a project which have received measurements in the last two hours.
    """
    with get_lambda_context():
        try:
            mapping_project_ids = list(PROJECT_ANALYSIS_MAPPING.keys())
            projects = models.Project.query.filter(models.Project.id.in_(mapping_project_ids)).all()

            if not projects:
                raise LookupError(f"Could not find project with IDs {mapping_project_ids} in the database.")

            project_runs_with_measurements_in_last_three_hours = (
                models.Run.query.join(models.Project)
                .join(models.Measurement)
                .filter(models.Project.id.in_(mapping_project_ids))
                .filter(models.Measurement.timestamp >= (datetime.now() - timedelta(hours=2, minutes=5)))
                .with_entities(models.Run.id.label("run_id"), models.Project.id.label("project_id"))
                .distinct()
            ).all()

            if not project_runs_with_measurements_in_last_three_hours:
                current_app.logger.info("No project runs where found in the last three hours.")
                return {"statusCode": 200}
            else:
                runs_by_project = {}
                for entry in project_runs_with_measurements_in_last_three_hours:
                    runs_by_project.setdefault(entry.project_id, []).append(entry.run_id)

                for project_id, run_ids in runs_by_project.items():
                    for analysis_function in PROJECT_ANALYSIS_MAPPING[project_id]:
                        analysis_func_name = analysis_function.__name__
                        current_app.logger.info(f'Found the following runs to trigger {analysis_func_name} on: {run_ids}')
                        _trigger_run_analyses(
                            models.Run.model_name,
                            analysis_func_name,
                            ",".join([str(rid) for rid in run_ids])
                        )
                return {"statusCode": 200}
        except Exception:
            return send_mail_and_return_error_code(
                job_name="trigger-optpkg-analyses"
            )
        finally:
            models.db.session.close()


def _trigger_run_analyses(target_model_name: str, function_name: str, run_ids: list[str]):
    params = {
        "target_model": target_model_name,
        "function_name": function_name
    }
    data = {
        "parameters": '{}',
        "ids": run_ids
    }
    requests.post(f'{current_app.config.get("API_URL")}/analysis/batch', params=params, data=data)
