import requests
from flask import current_app
from maskhub.mes.auth import get_basic_auth


def push_subassembly_bins_to_mes(params: dict):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/ContainerMaint/ExecuteTransaction".replace(":8081/", ":9095/")
        response = requests.post(url, json=params, auth=get_basic_auth())
        return response
