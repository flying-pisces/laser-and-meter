import logging
from datetime import datetime, timedelta

import pandas as pd

from maskhub import models
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from maskhub.entities.test_request.frontend import set_status
from maskhub.entities.test_request.auto_completion import (
    get_top_test_request_measurements,
    validate_expected_material_counts,
    heuristic_check,
    publish_dataset,
)
from maskhub.entities.test_request.enums import TestRequestStatus

logger = logging.getLogger(__name__)


def get_recent_test_requests(scheduled_period_hour: int = 1):
    measurement_threshold = datetime.now() - timedelta(hours=scheduled_period_hour)

    # get all test request ids that have a measurement from the past hour
    current_test_requests = (
        models.TestRequest.query.join(models.Run)
        .join(models.Measurement)
        .filter(models.Measurement.timestamp > measurement_threshold)
        .distinct()
        .all()
    )

    return current_test_requests


def lambda_handler(event, context):
    """
    Finds completed test requests and creates a maskhub dataset of the data
    based on heuristics, completion time, and if the measurement is bad
    """
    with get_lambda_context():
        try:
            # Query data from the test requests table joined with Run table to identify
            # Runs that have measurements added in the past 1 hour
            # TODO do we need to account for race conditions for measurements posted on the hour?
            logger.info("Searching for recent test requests")
            current_test_requests = get_recent_test_requests()
            logger.info(f"Found recent test requests: {current_test_requests}")
            for tr in current_test_requests:
                # only run auto complete logic on wafer tests
                if tr.meta.get("form_data", {}).get("test_type") != "Wafer" or tr.is_npi:
                    continue
                try:
                    logger.info(f"Test Request {tr} checking for completion")
                    # get the top measurement of each wafer die device type ordered by the best
                    # heuristic performance, recency(timestampd desc)
                    top_measurements = get_top_test_request_measurements(tr)
                    # check if all requested chips + devices have been measured at least once
                    if validate_expected_material_counts(tr, top_measurements):
                        # Of the top measurements of each wafer die device type check if the combined heuristic pass
                        if heuristic_check(top_measurements):
                            logger.info(f"All die of {tr} passed heuristic check. Marking as complete")
                            set_status(tr, new_status=TestRequestStatus.completed)

                            dataset_name = f"Completed Test Request Data #{tr.id}"
                            publish_dataset(tr, dataset_name, measurement_list=pd.DataFrame(top_measurements)["measurement_id"].to_list())
                except Exception as e:
                    logger.error(f"Could not auto-complete test request {tr} with exception: {e}")
            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="completed-test-request-measurements")
        finally:
            models.db.session.close()
