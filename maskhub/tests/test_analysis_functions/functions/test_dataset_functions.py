import os
import pytest
from . import approximate_dictionary_values
from maskhub.analysis_functions.dataset import (
    FUNCTIONS,
    dataset_analysis_function_example,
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
    dataset_analysis_function_example,
}
FUNCTION_PARAMETERS = {}
ANALYSIS_FUNCTION_PARAMETERS = {}
ANALYSIS_FUNCTION_PARAMETERS.update(FUNCTION_PARAMETERS)


@pytest.mark.parametrize("analysis_function", FUNCTIONS)
def test_all_dataset_function_tests_included(analysis_function):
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
