"""
API for loading station status
"""

import requests
from flask import current_app
from maskhub.mes.auth import get_basic_auth
from requests.exceptions import ConnectTimeout


def get_station_status_and_last_updated_contact(teststation_name: str) -> str:
    server = current_app.config.get("MES_UTILITY_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/Resource/LoadEquipmentCurrentStatus"
        params = {"EquipmentName": teststation_name}

        try:
            response = requests.get(url, params=params, auth=get_basic_auth(), timeout=3).json()
        except ConnectTimeout:
            response = None

        if response:
            mes_status = response[0]["ResourceStatusCodeName"]
            mes_status_reason = response[0]["ResourceStatusReasonName"]

            return f"MES Status: {mes_status} | Status Reason: {mes_status_reason}"

    return "MES Status: Unknown"


def set_carrier_location_in_mes(carrier_name: str, location: str) -> int:
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/ContainerMaint/SubmitMaskhubContainerMaint"
        params = {
            "ContainerName": carrier_name,
            "Location": location,
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response.status_code


def print_label_in_mes(carrier_name: str, label_count: int, label_type: str, print_queue: str):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/PrintLabel/SubmitMaskhubPrintLabel"
        params = {
            "CarrierName": carrier_name,
            "LabelCount": label_count,
            "PrinterLabelDefinitionName": label_type,
            "PrintQueueName": print_queue,
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response.status_code


def submit_mask_chip_and_wafer_maps_to_mes(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiProductMaps/psiProductMapsCreate".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def submit_mes_transaction(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiBarcodeSetLocation/SubmitpsiBarcodeSetLocation".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def update_t0sa_inventory(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiT0SAinventory/UpdateT0SAinventory".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def conduct_pqf_material_moves(params: dict, task: str):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        if task == "Carrier Move":
            url = f"{server}/api/psiCarrierMoveStd/SubmitpsiCarrierMoveStd".replace(":8081/", ":9095/")
        else:
            url = f"{server}/api/PQFMovement/ExecutePQFMovement".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def split_pqf_wafers_into_lot(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/PQFMovement/ExecutePQFLotCreate".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response


def submit_mes_resource_status(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/Resource/SubmitResource".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response
