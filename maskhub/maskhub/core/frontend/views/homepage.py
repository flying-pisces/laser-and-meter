"""
Renders the homepage
"""

import sqlalchemy
from sqlalchemy import func, nullslast
from flask import current_app, render_template, abort
from maskhub import models
from maskhub.core.auth.startup import get_current_user


def init(bp):
    """Hook up the URL rule"""
    bp.add_url_rule("/", endpoint="index", view_func=index)


def _get_project_list(user, count=20):
    """Get the list of recent/favourite projects"""
    projects = []
    if user:
        q = models.db.session.query(models.Project, func.max(models.Run.timestamp))
        q = q.join(models.Run, isouter=True)
        q = q.join(models.maskhubuser_project_association)
        q = q.join(models.MaskhubUser)
        q = q.group_by(models.Project.id)
        q = q.filter(models.MaskhubUser.id == user.id)
        q = q.order_by(nullslast(func.max(models.Run.timestamp).desc()))
        projects += q.all()

    if len(projects) < count:
        ids = [p.id for p, _ in projects]
        q = models.db.session.query(models.Project, func.max(models.Run.timestamp))
        q = q.join(models.Run, isouter=True)
        q = q.filter(models.Project.id.not_in(ids))
        q = q.group_by(models.Project.id)
        q = q.order_by(nullslast(func.max(models.Run.timestamp).desc()))
        q = q.limit(count - len(projects))
        projects += q.all()

    return projects


def index():
    """Homepage"""

    # Okta error messages
    if not current_app.config["DISABLE_AUTH"]:
        if current_app.config["OIDC_SCOPE"] is None:
            abort(503, description="OIDC_SCOPE is None")
        if current_app.config["OIDC_CLIENT_ID"] is None:
            abort(503, description="OIDC_CLIENT_ID is None")
        if current_app.config["OIDC_CLIENT_SECRET"] is None:
            abort(503, description="OIDC_CLIENT_SECRET is None")

    user = get_current_user()

    try:
        projects = _get_project_list(user)
    except sqlalchemy.exc.OperationalError:
        return render_template("initialize.html")

    return render_template(
        "index.html",
        projects=projects,
    )
