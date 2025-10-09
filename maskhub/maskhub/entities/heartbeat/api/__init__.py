import json
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.heartbeat.api import parsers, schemas
from maskhub.core.auth.startup import require_api_token
from maskhub.core import mail


heartbeat_api = Namespace("heartbeats", "Heartbeats")


@heartbeat_api.route("/", endpoint="heartbeats")
class HeartbeatsResource(Resource):
    """Heartbeats should be regularly emitted by teststations"""

    @heartbeat_api.expect(parsers.heartbeat)
    @heartbeat_api.doc(security="apikey")
    @require_api_token()
    def post(self):
        """Receives a heartbeat"""
        args = parsers.heartbeat.parse_args()

        if args.get("meta"):
            args["meta"] = json.loads(args.get("meta"))

        teststation = models.TestStation.query.get(args["teststation_id"])
        run_name = args.pop("run_name", None)
        if run_name:
            run_id = models.db.session.query(models.Run.id).filter_by(name=run_name).scalar()
            if run_id:
                args["run_id"] = run_id
                run_test_request_id = models.Run.query.get(run_id).test_request_id
                if run_test_request_id:
                    test_request = models.TestRequest.query.get(run_test_request_id)
                    if not test_request.ran_on_test_station_id:
                        test_request.ran_on_test_station_id = teststation.id
                        models.db.session.add(test_request)

        heartbeat = models.Heartbeat(**args)
        models.db.session.add(heartbeat)
        models.db.session.flush()

        teststation.status = args["status"].upper()
        teststation.code = args["code"]
        teststation.last_updated = heartbeat.timestamp
        teststation.version = args.get("version")

        models.db.session.add(teststation)
        models.db.session.commit()

        try:
            if args.get("exception") is not None or args["status"].upper() == "FAILED":
                message = mail.build_email(
                    f"MaskHub received an exception for test station : {teststation.name}",
                    ("opuranik@psiquantum.com"),
                    "heartbeat/failed_heartbeat_email.html",
                    {
                        "station_name": teststation.name,
                        "run_id": args.get("run_id"),
                        "exception": args.get("exception"),
                    },
                )
                mail.send_email(message)
        except Exception:
            pass

        return schemas.Heartbeat().dump(heartbeat)


@heartbeat_api.route("/<id>", endpoint="heartbeat")
class HeartbeatResource(Resource):
    """A single heartbeat"""

    def get(self, id):
        """Fetches a heartbeat"""
        heartbeat = models.Heartbeat.query.get_or_404(id)
        return schemas.Heartbeat().dump(heartbeat)
