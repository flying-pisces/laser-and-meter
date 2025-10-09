import pandas as pd
import numpy as np
import re
from flask import current_app
from maskhub import models
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from sqlalchemy import text


def lambda_handler(event, context):
    """
    Creates a denormalised view for wafer settings and stores them into 'wafers_settings' table
    """
    with get_lambda_context():
        try:
            # Query data from Wafer and Lot table
            query = (
                models.Wafer.query.join(models.Lot)
                .filter(models.Wafer.meta != "null")
                .with_entities(
                    models.Wafer.id,
                    models.Wafer.name,
                    models.Lot.id,
                    models.Lot.name,
                    models.Wafer.meta,
                )
                .all()
            )
            data = pd.DataFrame(
                query, columns=["wafer_id", "wafer_name", "lot_id", "lot_name", "meta"]
            )

            # Data Cleaning and denormalize
            meta = data.pop("meta")
            meta = meta.apply(pd.Series)
            meta = meta.replace(np.nan, None)
            denorm_wafer_setting = data.join(meta, rsuffix="_meta").reset_index(drop=True)
            denorm_wafer_setting.columns = (
                denorm_wafer_setting.columns.str.lower().str.strip()
            )
            denorm_wafer_setting.columns = [
                re.sub("[^a-zA-Z0-9]+", "_", _) for _ in denorm_wafer_setting.columns
            ]

            denorm_wafer_setting = denorm_wafer_setting.loc[
                :, ~denorm_wafer_setting.columns.duplicated()
            ]
            # Populate wafer_settings table
            denorm_wafer_setting.to_sql(
                name="wafer_settings",
                con=models.db.engine,
                if_exists="replace",
                index=False,
            )
            if current_app.config.get("ENVIRONMENT") == "production":
                models.db.session.execute(
                    text("""GRANT SELECT ON public.wafer_settings TO readonly;""")
                )
                models.db.session.commit()
            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(
                job_name="create-wafer-settings-denorm-views"
            )

        finally:
            models.db.session.close()
