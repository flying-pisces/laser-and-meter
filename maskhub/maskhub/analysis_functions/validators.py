"""
Validators to use in analysis functions
"""

from io import BytesIO
from collections.abc import Iterable, Mapping


REQUIRED_KEYS = ["summary_plot", "output"]
EXACTLY_ONE_KEYS = [
    "measurement_id",
    "die_id",
    "wafer_id",
    "run_id",
    "subassembly_id",
    "dataset_id",
    "device_id",
    "device_group_id",
    "attachment_id",
]


def validate_analysis(analysis: dict) -> None:
    if not sum(1 for ak in EXACTLY_ONE_KEYS if analysis.get(ak)) == 1:
        raise ModelKeyError(
            f"Either the dictionary is missing one of the model keys or it has multiple of: {', '.join(EXACTLY_ONE_KEYS)}"  # noqa
        )

    _validate_summary_plot(analysis.get("summary_plot"))
    _validate_output(analysis.get("output"))

    _validate_supplementary_plots(analysis.get("supplementary_plots", {}))
    _validate_report_contents(analysis.get("report_contents"))
    _validate_execution_flags(analysis.get("meta", {}).get("execution_flags", []))


def _validate_output(output: dict) -> None:
    if not output:
        raise FunctionOutputError("Missing function output")

    for key, val in output.items():
        if key in ["foms", "analyses", "fom_bins"]:
            continue
        elif isinstance(val, (int, float, str, bool)) or val is None:
            _validate_non_iterable(val, key)
        elif isinstance(val, Iterable) and not isinstance(val, (str, Mapping)):
            _validate_iterable(val, key)
        elif isinstance(val, Mapping):
            _validate_mapping(val, key)
        else:
            raise FunctionOutputError(f"Analysis output failed nesting validation at top-level: {key}")


def _validate_supplementary_plots(supplementary_plots: dict) -> None:
    if supplementary_plots:
        for key, value in supplementary_plots.items():
            if not isinstance(key, str) or not isinstance(value, BytesIO):
                raise SupplementaryPlotError("Must be a mapping of string names to BytesIO images")


def _validate_report_contents(report_contents: BytesIO) -> None:
    if report_contents:
        if not isinstance(report_contents, BytesIO):
            raise ReportContentsError("Must be a BytesIO object")


def _validate_summary_plot(summary_plot: BytesIO) -> None:
    if not summary_plot:
        raise SummaryPlotError("Missing summary plot in function output")

    if not isinstance(summary_plot, BytesIO):
        raise SummaryPlotError("Summary plot must be a BytesIO object")


def _validate_mapping(value, key) -> None:
    for inner_key, val in value.items():
        if isinstance(val, Iterable) and not isinstance(val, (str, Mapping)):
            _validate_iterable(val, f"{key}.{inner_key}")
        else:
            _validate_non_iterable(val, f"{key}.{inner_key}")


def _validate_iterable(value, key) -> None:
    for val in value:
        if isinstance(val, Iterable) and not isinstance(val, (str, Mapping)):
            for v in val:
                _validate_non_iterable(v, key)
        else:
            _validate_non_iterable(val, key)
        return
    raise FunctionOutputError(f"Element in analysis output failed iterable validation: {key}")


def _validate_non_iterable(value, key) -> None:
    if isinstance(value, (int, float, str, bool)) or value is None:
        return
    raise FunctionOutputError(f"Element in analysis output failed single level validation: {key}")


def _validate_execution_flags(execution_flags: list):
    if not isinstance(execution_flags, list):
        raise ExecutionFlagsMalformedError("Execution flags must be provided as a list of strings.")

    for index, ef in enumerate(execution_flags):
        if not isinstance(ef, str):
            raise ExecutionFlagsMalformedError(f"Element {index} in execution flags is not a string: {ef}.")


class AnalysisValidationError(Exception):
    pass


class ModelKeyError(AnalysisValidationError):
    pass


class FunctionOutputError(AnalysisValidationError):
    pass


class SupplementaryPlotError(AnalysisValidationError):
    pass


class ReportContentsError(AnalysisValidationError):
    pass


class SummaryPlotError(AnalysisValidationError):
    pass


class ExecutionFlagsMalformedError(AnalysisValidationError):
    pass
