from flask_restx import reqparse, inputs
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.configuration import (
    departments,
    test_types,
    standard_test_types,
    priority_levels,
    fabs,
)


def test_type(value):
    for test_type in test_types:
        if test_type.casefold().strip() == value.casefold().strip():
            return test_type
    raise ValueError(f'"{value}" is not a valid test type. See:\n {test_types}')


test_type.__schema__ = {"type": "string"}


def department(value):
    keys = list(departments.keys())
    values = list(departments.values())
    if value not in values:
        raise ValueError(f'"{value}" is not a valid department. See:\n {departments}')
    return keys[values.index(value)]


department.__schema__ = {"type": "string"}


def priority(value):
    for level in priority_levels:
        if level.casefold().strip() == value.casefold().strip():
            return level
    raise ValueError(f'"{value}" is not a valid priority level. See:\n {priority_levels}')


priority.__schema__ = {"type": "string"}


def test_measurement_type(value):
    valid_types = [definition.test_type for definition in standard_test_types]
    for test_type in valid_types:
        if test_type.casefold().strip() == value.casefold().strip():
            return test_type
    raise ValueError(f'"{value}" is not a valid test type. See:\n {valid_types}')


test_measurement_type.__schema__ = {"type": "string"}


def fab(value):
    keys = list(fabs.keys())
    values = list(fabs.values())
    if value not in values:
        raise ValueError(f'"{value}" is not a valid fab. See:\n {fabs}')
    return keys[values.index(value)]


fab.__schema__ = {"type": "string"}


def test_status(value):
    values = [status.name for status in TestRequestStatus]
    if value not in values:
        raise ValueError(f'"{value}" is not a valid test request status. See:\n {values}')
    return value


test_status.__schema__ = {"type": "string"}

test_request = reqparse.RequestParser()
test_request.add_argument("mask_id", type=inputs.positive, required=True)
test_request.add_argument("validation_lot_id", type=inputs.positive, required=True)
test_request.add_argument("test_type", type=test_type, required=True)
test_request.add_argument("test_status", type=test_status)
test_request.add_argument("test_goal")

test_request.add_argument("requestor_id", type=inputs.positive)
test_request.add_argument("department", type=department, required=True)
test_request.add_argument("priority", type=priority, required=True)
test_request.add_argument("test_objective")

test_request.add_argument("test_measurement_type", type=test_measurement_type, required=True)
test_request.add_argument("test_instructions")

test_request.add_argument("estimated_arrival", type=inputs.date)
test_request.add_argument("tracking_number")
test_request.add_argument("fab", type=fab, required=True)
test_request.add_argument("lot_id", required=True)
test_request.add_argument("lot_description", required=True)
test_request.add_argument("wafer_ids", required=True)
test_request.add_argument("test_request_group_id", type=int)
