import os
import pytest
from . import approximate_dictionary_values
from maskhub.analysis_functions.device_group import (
    FUNCTIONS,
    device_group_analysis_function_example,
    amzi_fdl_cutback,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.wrapper import validate_analysis_function_result
from psycopg2.errors import UndefinedColumn, UndefinedTable
from sqlalchemy.exc import ProgrammingError

if not os.environ.get("INCLUDE_READ_REPLICA_TESTS"):
    pytest.skip(
        allow_module_level=True,
        reason="Tests need access to data; should only run on CI",
    )

SKIPPED_FUNCTIONS = {device_group_analysis_function_example}
FUNCTION_PARAMETERS = {
    amzi_fdl_cutback: (
        (66965),
        dict(
            run_id=63031,
            die_id=149320,
            device_subset=["AMZI_PS_psL2p4_1"],
            wavelength_range_nm=[1558, 1562],
        ),
        {
            "cell_name": ["AMZI_PS_psL2p4_1"],
            "measurement": [14293548],
            "voltage_V": [[0, 40, 15, 0, -40, -15, 0]],
            "fit_success": [[True, True, True, True, True, True, True]],
            "fit_dev": [
                [
                    0.033827076829436364,
                    0.04027877071204882,
                    0.04091014357616386,
                    0.03699062760814782,
                    0.04111196894888525,
                    0.033427479029841584,
                    0.03399388109913766,
                ]
            ],
            "signal_diff_loss": [
                [
                    1.5233899837066296,
                    1.610533483680851,
                    1.5387777189411411,
                    1.5932993555636656,
                    1.6097766729621752,
                    1.6236639637970558,
                    1.510860904401414,
                ]
            ],
            "filtered_voltage_V": [[0, 40, 15, 0, -40, -15, 0]],
            "filtered_loss": [
                [
                    1.5233899837066296,
                    1.610533483680851,
                    1.5387777189411411,
                    1.5932993555636656,
                    1.6097766729621752,
                    1.6236639637970558,
                    1.510860904401414,
                ]
            ],
            "normalized_loss": [
                [
                    -10.314648723408437,
                    7.840247104554343,
                    -7.108870549551866,
                    4.249803746807409,
                    7.682578204830231,
                    10.575763795430358,
                    -12.92487357866167,
                ]
            ],
            "loss_offset": [1.57290029757899],
            "normalize_unit": ["dB/m"],
            "mean_loss": [1.57290029757899],
            "slope_fdl": [-0.07094870114678595],
            "intercept_fdl": [5.2529409393693124e-14],
            "fom_field_dependent_loss": -0.07094870114678595,
        },
    ),
}
ANALYSIS_FUNCTION_PARAMETERS = {}
ANALYSIS_FUNCTION_PARAMETERS.update(FUNCTION_PARAMETERS)


@pytest.mark.parametrize("analysis_function", FUNCTIONS)
def test_all_device_group_function_tests_included(analysis_function):
    tested_analysis_functions = set(ANALYSIS_FUNCTION_PARAMETERS.keys())

    assert (
        analysis_function in tested_analysis_functions
        or analysis_function in SKIPPED_FUNCTIONS
    ), f"{analysis_function.__name__} is not validated. Add an entry and default parameters to FUNCTION_PARAMETERS."


@pytest.mark.parametrize(
    "function, args, kwargs, output",
    [
        (function, params[0], params[1], params[2])
        for function, params in ANALYSIS_FUNCTION_PARAMETERS.items()
    ],
)
def test_all_analysis_functions(app_with_replica, function, args, kwargs, output):
    try:
        analysis_result = function(args, **kwargs)
        validate_analysis_function_result(analysis_result)
        assert isinstance(analysis_result, AnalysisFunctionOutput)
        assert analysis_result.output == approximate_dictionary_values(output, rel=0.2)
    except ProgrammingError as e:
        if isinstance(e.orig, (UndefinedColumn, UndefinedTable)):
            pass
        else:
            raise
