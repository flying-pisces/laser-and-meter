from maskhub import measurement_plots
from maskhub.analysis_functions import MODEL_FUNCTION_MAPPING

ALL_SUPPORTED_PLOT_TYPES = set(measurement_plots.MEASUREMENT_TYPES.keys())


def is_supported_type(measurement_type):
    """Test if a measurement type is supported"""
    return measurement_type in ALL_SUPPORTED_PLOT_TYPES


def init_app(app):
    """Lets us interrogate formats in templates"""
    formats = Formats(app)
    formats.init_app(app)


def convert_to_json_compatible(s: str) -> str:
    if not s:
        s = "{}"
    return s.replace("'", '"').replace("True", "true").replace("False", "false").replace("None", "null").replace("\n", "").replace("\r", "")


class Formats(object):
    """Tools for thinking about measurement and analysis formats"""

    def __init__(self, app):
        """Constructor"""
        pass

    def init_app(self, app):
        """Initialize the app"""
        app.add_template_global(self, "formats")

    def is_supported_type(self, measurement_type):
        """Test if a measurement type is supported"""
        return is_supported_type(measurement_type)

    def analysis_function_exists_for_model(self, model_name):
        """Checks if an analysis function exists for a model name"""
        return model_name in MODEL_FUNCTION_MAPPING
