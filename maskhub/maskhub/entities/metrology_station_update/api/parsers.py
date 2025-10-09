from flask_restx import reqparse

from maskhub import models

metrologystationupdate = reqparse.RequestParser()
metrologystationupdate.add_argument(
    "station_name",
    required=True,
    help="Name of metrology station",
)
metrologystationupdate.add_argument(
    "status_code",
    required=True,
    choices=list(models.MetrologyStationStatusCode.values()),
    help="Status code to determine station uptime",
)
metrologystationupdate.add_argument(
    "status",
    required=True,
    help="Human-readable status about change to metrology station health",
)
