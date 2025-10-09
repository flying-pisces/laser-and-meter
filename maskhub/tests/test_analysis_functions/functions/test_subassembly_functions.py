import json
import os
import pytest

from maskhub.analysis_functions.subassembly import (
    gmzi_electrical_and_thermal_initialization,
    referenced_insertion_loss,
)
from tests import TEST_DATA_PATH
from . import approximate_dictionary_values
from maskhub.analysis_functions.subassembly import (
    FUNCTIONS,
    subassembly_analysis_lower_order_function_example,
    subassembly_analysis_higher_order_function_example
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

SKIPPED_FUNCTIONS = {
    subassembly_analysis_lower_order_function_example,
    subassembly_analysis_higher_order_function_example
}
FUNCTION_PARAMETERS = {
    referenced_insertion_loss: (
        (212),
        dict(
            dut_measurement_ids=[
                12056317,
                12056329,
                12056340,
                12056352,
                12056364,
                12056373,
                12056383,
                12056394,
                12056406,
                12056418,
                12056428,
                12056440,
                12056453,
                12056463,
                12056472,
                12056483,
                12056493,
                12056507,
                12056517,
                12056529,
                12056541,
                12056552,
                12056562,
                12056571,
                12056583,
                12056595,
                12056607,
                12056618,
                12056630,
                12056641,
                12056654,
                12056663,
            ],
            reference_run_id=51957,
            power_meter_type="Keysight",
        ),
        json.load(
            TEST_DATA_PATH.joinpath(
                "analysis_functions/subassembly/referenced_insertion_loss.json"
            ).open("rb")
        ),
    ),
    gmzi_electrical_and_thermal_initialization: (
        (340),
        dict(
            initialization_and_logging_measurement_id=12642792,
            poling_measurement_id=12643025,
        ),
        json.load(
            TEST_DATA_PATH.joinpath(
                "analysis_functions/subassembly/gmzi_electrical_and_thermal_initialization.json"
            ).open("rb")
        ),
    ),
}
ANALYSIS_FUNCTION_PARAMETERS = {}
ANALYSIS_FUNCTION_PARAMETERS.update(FUNCTION_PARAMETERS)


@pytest.mark.parametrize("analysis_function", FUNCTIONS)
def test_all_subassembly_function_tests_included(analysis_function):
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
