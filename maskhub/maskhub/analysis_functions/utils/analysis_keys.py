from decimal import Decimal, InvalidOperation
from typing import Union
from maskhub import models
import re
import json

ANALYSIS_COLUMN_NAMES = {
    "measurement_analysis",
    "measurement_analysis_type",
    "measurement_analysis_parameters",
    "die_analysis",
    "die_analysis_type",
    "die_analysis_parameters",
    "analysis_keys",
}


def get_analysis_keys(device: Union[models.Device, int]):
    if isinstance(device, int):
        device = models.Device.query.get(device)
    raw_analysis_keys = _get_raw_device_analysis_keys(device)
    return validate_raw_analysis_keys(raw_analysis_keys)


def contains_analysis_columns(column_names: list) -> list:
    return list(set(column_names) & ANALYSIS_COLUMN_NAMES)


def validate_raw_analysis_keys(raw_analysis_keys: str):
    # Try to get from a stringified json-serializable format
    try:
        jsonified_keys = _convert_from_jsonified_string(raw_analysis_keys)
        return jsonified_keys
    except Exception:
        pass

    # Define a pattern to find identifiers (words without quotes)
    # Then, replace identifiers with quoted strings
    try:
        final_quoted_string_list = re.sub(
            r'(?<!")\b[\w.]+\b(?!")',
            lambda match: f'"{match.group(0)}"',
            raw_analysis_keys,
        )
        analysis_keys = json.loads(final_quoted_string_list)
        analysis_keys = [analysis_keys] if len(analysis_keys) == 2 and not isinstance(analysis_keys[0], list) else analysis_keys  # noqa
        for f in analysis_keys:
            _convert_string_element(f)

        return dict(analysis_keys)
    except (ValueError, json.decoder.JSONDecodeError):
        raise AnalysisKeysParsingError(f"Malformed analysis keys - got {raw_analysis_keys}")


def _get_raw_device_analysis_keys(device: models.Device):
    return device.cell.meta["analysis_keys"]


def _convert_from_jsonified_string(analysis_keys: str) -> dict:
    return json.loads(analysis_keys.strip().replace("'", '"').replace("True", "true").replace("False", "false"))


def _convert_string_element(string_list: list[str, str]):
    if len(string_list) != 2:
        raise AnalysisKeysParsingError(f"Malformed analysis keys - got {string_list} for individual element")
    if string_list[1].lower() == "true":
        string_list[1] = True
    elif string_list[1].lower() == "false":
        string_list[1] = False
    elif string_list[1] in ("0", "0.0"):
        string_list[1] = 0
    else:
        try:
            decimal = Decimal(string_list[1])
            if decimal % 1 == 0:
                string_list[1] = int(float(string_list[1]))
            else:
                string_list[1] = float(string_list[1])
        except InvalidOperation:
            pass


class AnalysisKeysParsingError(Exception):
    pass
