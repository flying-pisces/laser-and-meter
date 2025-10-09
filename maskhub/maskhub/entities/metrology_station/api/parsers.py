from flask_restx import reqparse

from maskhub import models


metrologystation = reqparse.RequestParser()
metrologystation.add_argument(
    "name",
    type=str,
    required=True,
    help="Unique name of metrology station",
)
metrologystation.add_argument(
    "status_code",
    required=False,
    choices=list(models.MetrologyStationStatusCode.values()),
    help="Status code to determine uptime",
)
metrologystation.add_argument(
    "status",
    type=str,
    required=False,
    help="Human-readable status about metrology station health",
)
