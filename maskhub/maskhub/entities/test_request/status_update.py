from datetime import datetime, timezone

from maskhub import models
from maskhub.models import TestRequest
from maskhub.core.auth.startup import get_current_user
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.mes import update_test_request_status_in_mes
from maskhub.entities.test_request import notify
from maskhub.entities.test_request.configuration import (
    get_unique_die_ids_in_material_details,
    get_unique_wafer_ids_in_material_details
)


def set_status_on_mes(test_request: models.TestRequest):
    array_data = []
    wafer_ids = []
    form_data = test_request.meta.get("form_data", {}) if test_request.meta else None
    if form_data:
        material_details = form_data.get("material_details", {}) if form_data else None
        if material_details and form_data.get("test_type") == "Wafer":
            wafer_ids = get_unique_wafer_ids_in_material_details(material_details)
        elif material_details and form_data.get("test_type") == "Die":
            wafer_ids = get_unique_die_ids_in_material_details(material_details)
        if wafer_ids:
            array_data.append({"WaferID": wid for wid in wafer_ids})
            update_test_request_status_in_mes(test_request.id, test_request.status, array_data)


def step_forward(test_request: TestRequest, minimum_status: TestRequestStatus):
    if not _is_moving_to_a_later_status(
        TestRequestStatus[test_request.status], minimum_status
    ):
        return

    test_request.updated = datetime.now(timezone.utc)
    test_request.status = minimum_status.name
    set_status_on_mes(test_request)
    models.db.session.commit()

    notify.on_status_change(test_request, get_current_user())


def _is_moving_to_a_later_status(
    current_status: TestRequestStatus, new_status: TestRequestStatus
) -> bool:
    statuses = list(TestRequestStatus)

    return statuses.index(new_status) > statuses.index(current_status)
