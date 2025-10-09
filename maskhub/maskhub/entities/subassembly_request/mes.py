import requests
from flask import current_app
from maskhub import models
from maskhub.mes.auth import get_basic_auth
from sqlalchemy import select


def decrease_subassembly_request_quantity(subassembly_request: models.SubassemblyRequest, quantity_reduced: int):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiSubAssyMgmt/SubmitpsiSubAssyMgmt".replace(":8081/", ":9095/")
        params = {"SubassemblyRequest": f"SAR-{subassembly_request.id}", "Quantity": quantity_reduced}

        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code != 200:
            raise ValueError(response.text)


def push_subassembly_request_to_mes(subassembly_request: models.SubassemblyRequest):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiMFGOrderLotStart/SubmitpsiMFGOrderLotStart".replace(":8081/", ":9095/")

        params = {
            "Name": f"SAR-{subassembly_request.id}",
            "Qty": subassembly_request.quantity,
            "Product": subassembly_request.subassembly_definition.name,
            "Requestor": subassembly_request.maskhub_user.username.split("@")[0],
        }
        material_list = get_sar_material_list(subassembly_request)
        if material_list:
            params["MaterialList"] = material_list
        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code != 200:
            raise ValueError(response.text)


def get_sar_material_list(subassembly_request: models.SubassemblyRequest) -> list[dict]:
    sad = subassembly_request.subassembly_definition
    material_list = []

    if sad.subdies:
        subdie_quantities = select(
            models.subdie_subassembly_definition_association.c.subdie_id, models.subdie_subassembly_definition_association.c.quantity
        ).where(models.subdie_subassembly_definition_association.c.subassembly_definition_id == sad.id)
        subdie_mapping = {i[0]: i[1] for i in models.db.session.execute(subdie_quantities)}
        for subdie in sad.subdies:
            material_list.append(
                {
                    "MaskName": subdie.mask.mes_id or subdie.mask.name,
                    "ChipID": subdie.mes_id,
                    "BOM": subdie.arena_part_number or "",
                    "QtyRequired": subdie_mapping.get(subdie.id, 1),
                    "IssueControl": 1,
                }
            )

    if sad.reference_subassembly_definitions:
        rsad_quantities = select(
            models.subassembly_definition_subassembly_definition_association.c.reference_subassembly_definition_id,
            models.subassembly_definition_subassembly_definition_association.c.quantity,
        ).where(models.subassembly_definition_subassembly_definition_association.c.dependent_subassembly_definition_id == sad.id)
        rsad_mapping = {i[0]: i[1] for i in models.db.session.execute(rsad_quantities)}
        for rsad in sad.reference_subassembly_definitions:
            material_list.append(
                {"Product": rsad.name, "BOM": rsad.bom_name or "", "QtyRequired": rsad_mapping.get(rsad.id, 1), "IssueControl": 1}
            )

    if sad.fiber_array_units:
        fau_quantities = select(
            models.fiber_array_unit_subassembly_definition_association.c.fiber_array_unit_id,
            models.fiber_array_unit_subassembly_definition_association.c.quantity,
        ).where(models.fiber_array_unit_subassembly_definition_association.c.subassembly_definition_id == sad.id)
        fau_mapping = {i[0]: i[1] for i in models.db.session.execute(fau_quantities)}
        for fau in sad.fiber_array_units:
            material_list.append(
                {"Product": fau.part_number, "BOM": fau.part_number or "", "QtyRequired": fau_mapping.get(fau.id, 1), "IssueControl": 4}
            )
    return material_list
