from flask import current_app
import json
import re

from maskhub import models
from maskhub.models import Mask, Project
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.test_request_definition import (
    TestDefinition,
    TestGoals,
    TestRequestMask,
    InvalidMaskForTestRequestError,
)
from typing import Any

allowed_test_time_diff_hours = 1

default_temperature = 4
temperature_presets = [
    2,
    default_temperature,
    10,
    50,
    100,
    200,
    300,
]

departments = {
    "": "",
    "A": "Actives",
    "C": "Circuits",
    "D": "Detector",
    "E": "Electronics",
    "F": "Foundry/Fab",
    "H": "Hardware Systems",
    "I": "Advanced Interconnects",
    "O": "Optical Design",
    "P": "Packaging ",
    "S": "Sources",
}
fabs = {
    "": "",
    "C": "COAX",
    "F": "PsiQ Fab",
    "G": "Global Foundries",
    "H": "Hionix",
    "I": "IMEC",
    "J": "Jet Propulsion Laboratory",
    "L": "Ligentec",
    "M": "IMI",
    "N": "Nanosys",
    "S": "SkyWater",
    "T": "TEL",
    "X": "Temporary Fab Code",
    "Y": "NYCREATES",
    "A": "AMAT",
    "V": "SVM",
}

test_type_to_mes = {
    "Wafer": "WAFER",
    "Die": "CHIP",
}

test_types = ["Wafer", "Die"]

alphanumericish_chars = "a-zA-Z0-9._-"

priority_levels = ["Low", "Medium", "High"]

standard_test_types = [
    TestDefinition(
        test_type="",
        test_subtypes=[""],
    ),
    TestDefinition(
        test_type="Optical",
        test_subtypes=["Cband", "8deg", "OBR", "Raman"],
    ),
    TestDefinition(
        test_type="Electrical",
        test_subtypes=["IV sweep", "RF (S-parameters)", "TC", "Noise"],
    ),
    TestDefinition(
        test_type="Electro-Optical", test_subtypes=["SpectrumIV", "OpticalIV", "ACVPI", "DCVPI", "Field Dependent Loss", "EO S-Parameter"]
    ),
    TestDefinition(test_type="SNSPD", test_subtypes=["Count rate", "Flood", "Tron Pulse"]),
    TestDefinition(test_type="Storage", test_subtypes=["MES Storage"]),
    TestDefinition(test_type="Cryo Cycling", test_subtypes=["Optical", "Electrical", "Mechanical"]),
    TestDefinition(
        test_type="Circuit",
        test_subtypes=["HSPS", "FMC", "GHZ", "STC", "MUX", "PS", "HAD"],
    ),
    TestDefinition(test_type="Edge Connect", test_subtypes=["Edge Connect"]),
    TestDefinition(test_type="Sources Test", test_subtypes=["Sources"]),
]

standard_test_goals = [
    TestGoals(
        test_goal="",
    ),
    TestGoals(
        test_goal="Screening - System Build",
    ),
    TestGoals(
        test_goal="Screening - SA Pipe-Cleaning",
    ),
    TestGoals(
        test_goal="Process Learning - Tapeout Gating",
    ),
    TestGoals(
        test_goal="Process Learning - Monitoring",
    ),
    TestGoals(
        test_goal="Process Learning - New Development",
    ),
    TestGoals(
        test_goal="Device Learning - Tapeout Gating",
    ),
    TestGoals(
        test_goal="Device Learning - Monitoring",
    ),
    TestGoals(
        test_goal="Device Learning - New Device",
    ),
    TestGoals(
        test_goal="N/A",
    ),
]


def get_supported_tests() -> list[TestRequestMask]:
    supported_tests = []

    for mask in Mask.query.filter(Mask.is_under_active_testing).join(Project).order_by(Project.name).all():
        try:
            supported_tests.append(TestRequestMask.from_db_model(mask))
        except InvalidMaskForTestRequestError:
            current_app.logger.warning(
                f"Mask {mask.id} will be excluded from test request support.",
                exc_info=True,
            )

    return supported_tests


def get_test_request_mask(mask_id: int) -> TestRequestMask:
    mask = Mask.query.filter(Mask.is_under_active_testing, Mask.id == mask_id).one()

    return TestRequestMask.from_db_model(mask)


def get_unique_wafer_ids_in_material_details(
    material_details: dict[str, Any],
) -> list[str]:
    if material_details["wafer_id"]:
        wafer_ids = [wid.strip() for wid in material_details["wafer_id"].split(",") if wid]
        return list(dict.fromkeys(wafer_ids))
    return []


def get_unique_die_ids_in_material_details(
    material_details: dict[str, Any],
) -> list[str]:
    unique_die_ids = []
    wafer_ids = [wid.strip() for wid in material_details["wafer_id"].split(",") if wid]
    teg_mes_id = material_details.get("teg_mes_id")
    for unique_wafer_id in list(dict.fromkeys(wafer_ids)):
        die_selection = json.loads(material_details.get("die_selection"))
        for die in die_selection.get("value"):
            unique_die_ids.append(".".join([unique_wafer_id, str(die["x"]), str(die["y"]), teg_mes_id]))
    return list(dict.fromkeys(unique_die_ids))


def filter_to_alphanumericish_ids(unique_wafer_ids: list[str]) -> list[str]:
    """Returns only the ids that are alphanumeric or . or - and keeps the order."""
    filtered_ids = [wid for wid in unique_wafer_ids if re.search("^[" + alphanumericish_chars + "]+$", wid)]
    return list(dict.fromkeys(filtered_ids))


def get_test_request_status_enum(*args, **kwargs):
    return dict(test_request_status_enum=TestRequestStatus)


def is_npi(test_request: models.TestRequest) -> bool:
    npi_test_request = True
    if test_request.standard_tests != [] and test_request.standard_tests[0].runfile != []:
        for runfile in test_request.standard_tests[0].runfile:
            if runfile.is_por:
                npi_test_request = False
    else:
        npi_test_request = True
    return npi_test_request


def get_standard_tests_for_test_request(standard_test_id: int):
    if standard_test_id:
        standard_tests = [models.StandardTest.query.filter(models.StandardTest.id == standard_test_id).one()]
    else:
        standard_tests = []
    return standard_tests


def get_standard_test_from_standard_device_list(standard_device_list: str) -> models.StandardTest | None:
    if standard_device_list:
        standard_device_list = standard_device_list.split("#")[1]
        standard_test_id = int(re.sub("[^0-9]", "", standard_device_list))
        return models.StandardTest.query.get(standard_test_id)
