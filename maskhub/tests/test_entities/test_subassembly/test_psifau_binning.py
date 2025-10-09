import pytest
from maskhub.entities.subassembly.psifau_binning import _apply_binning


@pytest.mark.parametrize(
    "loopback_values, bin_assigned",
    [
        pytest.param([-0.19, -0.18, -0.17, -0.19], "A", id="values_inside_tolerance_A"),
        pytest.param([-0.23, -0.24, -0.22, -0.2499], "A*", id="values_inside_tolerance_A*"),
        pytest.param([-0.19, -0.23, -0.24, -0.22], "A*", id="values_with_implied_tolerance_A*"),
        pytest.param([-0.23, -0.24, -0.22, -0.26], "B", id="values_inside_tolerance_B"),
        pytest.param([-0.23, -0.24, -0.19, -0.26], "B", id="values_with_implied_tolerance_B"),
        pytest.param([-0.23, -0.24, -0.324, -0.26], "B*", id="values_inside_tolerance_B*"),
        pytest.param([-0.23, -0.324, -0.19, -0.26], "B*", id="values_with_implied_tolerance_B*"),
        pytest.param([-0.19, -0.326, -0.17, -0.19], "F", id="values_inside_tolerance_F"),
    ],
)
def test_psifau_matching_binning(loopback_values, bin_assigned):
    _bin = _apply_binning(loopback_values)
    assert _bin == bin_assigned
