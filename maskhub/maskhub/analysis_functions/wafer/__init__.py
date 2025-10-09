from maskhub.analysis_functions.wafer.wafer_statistics import wafer_statistics
from maskhub.analysis_functions.wafer.circuit_screening import circuit_screening
from maskhub.analysis_functions.wafer.example import wafer_analysis_function_example
from maskhub.analysis_functions.wafer.opcm_wafer_map import opcm_wafer_map
from maskhub.analysis_functions.wafer.screening.circuit_screening_strangler_fig import circuit_screening as circuit_screening_refactor
from maskhub.analysis_functions.screening.main import circuit_screening_v2

FUNCTIONS = [
    wafer_statistics,
    circuit_screening,
    wafer_analysis_function_example,
    opcm_wafer_map,
    circuit_screening_refactor,
    circuit_screening_v2
]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
