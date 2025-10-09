import requests
from flask import current_app
from maskhub import models
from datetime import datetime, timedelta
from sqlalchemy import func, or_
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code


def lambda_handler(event, context):
    """
    Triggers run, die, device group analyses that have not been triggered by psiqtest if posted in the last two hours
    """
    with get_lambda_context():
        try:
            relevant_data = (
                models.Die.query.join(models.Measurement)
                .join(models.Run)
                .join(models.Device)
                .join(models.Cell)
                .join(models.device_device_group_association)
                .join(models.DeviceGroup)
                .with_entities(
                    models.Run.id,
                    models.Die.id,
                    func.array_agg(models.DeviceGroup.name),
                )
                .filter(or_(models.Cell.meta["measurement_analysis"] != "null", models.Cell.meta["die_analysis"] != "null"))
                .filter(models.DeviceGroup.name.isnot(None))
                .filter(models.Measurement.timestamp >= (datetime.now() - timedelta(hours=2, minutes=5)))
                .group_by(models.Run.id, models.Die.id)
                .all()
            )
            if not relevant_data:
                current_app.logger.warning("Could not find any run, die, device group to trigger analyses on")
                return {"statusCode": 200}

            current_app.logger.info(f"Found data to trigger analyses on: {relevant_data}")

            for request_data in relevant_data:
                run_id, die_id, device_group_names = request_data
                _trigger_die_run_device_group_analyses(run_id=run_id, die_id=die_id, device_group_names=list(set(device_group_names)))

            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="trigger-die-run-device-group-analyses")

        finally:
            models.db.session.close()


def _trigger_die_run_device_group_analyses(run_id: int, die_id: int, device_group_names: list[str]):
    requests_url = "/".join(
        [
            current_app.config.get("API_URL"),
            "dies",
            str(die_id),
            "runs",
            str(run_id),
            "analysis",
        ]
    )
    data = {"device_group_names": ",".join(device_group_names)}
    response = requests.post(
        requests_url,
        data=data,
        headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
    )

    return response
