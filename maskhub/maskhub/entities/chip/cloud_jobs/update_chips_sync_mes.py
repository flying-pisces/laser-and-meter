from flask import current_app
import requests
from datetime import datetime, timedelta

from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from maskhub.lambdas import get_lambda_context
from maskhub import models
from maskhub.entities.chip.mes_queries import get_chips_from_mes


def lambda_handler(event, context):
    """
    Function that runs every 1 hour to sync chips from MES into MaskHub.
    """
    with get_lambda_context():
        try:
            current_app.logger.info("Acquiring MES chips to upload or update.")
            three_days_ago = (datetime.now() - timedelta(days=3)).strftime(
                "%Y-%m-%d %H:%M:%S.000"
            )
            chips_to_ingest = get_chips_from_mes(three_days_ago)

            current_app.logger.info(f"Found {len(chips_to_ingest)} chips to ingest.")

            if chips_to_ingest:
                for chip in chips_to_ingest:
                    response = post_chip(chip)

                    if response.status_code == 200:
                        if current_app.config["TESTING"]:
                            current_app.logger.info(
                                f"Posted Chip {response.json['name']}."
                            )
                        else:
                            current_app.logger.info(
                                f"Posted Chip {response.json()['name']}."
                            )
                    else:
                        message = f"Failed to post chip with data: {chip}."
                        current_app.logger.error(message)

            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="update-chips-sync-mes")

        finally:
            models.db.session.close()


def post_chip(data: dict):
    post_chip_url = _get_chip_url()
    if current_app.config["TESTING"]:
        response = requests.post(post_chip_url, data=data)
    else:
        response = requests.post(
            post_chip_url,
            data=data,
            headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
        )
    return response


def _get_chip_url() -> str:
    post_chip_url = f"{current_app.config.get('API_URL')}"

    if post_chip_url.endswith("/"):
        post_chip_url += "chips/mes_sync"
    else:
        post_chip_url += "/chips/mes_sync"

    return post_chip_url
