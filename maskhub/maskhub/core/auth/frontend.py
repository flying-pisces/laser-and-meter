import uuid
from authlib.integrations.base_client.errors import OAuthError
from flask import (
    render_template,
    session,
    redirect,
    url_for,
    current_app,
    Blueprint,
    flash,
)

from maskhub.core.auth.providers import providers

oidc_bp = Blueprint("oidc", __name__)


def is_provider(provider):
    if provider.lower() not in providers:
        raise KeyError(f"Provider {provider} is not supported!")


@oidc_bp.route("/login")
def login():
    nonce = str(uuid.uuid4())
    session['oidc_nonce'] = nonce

    # Generate the redirect URI
    redirect_uri = url_for(".auth", _external=True)

    flash("You were successfully logged in", "info")
    return current_app.oidc.authorize_redirect(redirect_uri, nonce=nonce)


@oidc_bp.route("/auth")
def auth():
    try:
        providers[current_app.config["OIDC_PROVIDER"]].get_and_update_user()
    except OAuthError as e:
        return render_template("oidc_error.html", exception=e)

    if "return_uri" in session:
        return redirect(session.pop("return_uri"))
    else:
        return redirect("/")


@oidc_bp.route("/logout")
def logout():
    session.pop("user", None)
    return render_template("logout.html")
