import pytest
from maskhub.analysis_functions.utils.conversion import make_key_safe
from maskhub.analysis_functions.utils.analysis_keys import (
    AnalysisKeysParsingError,
    get_analysis_keys,
)


@pytest.mark.parametrize(
    "key, expected_output",
    [
        pytest.param(
            '[[n_elements_64, 24], [deembed_location, "left"]]',
            {"n_elements_64": 24, "deembed_location": "left"},
            id="nest_number_text",
        ),
        pytest.param("[[length_mm, 0.5]]", {"length_mm": 0.5}, id="multi_number"),
        pytest.param("[[length_mm, true]]", {"length_mm": True}, id="multi_bool"),
        pytest.param("[[coupling_angle, 1x2]]", {"coupling_angle": "1x2"}, id="multi_text_coupling_angle"),
        pytest.param("[length_mm, text]", {"length_mm": "text"}, id="single_text"),
        pytest.param("[length_mm, 0.5]", {"length_mm": 0.5}, id="single_number"),
        pytest.param("[length_mm, 0.0]", {"length_mm": 0}, id="zero_decimal"),
        pytest.param("[length_mm, 0]", {"length_mm": 0}, id="zero_normal"),
        pytest.param("[[length_mm, true]]", {"length_mm": True}, id="single_bool"),
        pytest.param("[[coupling_angle, 1x2]]", {"coupling_angle": "1x2"}, id="single_text_coupling_angle"),
        pytest.param("[]", [], id="empty"),
        pytest.param("{'length_mm': 0.5, 'edged': True}", {"length_mm": 0.5, "edged": True}, id="jsonified_true_upper"),
        pytest.param("{'length_mm': 0.5, 'edged': False}", {"length_mm": 0.5, "edged": False}, id="jsonified_false_upper"),
        pytest.param("{'length_mm': 0.5, 'edged': true}", {"length_mm": 0.5, "edged": True}, id="jsonified_true_lower"),
        pytest.param("{'length_mm': 0.5, 'edged': false}", {"length_mm": 0.5, "edged": False}, id="jsonified_false_lower"),
    ],
    ids=lambda data: data[0],
)
def test_valid_analysis_key_parser(mocker, key, expected_output):
    mocker.patch(
        "maskhub.analysis_functions.utils.analysis_keys._get_raw_device_analysis_keys",
        return_value=key,
    )
    assert get_analysis_keys(key) == expected_output


def test_malformed_analysis_keys(mocker):
    key = "[[n_elements]]"
    mocker.patch(
        "maskhub.analysis_functions.utils.analysis_keys._get_raw_device_analysis_keys",
        return_value=key,
    )

    with pytest.raises(AnalysisKeysParsingError):
        get_analysis_keys(key)


@pytest.mark.parametrize(
    "key, expected_output",
    [
        pytest.param('{"invalid": "invalid"}', "__invalid____invalid__", id="handle_dictionary_as_keys"),
        pytest.param("12abr_! OK", "12abr___OK", id="handle_non_alphanumeric_keys"),
        pytest.param("leave_same", "leave_same", id="does_not_change_valid_key"),
    ],
    ids=lambda data: data[0],
)
def test_convert_supplementary_plot_keys_to_safe_format(key, expected_output):
    assert make_key_safe(key) == expected_output
