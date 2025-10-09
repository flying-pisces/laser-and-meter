from maskhub.analysis_functions.attachment.example import attachment_analysis_example_function

FUNCTIONS = [attachment_analysis_example_function]

FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}
