from flask import render_template, session
from maskhub.core.auth.startup import require_auth
from maskhub.models import MaskhubUser


def init(bp):
    """Attach job URL rules"""
    bp.add_url_rule("/profile", endpoint="profile", view_func=profile)


@require_auth()
def profile():
    user = session["user"]
    token = (
        MaskhubUser.query.filter_by(
            username=session["user"]["preferred_username"]
        ).first()
    ).jwt
    roles = session["roles"]
    return render_template("profile.html", user=user, token=token, roles=roles)
