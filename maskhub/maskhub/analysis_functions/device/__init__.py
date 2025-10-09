from maskhub.analysis_functions.device.example import device_analysis_function_example

FUNCTIONS = [device_analysis_function_example]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}

DEVICE_FUNCTIONS_TO_RUN_AT_DIE_TRIGGER = []
