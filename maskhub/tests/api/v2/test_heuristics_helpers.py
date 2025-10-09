import pytest

from maskhub.heuristics.helpers import getattr_nested


@pytest.mark.parametrize(
    "name, expected",
    [
        ("type", "Spectrum"),
        ("device.cell.name", "EXAMPLE_gh356d53_145"),
        ("meta.operator.name", "Ringo"),
        ("junk", None),
        ("device.junk.name", None),
        ("meta.operator.junk", None),
    ],
    ids=[
        "simple",
        "nested",
        "nested-json",
        "simple-missing",
        "nested-missing",
        "nested-json-missing",
    ],
)
def test_getattr_nested(measurement, name, expected):
    assert getattr_nested(measurement, name) == expected
