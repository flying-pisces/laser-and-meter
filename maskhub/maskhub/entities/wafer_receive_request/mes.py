import requests
from flask import current_app
from maskhub import models
from maskhub.mes.auth import get_basic_auth


def update_wafer_receive_request_in_mes(wafer_receive_request: models.WaferReceiveRequest):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiIncomingMaterialRequest/SubmitIncomingMaterialRequest".replace(":8081/", ":9095/")

        params = {
            "psiIncomingReqID": str(wafer_receive_request.id),
            "PsiWaferType": wafer_receive_request.validation_lot.wafer_type,
            "psiOwner": "Engineering",
            "psiVendorLotId": wafer_receive_request.vendor_lot_name,
            "ProductName": (wafer_receive_request.validation_lot.mask.mes_id or wafer_receive_request.validation_lot.mask.name) + "-WAFER",
            "psiRequestor": wafer_receive_request.maskhub_user.username.split("@")[0],
            "psiValidationLotName": wafer_receive_request.validation_lot.name,
            "psiVendorName": wafer_receive_request.foundry,
            "psiEstimatedArrival": wafer_receive_request.estimated_arrival_date.isoformat(),
            "psiTrackingId": wafer_receive_request.tracking_id or "",
            "psiIncomingReqDetails": [{"WaferName": w.name, "psiSlot": w.slot} for w in wafer_receive_request.wafers],
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code != 200:
            raise ValueError(response.text)


def complete_wafer_receive_request_in_mes(wafer_receive_request: models.WaferReceiveRequest, location: str = ""):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiIncomingMaterialRequest/SubmitReceiveMaterialRequest".replace(":8081/", ":9095/")

        params = {
            "psiIncomingReqWO": wafer_receive_request.id,
            "psiIncomingWorkflow": "PsiQ-Wafer-Testing-Flow",
            "psiSubmitter": wafer_receive_request.receiver.username.split("@")[0],
            "Location": location,
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code != 200:
            raise ValueError(response.text)
