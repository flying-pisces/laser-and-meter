#!/usr/bin/python
# vim: set ft=python:

import os
import shutil
from datetime import datetime
from pathlib import Path

import click
import jwt
from flask_migrate import stamp

from maskhub import create_app
from maskhub.entities.layermap import defaults
from maskhub import models
from maskhub import populator
from maskhub.core.auth.access import roles
from maskhub.core.configs import VERSION

USER_ROLES = [roles.ADMIN, roles.MEASUREMENT_ADMIN, roles.USER]

app = create_app()
context = app.app_context().push()


def abort_if_false(ctx, param, value):
    if not value:
        ctx.abort()


def print_version(ctx, param, value):
    """Prints the version"""
    if not value or ctx.resilient_parsing:
        return
    click.echo(VERSION)
    ctx.exit()


def delete_database():
    """Deletes the database"""
    # Check that we are not running on production
    if not app.config.get("SQLALCHEMY_DATABASE_URI").startswith("sqlite://"):
        print("Not deleting the database")
        print(
            "Your SQLALCHEMY_DATABASE_URI starts with something \
                    other than sqlite://, and I am too scared to DROP TABLES"
        )
        return

    # Delete the SQLite DB
    path = app.config.get("SQLALCHEMY_DATABASE_URI").replace("sqlite:///", "")
    if os.path.exists(path):
        os.remove(path)
    print("Deleted SQlite database from disk")

    # Also empty the local working directory
    path = app.config["STORAGE"]
    if os.path.exists(path):
        shutil.rmtree(path)
        print("Deleted storage")

    # And clear the cache
    import redis

    r = redis.StrictRedis()
    r.flushdb()
    print("Cleared cache")


def create_database():
    """Creates the database"""
    models.db.create_all()
    defaults.insert()
    stamp()
    path = app.config["STORAGE"]
    Path(path).mkdir(exist_ok=True, parents=True)
    click.echo("Created database {}".format(app.config["SQLALCHEMY_DATABASE_URI"]))


def create_user():
    """Create a dummy user"""
    username = "example"
    name = "example"
    password = app.config["SECRET_KEY"]
    user = dict(roles=USER_ROLES, username=username)
    user_jwt = jwt.encode(user, password, algorithm="HS256")
    user = models.MaskhubUser(username=username, name=name, jwt=user_jwt, last_login=datetime.now())
    models.db.session.add(user)
    models.db.session.commit()


def populate_database():
    """Populates the database"""
    click.echo("Populating the database...")
    populator.populate(include_waferless_mask=True)
    click.echo("Finished populating the database.")


@click.command(name="delete")
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    callback=abort_if_false,
    expose_value=False,
    prompt="Are you sure you want to delete the database and all stored files?",
)
def db_delete():
    """Deletes the database"""
    delete_database()


@click.command(name="rebuild")
@click.option(
    "--yes",
    "-y",
    is_flag=True,
    callback=abort_if_false,
    expose_value=False,
    prompt="Are you sure you want to rebuild the database and delete all stored files?",
)
def db_rebuild():
    """Rebuilds the database"""
    delete_database()
    create_database()
    create_user()
    populate_database()


@click.command(name="create")
def db_create():
    """Creates a blank database"""
    create_database()


@click.command(name="status")
def db_status():
    """Get status of database"""
    path = app.config.get("SQLALCHEMY_DATABASE_URI").replace("sqlite:///", "")
    click.echo(path)
    if os.path.exists(path):
        click.echo("Exists, {} MB".format(os.path.getsize(path) / (1024**2)))
    else:
        click.echo("Does not exist")


@click.command(name="cli")
def db_cli():
    """Jump into CLI"""
    path = app.config.get("SQLALCHEMY_DATABASE_URI").replace("sqlite:///", "")
    import os

    os.system("sqlite3 {}".format(path))


@click.command(name="populate")
def db_populate():
    """Populate the database from some raw files"""
    populate_database()


@click.group()
def db():
    """Work with the database"""
    pass


@click.group()
def cache():
    """Work with the cache"""
    pass


@click.command(name="clear")
def cache_clear():
    """Clear the whole cache"""
    import redis

    r = redis.StrictRedis()
    r.flushdb()


@click.command(name="create")
def user_create():
    """Create a user"""
    create_user()


@click.command(name="list")
def user_list():
    """List users"""
    for user in models.MaskhubUser.query.all():
        secret = app.config["SECRET_KEY"]
        user_jwt = jwt.decode(
            user.jwt,
            secret=secret,
            algorithms=["HS256"],
        )
        roles = ", ".join(user_jwt["roles"])
        click.echo(f"{str(user.name):<20} {str(user.username):<20} {roles}")


@click.group()
def user():
    """Work with users"""
    pass


@click.command()
def config():
    """Debug configuration etc"""
    for key, value in dict(app.config).items():
        click.echo("{:<40}: {}".format(key, value))


@click.command()
@click.argument("schema_path")
def update_schema_diagram(schema_path: str):
    """Generate an ER diagram and save it to schema_path."""
    import eralchemy2

    # Monkey patch eralchemy
    def table_to_intermediary(table):
        """Transform an SQLAlchemy Table object to its intermediary representation."""
        return eralchemy2.sqla.Table(
            name=table.fullname,
            columns=[eralchemy2.sqla.column_to_intermediary(col) for col in table.c._colset],
        )

    eralchemy2.sqla.table_to_intermediary = table_to_intermediary
    eralchemy2.render_er(models.db.Model, schema_path)


@click.command()
def setup_env_file():
    """Generate .env file with all app configurations."""
    env_content = """# Environment Configuration
#
# Uncomment the following lines to load values into the configuration.
# If these lines are commented out, the variables will be loaded from the default configuration,
# and any default or fallback values from the following files will be used instead:
# - maskhub/core/configs/local.toml
# - maskhub/core/configs/shared.toml
#
# API Configuration
# MASKHUB_API_URL =
# MASKHUB_DEFAULT_API_VERSION =
# MASKHUB_DEFAULT_QUERY_LIMIT =
# MASKHUB_SWAGGER_UI_DOC_EXPANSION =

# App Tracking and Settings
# MASKHUB_BEHIND_PROXY =
# MASKHUB_ENVIRONMENT =
# MASKHUB_MAX_FORM_MEMORY_SIZE =
# MASKHUB_MONITOR_PERFORMANCE =
# MASKHUB_SQLALCHEMY_TRACK_MODIFICATIONS =
# MASKHUB_STORAGE =
# MASKHUB_STRICT_LOCAL =
# MASKHUB_TESTING =
# MASKHUB_USE_READ_REPLICA_FOR_TESTS =

# Auth
# MASKHUB_DISABLE_AUTH =
# MASKHUB_OIDC_CLIENT_ID =
# MASKHUB_OIDC_METADATA_URL =
# MASKHUB_OIDC_PROVIDER =
# MASKHUB_OIDC_SCOPE =
# MASKHUB_SECRET_KEY =

# AWS
# MASKHUB_SQS_ENDPOINT_URL =
# MASKHUB_S3_BASE_URL =

# Cache
# MASKHUB_CACHE_REDIS_HOST =
# MASKHUB_CACHE_REDIS_PASSWORD =
# MASKHUB_CACHE_REDIS_PORT =

# Database
# MASKHUB_DB =
# MASKHUB_DB_READONLY =

# Directories
# MASKHUB_DOCS_ROOT =
# MASKHUB_STATIC_FOLDER =
# MASKHUB_TEMPLATE_FOLDER =
# MASKHUB_TEST_DATA_ROOT =

# Email
# MASKHUB_SMTP_SERVER =
# MASKHUB_TEST_EMAIL =

# Gitlab
# MASKHUB_GITLAB_BASE_URL =

# Gunicorn
# MASKHUB_APP_RELOAD =
# MASKHUB_THREADS_PER_WORKER =
# MASKHUB_WORKERS =

# Logs
# MASKHUB_DISABLE_LOGS =
# MASKHUB_JSON_LOG_FORMAT =
# MASKHUB_LOG_ARGS =
# MASKHUB_LOG_FILE =
# MASKHUB_SQL_LOG_FILE =
# MASKHUB_STREAM_LOG =

# MES
# MASKHUB_MES_CONTAINER_SERVER =
# MASKHUB_MES_DB_HOST =
# MASKHUB_MES_DB_NAME =
# MASKHUB_MES_DB_PSW =
# MASKHUB_MES_DB_USER =
# MASKHUB_MES_PASSWORD =
# MASKHUB_MES_USER =

# GF ILOTS SFTP
# MASKHUB_GF_SFTP_USER =
# MASKHUB_GF_SFTP_PASSWORD =
# MASKHUB_GF_SFTP_HOST =
# MASKHUB_GF_SFTP_HOST_KEY_ED25519 =

# Pagination
# MASKHUB_INFINITE_SCROLL_PAGE_SIZE =
# MASKHUB_SEARCH_RESULTS_PER_PAGE =
"""
    with open(".env", "w") as f:
        f.write(env_content)
    print(".env file created successfully!")


@click.group()
@click.option(
    "--version",
    is_flag=True,
    callback=print_version,
    expose_value=False,
    is_eager=True,
    help="Show the version number.",
)
def cli():
    """Tools for working with maskhub"""
    pass


def main():
    print(app.config["SQLALCHEMY_DATABASE_URI"])
    print(app.config["STORAGE"])
    # Manipulate the database
    db.add_command(db_create)
    db.add_command(db_delete)
    db.add_command(db_status)
    db.add_command(db_rebuild)
    db.add_command(db_cli)
    db.add_command(db_populate)

    # Clear the cache
    cache.add_command(cache_clear)

    # Work with users
    user.add_command(user_create)
    user.add_command(user_list)

    # Set up top-level group
    cli.add_command(db)
    cli.add_command(user)
    cli.add_command(cache)
    cli.add_command(config)
    cli.add_command(update_schema_diagram)
    cli.add_command(setup_env_file)

    # Run Click
    cli()


if __name__ == "__main__":
    main()
