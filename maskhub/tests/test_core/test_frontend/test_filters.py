import pytest

from maskhub.core.frontend.filters import _REGEX_REPLACEMENTS, desql, is_dict, is_dataframe


TEST_STR = f"String that contains all expected pre-replaced text fields: {', '.join(_REGEX_REPLACEMENTS.keys())}"


def test_desql_works_for_titles():
    new_str = desql(TEST_STR, title=True)

    assert not [
        f"Did not find '{replacement}' in '{new_str}'"
        for replacement in _REGEX_REPLACEMENTS.values()
        if (replacement == replacement.title() and replacement not in new_str)
    ]


def test_desql_works_for_non_titles():
    new_str = desql(TEST_STR, title=False)

    assert not [
        f"Did not find '{replacement}' in '{new_str}'"
        for replacement in _REGEX_REPLACEMENTS.values()
        if (replacement != replacement.title() and replacement not in new_str)
    ]


def test_is_dataframe():
    # testing case where there are not enough rows to display as a dataframe
    assert not is_dataframe(
        {
            "col1": [1],
            "col2": [4],
        }
    )
    # testing case where there are an uneven amount of rows per column
    assert not is_dataframe({"col1": [1, 2, 3], "col2": [4], "col3": [5, 6, 7]})
    # testing passing case
    assert is_dataframe({"col1": [1, 2, 5, 10, 11], "col2": [3, 4, 5, 10, 11], "col3": [7, 8, 9, 10, 11]})


@pytest.mark.parametrize(
    "input, expected_bool_value",
    [
        pytest.param("Not a dict", False, id="Test_with_string"),
        pytest.param({"key_1": "dummy", "key_2": "dummy"}, True, id="test_with_dict"),
    ],
)
def test_is_dict(input, expected_bool_value):
    assert is_dict(input) == expected_bool_value
