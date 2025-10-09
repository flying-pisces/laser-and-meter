"""
Functions to initialize and set logger used across the application.
"""

import logging
import logging.handlers
import os
import re
import sys
import time

from flask import render_template, request, session, current_app, g
from psiq_logging.formatter import PsiQJsonFormatter
from werkzeug.exceptions import InternalServerError


def make_directory_if_does_not_exist(path):
    """Make a directory if it does not exist"""
    if not os.path.exists(path):
        os.makedirs(path)


def init_app(app):
    """Attaches loggers to the app"""
    # Configure the main log file - normally maskhub.log
    environment = app.config["ENVIRONMENT"]
    app_name = "Maskhub"

    if app.config["DISABLE_LOGS"]:
        app.logger.disabled = True
        logging.getLogger("sqlalchemy.engine").disabled = True
        return

    if app.config["JSON_LOG_FORMAT"]:
        formatter = PsiQJsonFormatter(environment=environment, app_name=app_name)
    else:
        fmt = "%(asctime)s - %(levelname)s - %(message)s"  # noqa:E501
        formatter = logging.Formatter(fmt)

    make_directory_if_does_not_exist(os.path.dirname(app.config["LOG_FILE"]))
    file_handler = logging.handlers.TimedRotatingFileHandler(app.config["LOG_FILE"], when="D", backupCount=3)
    file_handler.setFormatter(formatter)
    main_logger = app.logger
    main_logger.addHandler(file_handler)
    if app.config["STREAM_LOG"]:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(formatter)
        main_logger.addHandler(stream_handler)
    main_logger.setLevel(logging.WARNING if app.config["TESTING"] else logging.INFO)

    @app.before_request
    def before_request():
        g.start = time.time_ns()

    @app.after_request
    def after_request(response):
        msg = f"{request.method} {request.path}: {response.status_code}"
        if app.config["LOG_ARGS"]:
            msg += f" - {dict(request.args)}"
        app.logger.info(msg, extra=_get_extra())
        return response

    # Collect errors
    @app.errorhandler(404)
    def notfound_error(exception):
        msg = f"{request.method} {request.path}: URL not found."
        app.logger.error(msg, extra=_get_extra())
        return render_template("404.html"), 404

    @app.errorhandler(401)
    def forbidden_error(exception):
        msg = f"{request.method} {request.path}: \
                You do not have sufficient permission to access this Resource"
        app.logger.error(msg, extra=_get_extra())
        return render_template("401.html"), 401

    @app.errorhandler(503)
    def serviceunavailable_error(exception):
        app.logger.error(exception, extra=_get_extra())
        oidc_stats = {
            "OIDC_PROVIDER": current_app.config["OIDC_PROVIDER"],
            "OIDC_CLIENT_ID is set": current_app.config["OIDC_CLIENT_ID"] is not None,
            "OIDC_CLIENT_SECRET is set": current_app.config["OIDC_CLIENT_SECRET"] is not None,
            "OIDC_SCOPE": current_app.config["OIDC_SCOPE"],
        }
        return (
            render_template("503.html", exception=exception, oidc_stats=oidc_stats),
            503,
        )

    @app.errorhandler(InternalServerError)
    def other_error(exception):
        app.logger.error("An unknown error occurred", exc_info=sys.exc_info(), extra=_get_extra())

        return render_template("500.html", exception=sys.exc_info()), 500

    def _get_extra():
        extra = {
            "remote_address": request.headers.get("X-Forwarded-For", request.remote_addr),
            "request.path": re.sub(r"/\d+", "/[id]", request.path),
            "milliseconds": int((time.time_ns() - g.start) // 1e6),
        }
        if "user" in session:
            extra["username"] = session["user"]["preferred_username"]
        return extra

    # Configure the database logger
    fmt = "%(asctime)s - %(levelname)s - %(message)s"
    make_directory_if_does_not_exist(os.path.dirname(app.config["SQL_LOG_FILE"]))
    file_handler = logging.handlers.TimedRotatingFileHandler(
        app.config["SQL_LOG_FILE"],
        when="D",
        backupCount=3,
    )
    formatter = logging.Formatter(fmt)
    file_handler.setFormatter(formatter)
    sql_logger = logging.getLogger("sqlalchemy.engine")
    sql_logger.addHandler(file_handler)
    sql_logger.setLevel(logging.WARNING if app.config["TESTING"] else logging.INFO)
