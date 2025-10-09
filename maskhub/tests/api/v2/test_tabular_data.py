import pandas
import pytest

from maskhub.tabular_data import get_column, sort_values


@pytest.mark.parametrize(
    "key, inplace, expected",
    [
        ("a", False, [5, 6, 7, 8, 9, 4, 3, 2, 1, 0]),
        ("a", True, [5, 6, 7, 8, 9, 4, 3, 2, 1, 0]),
        (("a", "sub", "b"), False, [5, 0, 6, 1, 7, 2, 8, 3, 9, 4]),
        (("a", "sub", "b"), True, [5, 0, 6, 1, 7, 2, 8, 3, 9, 4]),
    ],
    ids=["simple", "simple-inplace", "subtraction", "subtraction-inplace"],
)
def test_sort(key, inplace, expected):
    df = pandas.DataFrame(
        data=dict(
            a=[10, 9, 8, 7, 6, 1, 2, 3, 4, 5],
            b=[9, 6, 3, 0, -3, 1, 0, -1, -2, -3],
            c=list(range(10)),
        )
    )
    result = sort_values(df, key, inplace=inplace)
    if inplace:
        assert result is None
        result = df
    assert list(result["c"]) == expected


@pytest.mark.parametrize(
    "key, expected",
    [
        ("a", list(range(10))),
        (("b", "sub", "a"), [10] * 10),
        (("a", "truediv", "b"), [v / (v + 10) for v in range(10)]),
    ],
    ids=["simple", "subtraction", "division"],
)
def test_get_column(key, expected):
    df = pandas.DataFrame(
        data=dict(
            a=list(range(10)),
            b=list(range(10, 20)),
        )
    )
    result = get_column(df, key)
    assert list(result) == expected
