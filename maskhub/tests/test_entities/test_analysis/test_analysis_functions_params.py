import inspect
import importlib
import pkgutil
import pytest

from maskhub import analysis_functions
from maskhub.analysis_functions.validators import EXACTLY_ONE_KEYS


def discover_analysis_function_modules():
    modules = []
    for finder, name, ispkg in pkgutil.iter_modules(analysis_functions.__path__):
        full_module_name = f"{analysis_functions.__name__}.{name}"
        module = importlib.import_module(full_module_name)
        modules.append(module)
    return modules


def collect_all_functions():
    all_functions = []
    for module in discover_analysis_function_modules():
        functions = getattr(module, "FUNCTIONS", None)
        if functions:
            all_functions.extend(functions)
    return all_functions


ALL_FUNCTIONS = collect_all_functions()


# run this test on every found analysis function
@pytest.mark.parametrize("func", ALL_FUNCTIONS)
def test_single_arg(func):
    # use inspect to get information an all analysis function arguments
    params = list(inspect.signature(func).parameters.values())

    # ignore arg-VAR_POSITIONAL and kwargs-VAR_KEYWORD
    real_params = [p for p in params if p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)]

    # the first arg must be the id
    assert len(real_params) >= 1, f"{func.__name__}: must have at least one argument of: {EXACTLY_ONE_KEYS}"
    first_param = real_params[0]
    # must be the only non default provided arg
    assert first_param.default is inspect.Parameter.empty, (
        f"{func.__name__}: first argument '{first_param.name}' must not have a default value"
    )

    # Remaining arguments must have default values
    for p in real_params[1:]:
        assert p.default is not inspect.Parameter.empty, f"{func.__name__}: argument '{p.name}' must have a default value"
