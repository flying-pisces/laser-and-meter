import io
import pytest
from maskhub.analysis_functions.validators import (
    ExecutionFlagsMalformedError,
    FunctionOutputError,
    ModelKeyError,
    SummaryPlotError,
    SupplementaryPlotError,
    ReportContentsError,
    validate_analysis,
)


@pytest.mark.parametrize("result", [
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {},
        "measurement_id": 1
    }, id="valid_non_iterables_output"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid")},
        "measurement_id": 1
    }, id="valid_iterable_output"),
    pytest.param({
        "output": {"coeffs": [[1, 2, 3]], "strings": [['a', 'b', 'c']]},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid")},
        "measurement_id": 1
    }, id="valid_nested_iterable_two_deep_output"),
    pytest.param({
        "output": {"coeffs": {"coeffs": [1, 2, 3]}},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid"), "title2": io.BytesIO(b"valid")},
        "wafer_id": 1
    }, id="valid_mapping_iterable_output"),
    pytest.param({
        "output": {"coeffs": {"coeffs": [[1, 2, 3]]}},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid"), "title2": io.BytesIO(b"valid")},
        "wafer_id": 1
    }, id="valid_mapping_nested_iterable_two_deep_output"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "summary_plot": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, id="valid_without_supplementary_plots_key"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "summary_plot": io.BytesIO(b"valid"),
        "report_contents": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, id="valid_report_contents_key"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "meta": {"execution_flags": ["valid_flag_1", "valid_flag_2"]},
        "summary_plot": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, id="valid_execution_flags"),
], ids=lambda data: data[0])
def test_valid_analysis_function_result(result):
    validate_analysis(result)


@pytest.mark.parametrize("result, error", [
    pytest.param({
        "summary_plot": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, FunctionOutputError, id="missing_output"),
    pytest.param({
        "output": None,
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {},
        "measurement_id": 1
    }, FunctionOutputError, id="none_output"),
    pytest.param({
        "output": {"coeffs": {"coeffs": {"coeffs": {"coeffs": 1}}}},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid")},
        "measurement_id": 1
    }, FunctionOutputError, id="three_deep_mapping"),
    pytest.param({
        "output": {"coeffs": [[[1, 2, 3]]]},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid")},
        "measurement_id": 1
    }, FunctionOutputError, id="three_deep_iterable"),
    pytest.param({
        "output": "invalid",
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title1": io.BytesIO(b"valid")},
        "measurement_id": 1
    }, AttributeError, id="incorrect_output_type"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "measurement_id": 1
    }, SummaryPlotError, id="missing_summary_plot"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": None,
        "supplementary_plots": {},
        "measurement_id": 1
    }, SummaryPlotError, id="none_summary_plot"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": "invalid",
        "supplementary_plots": {},
        "measurement_id": 1
    }, SummaryPlotError, id="incorrect_summary_plot_type"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {},
    }, ModelKeyError, id="missing_model_key"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {},
        "die_id": 1,
        "measurement_id": 1
    }, ModelKeyError, id="multiple_model_keys"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": "invalid",
        "measurement_id": 1
    }, AttributeError, id="invalid_supplementary_plot_format"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "supplementary_plots": {"title": "invalid"},
        "measurement_id": 1
    }, SupplementaryPlotError, id="invalid_supplementary_plot_image_type"),
    pytest.param({
        "output": {"coeffs": 31, "device_taxonomy": "splitter_dc"},
        "summary_plot": io.BytesIO(b"valid"),
        "report_contents": {"invalid": "invalid"},
        "measurement_id": 1
    }, ReportContentsError, id="invalid_report_contents"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "meta": {"execution_flags": {}},
        "summary_plot": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, ExecutionFlagsMalformedError, id="invalid_execution_flag_dict"),
    pytest.param({
        "output": {"coeffs": [1, 2, 3]},
        "meta": {"execution_flags": [1, 2, 3]},
        "summary_plot": io.BytesIO(b"valid"),
        "measurement_id": 1
    }, ExecutionFlagsMalformedError, id="invalid_execution_flag_int_elements"),
], ids=lambda data: data[0])
def test_invalid_analysis_function_result(result, error):
    with pytest.raises(error):
        validate_analysis(result)
