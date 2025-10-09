import json
import math
import requests
from datetime import datetime
from flask import current_app
from maskhub import models
from maskhub.mes.auth import get_basic_auth
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.configuration import get_unique_wafer_ids_in_material_details
from typing import Union


MES_DIE_TYPE_NAME = "Chip"


def load_test_request_material_data_into_mes(product_name: str, request_data: list[dict[str, Union[str, int]]]):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if not request_data:
        return "Nothing to submit to MES."

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/UnitStart/SubmitMaskhubUnitStart"
        params = {
            "ProductName": product_name,
            "psiOwner": "Engineering",
            "maskArrayDatas": request_data,
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code == 200:
            return response.text
        else:
            return f"Failed to upload to MES: {response.text}"


def load_test_request_test_data_into_mes(test_request: models.TestRequest):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        test_request_form_data = test_request.meta.get("form_data", {})
        # TODO: MES needs to make sure it is available in the common service
        url = f"{server}/api/psiTestRequest/SubmitTestRequest".replace(":8081/", ":9095/")

        test_request_status = getattr(TestRequestStatus, test_request.status, None)
        if test_request_status:
            test_request_status = test_request_status.value

        test_request_test_type = test_request_form_data.get("test_details", {}).get("test_type")
        test_request_type = test_request_form_data.get("test_type")
        if test_request_type.lower() == "die":
            test_request_type = MES_DIE_TYPE_NAME

        if test_request_test_type not in ["Storage", "Ops Action Step"]:
            params = {
                "TestRequestID": test_request.id,
                "Priority": f"{test_request.priority:03d}" if test_request.priority else "",
                "Test_type": test_request_test_type,
                "EstTestDuration": test_request.test_time,
                "compatible_stations": ",".join([t.name for t in test_request.compatible_stations]),
                "TestRequestOwner": test_request.requestor.name,
                "TestRequestType": test_request_type,
                "PlannedCompletionDate": datetime.strftime(test_request.needed_by_date, "%Y-%m-%d")
                if test_request.needed_by_date
                else None,  # noqa
                "TestSubtype": test_request_form_data.get("test_details", {}).get("test_subtype"),
                "MHStatus": test_request_status,
                "TestArrayDatas": _get_material_test_time_data(test_request_form_data, test_request.test_time, test_request_type),
            }

            response = requests.post(url, json=params, auth=get_basic_auth())
            return response.status_code
        else:
            current_app.logger.info(f"Did not send test details for test request #{test_request.id} to MES.")


def update_test_request_status_in_mes(test_request_id: int, status: str, array_data: list[dict]):
    mes_mapping = {
        TestRequestStatus.archived.name: "Archived",
        TestRequestStatus.completed.name: "Completed",
        TestRequestStatus.engineering_testing.name: "Engineering Testing",
        TestRequestStatus.pre_queue.name: "Pre Queue",
        TestRequestStatus.testing_in_progress.name: "In Progress",
        TestRequestStatus.test_definition_inbox.name: "T&M Inbox",
        TestRequestStatus.test_queue.name: "Test Queue",
    }
    if mes_mapping.get(status):
        server = current_app.config.get("MES_CONTAINER_SERVER")

        if server and current_app.config.get("MES_USER"):
            url = f"{server}/api/psiTestRequest/SubmitTestRequestStatusUpdate".replace(":8081/", ":9095/")
            params = {
                "TestRequestID": test_request_id,
                "DesiredStatus": mes_mapping[status],
                "ToLocation": "HPA-Prober-Queue-Rack",
                "TestArrayDatas": array_data,
            }
            response = requests.post(url, json=params, auth=get_basic_auth())
            return response.status_code
        else:
            current_app.logger.info(f"Did not send test details for test request #{test_request_id} to MES.")


def _get_material_test_time_data(form_data: dict, estimated_test_time: float, test_request_type: str) -> list[dict]:
    material_test_arrays = []
    material_details = form_data.get("material_details", {})
    if material_details.get("wafer_id"):
        wafer_ids = get_unique_wafer_ids_in_material_details(material_details)
    else:
        wafer_ids = None
    if wafer_ids and test_request_type == MES_DIE_TYPE_NAME:
        material_list = _get_chip_serial_numbers_to_upload(wafer_ids, material_details)
    else:
        material_list = wafer_ids

    if material_list:
        time_per_material = math.ceil(estimated_test_time / len(material_list)) if estimated_test_time else ""
        for mid in material_list:
            record = {"WaferID": mid, "test_time": time_per_material}
            material_test_arrays.append(record)
    return material_test_arrays


def _get_chip_serial_numbers_to_upload(wafer_ids: list[str], material_details: dict) -> list[str]:
    material_data = []
    die_mapping = json.loads(
        material_details.get("die_selection", "{}"),
    ).get("value", {})
    if die_mapping:
        for wid in wafer_ids:
            for d_record in die_mapping:
                if d_record["selected"]:
                    material_data.append(f"{wid}.{d_record['x']}.{d_record['y']}.{material_details.get('teg_mes_id')}")
    return list(set(material_data))
