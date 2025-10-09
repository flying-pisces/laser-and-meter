import os
from dynaconf import Dynaconf
from importlib.resources import files
from maskhub.core.aws import acquire_app_secrets
from maskhub.core.cloud_jobs import ENABLED_LAMBDA_BACKGROUND_FUNCTIONS
from pathlib import Path
from sqlalchemy.pool import NullPool


HOME = os.path.expanduser("~")
db_file_path = os.path.join(HOME, "maskhub.db")
DEFAULT_DB = "sqlite:///{}".format(db_file_path.replace("\\", "/"))
DEFAULT_DB_OPTIONS = '{"max_overflow": 100}'
DEFAULT_STORAGE = os.path.join(HOME, "maskhub")
AWS_REGION = "us-west-2"
VERSION = "2.98.27"
ROOT_PATH = Path(files("maskhub"))


def init_app(app):
    CONFIG_FILE = _get_environment_configuration_file()
    settings = Dynaconf(
        root_path=str(ROOT_PATH),
        settings_files=[
            "maskhub/core/configs/shared.toml",
            CONFIG_FILE,
        ],
        envvar_prefix="MASKHUB",
        load_dotenv=True,
    )

    for key, value in settings.items():
        app.config[key] = value

    environment = settings.get("ENVIRONMENT")
    _override_environment_specific_configs(app, environment)
    app.is_lambda_context = False
    _add_config_helpers(app)
    app.add_template_global(VERSION, "version")


def _get_environment_configuration_file():
    config_file = os.getenv("MASKHUB_CONFIG")
    if not config_file:
        environment = os.environ.get("MASKHUB_ENVIRONMENT")
        if environment == "production":
            config_file = "maskhub/core/configs/production.toml"
        elif environment == "staging":
            config_file = "maskhub/core/configs/staging.toml"
        else:
            config_file = "maskhub/core/configs/local.toml"
    return config_file


def _override_environment_specific_configs(app, env: str):
    if env == "local":
        app.config["SQLALCHEMY_DATABASE_URI"] = app.config.get("DB", DEFAULT_DB)
        app.config["SQLALCHEMY_DATABASE_URI_READONLY"] = app.config.get("DB_READONLY")

    if env == "local" or env == "testing":
        app.config["TEST_DATA_ROOT"] = app.config.get("TEST_DATA_ROOT", "./test_data")
        app.config["STORAGE"] = app.config.get("STORAGE", DEFAULT_STORAGE)

    if app.config["TESTING"] and app.config.get("USE_READ_REPLICA_FOR_TESTS", None):
        app.config.update(**acquire_app_secrets(env, AWS_REGION))

    if env == "production" or env == "staging":
        app.config.update(**acquire_app_secrets(env, AWS_REGION))
        _validate_required_secrets(env, app.config)
        app.config["ENABLED_LAMBDA_BACKGROUND_FUNCTIONS"] = ENABLED_LAMBDA_BACKGROUND_FUNCTIONS


def _validate_required_secrets(env: str, config: dict):
    REQUIRED_SECRETS_BY_ENV = {
        "staging": [
            "LAMBDA_API_TOKEN",
            "OIDC_CLIENT_ID",
            "OIDC_CLIENT_SECRET",
            "CACHE_REDIS_PASSWORD",
            "SECRET_KEY",
            "SQLALCHEMY_DATABASE_URI",
        ],
        "production": [
            "LAMBDA_API_TOKEN",
            "MES_DB_HOST",
            "MES_DB_NAME",
            "MES_DB_PSW",
            "MES_DB_USER",
            "MES_PASSWORD",
            "MES_USER",
            "OIDC_CLIENT_ID",
            "OIDC_CLIENT_SECRET",
            "CACHE_REDIS_PASSWORD",
            "SECRET_KEY",
            "SQLALCHEMY_DATABASE_URI",
            "SQLALCHEMY_DATABASE_URI_READONLY",
            "GF_SFTP_USER",
            "GF_SFTP_PASSWORD",
            "GF_SFTP_HOST",
            "GF_SFTP_HOST_KEY_ED25519",
        ],
    }
    for key in REQUIRED_SECRETS_BY_ENV[env]:
        assert key in config, f"Missing required config key: {key}"


def _add_config_helpers(app):
    if "STATIC_FOLDER" in app.config:
        app.static_folder = app.config["STATIC_FOLDER"]
    if "TEMPLATE_FOLDER" in app.config:
        app.template_folder = app.config["TEMPLATE_FOLDER"]
    if "sqlite" in app.config["SQLALCHEMY_DATABASE_URI"]:
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"poolclass": NullPool}

    app.secret_key = app.config["SECRET_KEY"]
