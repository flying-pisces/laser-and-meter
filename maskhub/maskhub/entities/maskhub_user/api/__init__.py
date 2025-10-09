from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.maskhub_user.api import schemas

user_api = Namespace("users", "Users")


@user_api.route("/<id>", endpoint="user")
class UserResource(Resource):
    def get(self, id):
        user = models.MaskhubUser.query.get_or_404(id)
        user_dict = schemas.User().dump(user)
        user_dict["jwt"] = "redacted"

        return user_dict
