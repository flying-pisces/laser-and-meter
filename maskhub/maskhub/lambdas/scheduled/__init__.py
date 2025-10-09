import traceback
from flask import current_app
from maskhub import models
from maskhub.core import mail
from maskhub.lambdas import get_lambda_context
from sqlalchemy import text

FAILED_JOB_ADDRESS = "data@psiquantum.com"


def run_job_query(job_name: str, query: str):
    with get_lambda_context():
        try:
            models.db.session.execute(text(query))
            models.db.session.commit()

            return {"statusCode": 200}
        except Exception:
            return send_mail_and_return_error_code(job_name=job_name)
        finally:
            models.db.session.close()


def send_mail_and_return_error_code(job_name):
    message = mail.build_email(
        f"Job {job_name} failed in {current_app.config.get('ENVIRONMENT')}",
        (FAILED_JOB_ADDRESS),
        "scheduled_lambdas/failed_job_email.html",
        {"job_name": job_name, "error": traceback.format_exc()},
    )
    mail.send_email(message)

    return {"statusCode": 500}
