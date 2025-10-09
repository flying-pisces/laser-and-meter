from maskhub.analysis_functions.dataset.example import (
    dataset_analysis_function_example,
)

FUNCTIONS = [
    dataset_analysis_function_example,
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
