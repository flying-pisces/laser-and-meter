from flask_restx import abort, Namespace, Resource
from flask import current_app


poll_api = Namespace("poll", "poll")


def init(api):
    api.add_namespace(poll_api, "/poll")


@poll_api.route("/database", endpoint="poll_database")
class PollDatabaseResource(Resource):
    def get(self):
        if not current_app.config.get("SQLALCHEMY_DATABASE_URI").startswith("sqlite://"):
            abort(400, "Your populator worker is pointing to a sqlite db. But your server is not!!!")
        return {"success": 200}
