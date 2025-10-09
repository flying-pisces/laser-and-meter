import jwt
from flask import (
    session,
    current_app,
)
from sqlalchemy.sql import func
import maskhub.models

scopes = "openid email profile"


def get_and_update_user():
    token = current_app.oidc.authorize_access_token()
    user = current_app.oidc.parse_id_token(token, session.get('oidc_nonce'))
    session["user"] = user
    user_db = maskhub.models.MaskhubUser.query.filter_by(
        username=user.preferred_username
    ).first()
    user_info = current_app.oidc.userinfo()
    service_account = True if "serviceAccount" in user else False
    session["user_info"] = user_info
    session["roles"] = user_info.get(
        "groups", []
    )  # user roles mapping -> user.get("resource_access",{}).get("maskhub",{}).get("roles",[])
    token = jwt.encode(
        {
            "roles": session["roles"],
            "username": user.preferred_username,
        },
        current_app.config["SECRET_KEY"],
        algorithm="HS256",
    )

    if user_db:
        user_db.last_login = func.now()
        user_db.name = user.given_name + " " + user.family_name
        user_db.service_account = service_account
        if token != user_db.jwt:
            user_db.jwt = token
        maskhub.models.db.session.commit()
    else:
        user_db = maskhub.models.MaskhubUser(
            name=user.given_name + (" ") + user.family_name,
            username=user.preferred_username,
            last_login=func.now(),
            jwt=token,
            service_account=service_account,
        )
        maskhub.models.db.session.add(user_db)
        maskhub.models.db.session.commit()
