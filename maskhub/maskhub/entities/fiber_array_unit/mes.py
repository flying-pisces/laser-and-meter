import requests
from flask import current_app
from maskhub import models
from maskhub.mes.auth import get_basic_auth


def update_fau_in_mes(fau: models.FiberArrayUnit):
    if fau.part_number:
        server = current_app.config.get("MES_CONTAINER_SERVER")

        if server and current_app.config.get("MES_USER"):
            url = f"{server}/api/psiProductMaint/SubmitpsiProductMaint".replace(":8081/", ":9095/")

            params = {
                "Name": fau.part_number or "",
                "Description": fau.description or "",
                "WorkflowName": "",
                "BOMName": fau.part_number or "",
                "ProductType": "Fiber Array Unit",
            }
            response = requests.post(url, json=params, auth=get_basic_auth())
            if response.status_code != 200:
                raise LookupError(response.text)
