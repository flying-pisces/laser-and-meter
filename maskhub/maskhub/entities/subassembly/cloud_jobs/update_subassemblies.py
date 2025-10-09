import requests
from copy import deepcopy
from datetime import datetime, timezone
from flask import current_app
from maskhub import models
from maskhub.lambdas import get_lambda_context
from maskhub.lambdas.scheduled import send_mail_and_return_error_code
from maskhub.entities.subassembly.mes_queries import get_subassembly_items_to_update
from typing import Tuple


def lambda_handler(event, context):
    """
    Function that runs every 12 hours to sync subassemblies from MES into MaskHub.
    Uses a query which already filters to those out-of-sync records.
    """
    with get_lambda_context():
        try:
            current_app.logger.info("Acquiring MES subassemblies to upload or update.")
            records_to_ingest = get_subassembly_items_to_update()

            current_app.logger.info(f"Found {len(records_to_ingest)} subassemblies to perform operations.")

            if records_to_ingest:
                db_subassembly_ids_to_update, container_names_to_update = get_db_subassembly_and_container_names_to_update(
                    records_to_ingest
                )
                assert len(container_names_to_update) == len(set(container_names_to_update))

                records_to_upload, records_to_update = get_records_to_upload_and_update(records_to_ingest, container_names_to_update)

                current_app.logger.info(f"{len(records_to_upload)} subassemblies are new since last sync with MES.")
                current_app.logger.info(f"{len(records_to_update)} subassemblies have been updated in MES.")
                if records_to_upload:
                    for record in records_to_upload:
                        record["mes_last_changed_date"] = record["mes_last_changed_date"].isoformat()
                        record["last_changed_date"] = datetime.now(timezone.utc).isoformat()
                        try:
                            response = post_subassembly(record)
                        except AttributeError:
                            current_app.logger.warning(f"Error posting subassembly {record['container_name']}")
                            continue
                        if response.status_code == 200:
                            current_app.logger.info(f"Posted Subassembly {record['container_name']}.")
                        else:
                            message = f"Failed to post subassembly with data: {record}."
                            current_app.logger.error(message)
                            raise ValueError(message)

                if records_to_update:
                    order_index = {container_name: idx for idx, container_name in enumerate(container_names_to_update)}
                    sorted_records_to_update = sorted(records_to_update, key=lambda record: order_index[record["container_name"]])

                    for db_id, record in zip(db_subassembly_ids_to_update, sorted_records_to_update):
                        record["mes_last_changed_date"] = record["mes_last_changed_date"].isoformat()
                        record["last_changed_date"] = datetime.now(timezone.utc).isoformat()
                        record.pop("container_name")
                        response = edit_subassembly(db_id, record)
                        if response.status_code == 200:
                            current_app.logger.info(f"Updated subassembly {db_id}.")
                        else:
                            message = f"Failed to update subassembly with data: {record}."
                            current_app.logger.error(message)
                            raise ValueError(message)

            return {"statusCode": 200}

        except Exception:
            return send_mail_and_return_error_code(job_name="update-subassemblies")

        finally:
            models.db.session.close()


def get_db_subassembly_and_container_names_to_update(records: dict) -> Tuple[list[int], list[str]]:
    container_names = [record["container_name"] for record in records]
    db_records_to_update = (
        models.Subassembly.query.filter(models.Subassembly.container_name.in_(container_names))
        .with_entities(models.Subassembly.id, models.Subassembly.container_name)
        .all()
    )
    db_subassembly_ids_to_update = [db_record[0] for db_record in db_records_to_update]
    container_names_to_update = [db_record[1] for db_record in db_records_to_update]

    return db_subassembly_ids_to_update, container_names_to_update


def get_records_to_upload_and_update(records: dict, container_names_to_update: list[str]) -> Tuple[list[dict], list[dict]]:
    records_to_upload = []
    records_to_update = []

    for record in records:
        if record["container_name"] in container_names_to_update:
            records_to_update.append(record)
        else:
            records_to_upload.append(record)

    return records_to_upload, records_to_update


def post_subassembly(data: dict):
    post_subassembly_url = get_subassemblies_url()
    subassembly_record = deepcopy(data)
    record_mfg_order_name = subassembly_record.pop("mfg_order_name")
    subassembly_record["subassembly_request_id"] = get_db_subassembly_request_id(record_mfg_order_name)

    if current_app.config["TESTING"]:
        response = requests.post(post_subassembly_url, data=subassembly_record)
    else:
        response = requests.post(
            post_subassembly_url,
            data=subassembly_record,
            headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
        )

    return response


def edit_subassembly(subassembly_id: int, data: dict):
    edit_subassembly_url = get_subassemblies_url()

    if edit_subassembly_url.endswith("/"):
        edit_subassembly_url += str(subassembly_id)
    else:
        edit_subassembly_url += f"/{subassembly_id}"

    subassembly_record = deepcopy(data)
    record_mfg_order_name = subassembly_record.pop("mfg_order_name")
    subassembly_record["subassembly_request_id"] = get_db_subassembly_request_id(record_mfg_order_name)

    if current_app.config["TESTING"]:
        response = requests.put(edit_subassembly_url, data=subassembly_record)
    else:
        response = requests.put(
            edit_subassembly_url,
            data=subassembly_record,
            headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")},
        )

    return response


def get_subassemblies_url() -> str:
    return f"{current_app.config.get('API_URL')}/subassemblies"


def get_db_subassembly_request_id(mfg_order_name: str) -> int | None:
    if "SAR-" in mfg_order_name:
        sar_id = int(mfg_order_name.split("SAR-")[1])
        subassembly_request = models.SubassemblyRequest.query.get(sar_id)
        if not subassembly_request:
            subassembly_request = models.SubassemblyRequest.query.filter(
                models.SubassemblyRequest.name.ilike(mfg_order_name + "%")
            ).one_or_none()
        return subassembly_request.id
