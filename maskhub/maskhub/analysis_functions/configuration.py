"""
Parses analysis defined to run on each cell and ensures they are in the valid format.
"""

import json
from json.decoder import JSONDecodeError
from maskhub import models
from maskhub.analysis_functions import get_default_args, MODEL_FUNCTION_MAPPING


def validate_and_set_analysis_configuration(analysis_config_row: dict) -> dict:
    row = analysis_config_row.copy()
    cell_name = row.get("device_id")
    (
        measurement_analysis,
        measurement_analysis_parameters,
        die_analysis,
        die_analysis_parameters,
    ) = [
        row.pop(key, None)
        for key in [
            "measurement_analysis",
            "measurement_analysis_parameters",
            "die_analysis",
            "die_analysis_parameters",
        ]
    ]

    if measurement_analysis or measurement_analysis_parameters:
        measurement_device_combined_function_mapping = {
            k: v
            for model in [models.Device.model_name, models.Measurement.model_name]
            for k, v in MODEL_FUNCTION_MAPPING.get(model, {}).items()
        }
        (
            measurement_analysis,
            measurement_analysis_parameters,
        ) = validate_analysis_function_parameter_pair(
            cell_name, measurement_analysis, measurement_analysis_parameters, measurement_device_combined_function_mapping
        )
        analysis_config_row["measurement_analysis"] = measurement_analysis
        analysis_config_row["measurement_analysis_parameters"] = measurement_analysis_parameters
    else:
        analysis_config_row["measurement_analysis"] = None
        analysis_config_row["measurement_analysis_parameters"] = None
        analysis_config_row.pop("measurement_analysis", None)
        analysis_config_row.pop("measurement_analysis_parameters", None)

    if die_analysis or die_analysis_parameters:
        die_device_group_combine_function_mapping = {
            k: v
            for model in [models.Die.model_name, models.DeviceGroup.model_name]
            for k, v in MODEL_FUNCTION_MAPPING.get(model, {}).items()
        }
        (
            die_analysis,
            die_analysis_parameters,
        ) = validate_analysis_function_parameter_pair(
            cell_name, die_analysis, die_analysis_parameters, die_device_group_combine_function_mapping
        )
        analysis_config_row["die_analysis"] = die_analysis
        analysis_config_row["die_analysis_parameters"] = die_analysis_parameters
    else:
        analysis_config_row["die_analysis"] = None
        analysis_config_row["die_analysis_parameters"] = None
        analysis_config_row.pop("die_analysis", None)
        analysis_config_row.pop("die_analysis_parameters", None)


def parse_analysis_function_row(cell_name: str, analysis_functions: str, model_function_mapping: str) -> list[str]:
    analysis_function_list = analysis_functions.replace(" ", "").strip("[]").split(",")

    for analysis_function in analysis_function_list:
        if analysis_function not in model_function_mapping:
            raise LookupError(f"Invalid analysis function found for {cell_name}: {analysis_function}.")

    return analysis_function_list


def parse_analysis_parameters_row(
    cell_name: str,
    analysis_parameters: str,
) -> list[dict]:
    try:
        analysis_parameters_dict = json.loads(analysis_parameters.replace("'", '"').replace("True", "true").replace("False", "false"))
    except JSONDecodeError:
        raise ValueError(f"Invalid JSON passed as analysis parameters for cell {cell_name} - {analysis_parameters}")

    if not isinstance(analysis_parameters_dict, list):
        raise ValueError(f"analysis_parameters for {cell_name} should be a list.")

    return analysis_parameters_dict


def validate_analysis_function_parameter_pair(
    cell_name: str,
    analysis_functions: list[str],
    analysis_parameters: list[dict],
    model_function_mapping: dict,
) -> list[list[str], list[dict]]:
    if (analysis_functions and not analysis_parameters) or (analysis_parameters and not analysis_functions):
        raise ValueError(f"You must provide both analyses and parameters or neither for cell {cell_name}.")

    analyses = parse_analysis_function_row(cell_name, analysis_functions, model_function_mapping)
    analyses_parameters = parse_analysis_parameters_row(cell_name, analysis_parameters)

    if len(analyses or []) != len(analyses_parameters or []):
        raise ValueError(f"You must provide the same number of values for analyses and parameters. {cell_name} does not match.")

    modified_analysis_parameters = []

    for function_name, parameters in zip(analyses, analyses_parameters):
        function_default_parameters = get_default_args(model_function_mapping[function_name])

        for key in parameters.keys():
            if key not in function_default_parameters:
                raise ValueError(f"The parameters passed to the function {function_name} for {cell_name} are invalid - {key}.")

        if not parameters:
            parameters = function_default_parameters
        else:
            for k, v in function_default_parameters.items():
                if k not in parameters:
                    parameters[k] = v
        modified_analysis_parameters.append(parameters)

    return analyses, modified_analysis_parameters
