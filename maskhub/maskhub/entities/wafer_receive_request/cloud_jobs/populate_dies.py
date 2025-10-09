from datetime import datetime, timedelta, timezone
from flask import current_app
from maskhub import models
from maskhub.core.upsert import upsert
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code


def lambda_handler(event, context):
    with get_lambda_context():
        try:
            current_app.logger.info("Acquiring WRRs to populate dies.")
            wrrs = models.WaferReceiveRequest.query.filter(
                models.WaferReceiveRequest.received_date >= datetime.now(timezone.utc) - timedelta(hours=1, minutes=5)
            ).all()
            current_app.logger.info(f"Found {len(wrrs)} to populate dies from.")
            for wrr in wrrs:
                if wrr.validation_lot.mask.testsite:
                    current_app.logger.info(f"Parsing testsite for WRR {wrr.id}: {wrr.validation_lot.mask.testsite}")
                    die_coordinates = wafermap_to_coordinates(wrr.validation_lot.mask.testsite)
                    current_app.logger.info(f"Found {len(die_coordinates)} dies")
                    for wafer in wrr.wafers:
                        current_app.logger.info(f"Populating dies for wafer {wafer.id}.")
                        for die_x, die_y in die_coordinates:
                            upsert(
                                models.Die,
                                {"wafer_id": wafer.id, "name": f"Die_{die_x}_{die_y}", "x": die_x, "y": die_y},
                                "wafer_id",
                                "name",
                                "x",
                                "y",
                            )
            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="update-subassemblies")

        finally:
            models.db.session.close()
