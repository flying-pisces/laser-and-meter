import requests
from flask import current_app
from maskhub import models
from maskhub.mes.auth import get_basic_auth
from maskhub.mes.queries import execute_mes_query
from maskhub.entities.subassembly_request.enums import Systems


def update_subassembly_definition_in_mes(subassembly_definition: models.SubassemblyDefinition):
    server = current_app.config.get("MES_CONTAINER_SERVER")

    if server and current_app.config.get("MES_USER"):
        url = f"{server}/api/psiProductMaint/SubmitpsiProductMaint".replace(":8081/", ":9095/")

        params = {
            "Name": subassembly_definition.name,
            "Description": subassembly_definition.description or "",
            "WorkflowName": subassembly_definition.workflow_name or "",
            "BOMName": subassembly_definition.bom_name or "",
            "ProductType": "PsiFAU" if subassembly_definition.purpose == Systems.psi_fau.value else "Subassembly",
        }
        response = requests.post(url, json=params, auth=get_basic_auth())
        if response.status_code != 200:
            raise LookupError(response.text)


def get_mes_workflow_names() -> list[str]:
    query = """
            SELECT
              WB.WorkflowName workflow_name,
              CASE W.Status
                WHEN 1 THEN 'Active'
                WHEN 2 THEN 'Inactive'
              END AS Status
            FROM cammes.Workflow W
            JOIN cammes.WorkflowBase WB ON WB.WorkflowBaseId = W.WorkflowBaseId AND WB.RevOfRcdId = W.WorkflowId
            WHERE (WB.WorkflowName NOT LIKE 'X-%' AND WB.WorkflowName NOT LIKE '%-Test-%')
              AND (WB.WorkflowName LIKE 'PsiFAU%' OR WB.WorkflowName LIKE 'SA-%' OR Wb.WorkflowName LIKE '%PsiQ-SA%')
              AND WB.WorkflowName NOT IN ('PsiQ-SA-Wirebond', 'SA-MRB', 'SA-Verification-Flow')
            """
    results = execute_mes_query(query)
    if results:
        return [""] + results
    return []
