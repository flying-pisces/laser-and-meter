import warnings
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub import models


def get_device_length_in_cm(meas_id: int) -> float:
    analysis_keys = get_analysis_keys(models.Measurement.query.get(meas_id).device)
    length_dict = {key: val for key, val in analysis_keys.items() if 'length' in key}

    if len(length_dict) > 1:
        warnings.warn(
            "There are more than one analysis key with the keyword length in it. Use the first analysis key by default."
        )

    length_key = list(length_dict.keys())[0]
    try:
        length_unit = length_key.split('_')[-1]
    except Exception:
        raise _AnalysisKeyUnitParsingError(
            "Cannot parse the analysis key to find the length unit. Check analysis key format! Correct format should "
            "be <device_description>_length_<unit>.")

    length_conv = _get_length_conversion_factor(length_unit)
    length_cm = length_dict[length_key] * length_conv

    return length_cm


def _get_length_conversion_factor(length_unit: str) -> float:
    length_conv_dict = {'mm': 0.1, 'cm': 1, 'm': 100, 'um': 1e-4}

    try:
        length_conv_factor = length_conv_dict[length_unit]
    except KeyError:
        raise _DeviceLengthUnitError(f"Device length should be in mm, cm, m or um. Got {length_unit} instead.")

    return length_conv_factor


class _DeviceLengthUnitError(Exception):
    pass


class _AnalysisKeyUnitParsingError(Exception):
    pass
