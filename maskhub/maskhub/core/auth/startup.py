from flask import session, request, redirect, url_for, abort, current_app, flash
from functools import wraps
from maskhub import models
from maskhub.core.auth import frontend as auth_frontend
from maskhub.models import MaskhubUser
import jwt
from datetime import datetime, timedelta, timezone
from authlib.integrations.flask_client import OAuth
from maskhub.core.auth.providers import scopes
from maskhub.core.auth.access import endpoints, wildcard_endpoints, roles
from sqlalchemy import func
from sqlalchemy.exc import OperationalError


def init_app(app):
    app.add_template_global(get_current_user_for_template, "current_user")
    app.add_template_global(logged_in, "logged_in")
    app.add_template_global(get_current_user_roles, "current_user_roles")
    app.add_template_global(user_has_required_role, "user_has_required_role")
    app.add_template_global(app.config.get("DISABLE_AUTH", False), "disabled_auth")

    if not app.config.get("DISABLE_AUTH"):
        app._oidc = OAuth(app)
        if app.config["OIDC_SCOPE"] is None:
            if app.config["OIDC_PROVIDER"] in scopes:
                app.config["OIDC_SCOPE"] = scopes[app.config["OIDC_PROVIDER"]]
        app._oidc.register(
            name="oidc",
            server_metadata_url=app.config["OIDC_METADATA_URL"],
            client_kwargs={
                "scope": app.config["OIDC_SCOPE"],
            },
        )
        app.oidc = app._oidc.oidc

        auth_frontend.is_provider(app.config["OIDC_PROVIDER"])
        app.register_blueprint(auth_frontend.oidc_bp)

    if app.config.get("DISABLE_AUTH") and not app.config.get("TESTING"):
        with app.app_context():
            try:
                _create_disabled_auth_user_if_not_exists()
            except OperationalError:
                pass
            app.before_request(_add_disabled_auth_user_and_roles_to_session)


def logged_in():
    """Determine if we are logged in"""
    return "user" in session


def get_current_user_for_template():
    if logged_in():
        return get_current_user()
    elif not current_app.config.get("DISABLE_AUTH"):
        flash("Your session has expired, please log in again", "warning")
        redirect("/login")


def get_current_user():
    if request.headers.get("X-API-KEY"):
        token = request.headers["X-API-KEY"]
        api_user = jwt.decode(
            request.headers["X-API-KEY"],
            key=current_app.config["SECRET_KEY"],
            algorithms=["HS256"],
        )["username"]
        maskhub_user = (
            models.MaskhubUser.query.filter(models.MaskhubUser.jwt == token).filter(models.MaskhubUser.username == api_user).one_or_none()
        )
        if not maskhub_user:
            abort(401, "Could not find username and corresponding token in database.")

        return maskhub_user

    if "user" not in session:
        return None

    # TODO: this is a nasty hack until we can sort out logins
    if hasattr(request, "current_user"):
        return request.current_user

    # Fetch from DB
    user = MaskhubUser.query.filter_by(username=session["user"]["preferred_username"]).first()
    request.current_user = user
    return user


def get_current_user_roles():
    """Get roles of the current user, for use in templates"""
    if "roles" in session:
        return session["roles"]
    else:
        return []


def require_auth(roles=[]):
    def require_auth_wrapper(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if current_app.config["TESTING"]:
                # TODO: this is a hack because I couldn't figure out how to get the pytest flask client to log in to OAuth. # noqa
                # It means that we can't test frontend security, but at least we can test frontend views. # noqa
                return f(*args, **kwargs)
            if not logged_in() and not current_app.config.get("DISABLE_AUTH"):
                session["return_uri"] = request.url
                return redirect(url_for("oidc.login"))
            if roles != [["maskhub_superadmin"]] and (roles and not (set(roles) & set(session["roles"]))):
                flash(
                    f"Required role: {roles} Currently assigned roles: {', '.join(session['roles']) if session['roles'] else None}",  # noqa
                    category="error",
                )
                abort(401)
            return f(*args, **kwargs)

        return decorated

    return require_auth_wrapper


def require_api_token(roles=[roles.ADMIN]):
    def get_token(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            token = None
            if "X-API-KEY" in request.headers:
                token = request.headers["X-API-KEY"]

            if not token:
                return abort(401, "No Token found in header")

            data = jwt.decode(
                token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"],
                options={"verify_signature": False},
            )
            user = MaskhubUser.query.filter(models.MaskhubUser.jwt == token).filter(models.MaskhubUser.username == data["username"]).first()
            if not user:
                abort(401, "Could not find username and corresponding token in database.")

            current_time = datetime.now(timezone.utc)
            user_last_login = user.last_login.replace(tzinfo=timezone.utc)

            if user and (user_last_login < (current_time - timedelta(days=30))) and not user.service_account:
                abort(
                    401,
                    f"You last logged into maskhub more than 30 days ago. Please, log in through a browser and retry. Last login:{user.last_login}, time: {(current_time - timedelta(days=30))} {(user_last_login < (current_time - timedelta(days=30))) or user.service_account}",  # noqa
                )
            if (set(roles) & set(data["roles"])) or current_app.config["DISABLE_AUTH"]:
                # return the normal data since the user is authorized
                return f(*args, **kwargs)
            else:
                # Refuse access if none of the roles match
                abort(
                    401,
                    f"You do not have sufficient permission to perform this action. Required: {roles} Assigned: {data['roles']}",  # noqa
                )

        return decorated

    return get_token


def user_has_required_role(url):
    user_roles = get_current_user_roles()
    if url in endpoints:
        role = endpoints.get(url)
        if role == "public" or role in user_roles:
            return True
        else:
            return False
    for wildcard, role in wildcard_endpoints.get("end", {}).items():
        if wildcard in url:
            if role in user_roles:
                return True
            else:
                return False
    for wildcard, role in wildcard_endpoints.get("start", {}).items():
        if wildcard in url:
            if role in user_roles:
                return True
            else:
                return False
    return True


def _create_disabled_auth_user_if_not_exists():
    user = models.MaskhubUser.query.filter_by(username="oidc@disabled").first()
    if user is None:
        token = jwt.encode(
            {"roles": ["user", "admin"], "username": "oidc@disabled"},
            current_app.config["SECRET_KEY"],
            algorithm="HS256",
        )
        user = models.MaskhubUser(
            username="oidc@disabled",
            jwt=token,
            last_login=func.now(),
            name="Fake User",
        )
        models.db.session.add(user)
        models.db.session.commit()


def _add_disabled_auth_user_and_roles_to_session():
    user_data = {
        "given_name": "OIDC",
        "family_name": "DISABLED",
        "preferred_username": "oidc@disabled",
        "resource_access": {"maskhub": {"roles": [roles.USER, roles.ADMIN]}},
    }
    session["user"] = user_data
    session["roles"] = user_data["resource_access"]["maskhub"]["roles"]
