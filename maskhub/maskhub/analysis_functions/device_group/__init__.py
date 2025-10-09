from maskhub.analysis_functions.device_group.example import device_group_analysis_function_example
from maskhub.analysis_functions.device_group.amzi_field_dependent_loss import amzi_fdl_cutback
FUNCTIONS = [device_group_analysis_function_example, amzi_fdl_cutback]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
