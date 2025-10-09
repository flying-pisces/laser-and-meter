from flask_restx import reqparse
from maskhub.models import BinListStrategies


spec_limit = reqparse.RequestParser()
spec_limit.add_argument("description", help="A helpful description")
spec_limit.add_argument("spec_id", required=True, help="Parent Spec")
spec_limit.add_argument("analysis_function", required=True, help="Name of Python function used to compute analysis keys")
spec_limit.add_argument("analysis_key", required=True, help="Name of analysis key used to compute the spec result")
spec_limit.add_argument(
    "bin_list_strategy",
    required=True,
    help="Determines the strategy used for grading if the value returned by the analysis key is a list or iterable",
    choices=tuple(s.value for s in BinListStrategies)
)
spec_limit.add_argument(
    "bin_limits",
    help="List = [A', A, B, C, ...] bin values with the same units as the analysis key output. Comparisons at bin limit boundaries choose the higher bin (So a value equal to A' will return an F grading). List must be monotonically increasing or decreasing." # noqa
)
spec_limit.add_argument("criteria", help="Criteria to select relevant analyses")
