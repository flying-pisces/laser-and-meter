from maskhub.analysis_functions.subassembly.referenced_insertion_loss import referenced_insertion_loss
from maskhub.analysis_functions.subassembly.gmzi_electrical_and_thermal_initialization import gmzi_electrical_and_thermal_initialization
from maskhub.analysis_functions.subassembly.example import (
    subassembly_analysis_lower_order_function_example,
    subassembly_analysis_higher_order_function_example
)

FUNCTIONS = [
    gmzi_electrical_and_thermal_initialization,
    referenced_insertion_loss,
    subassembly_analysis_lower_order_function_example,
    subassembly_analysis_higher_order_function_example,
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
