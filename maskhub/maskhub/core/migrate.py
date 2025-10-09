"""
Maskhub uses alembic to automate database schema changes.
Flask-Migrate is a nice way to hook alembic up to Flask-SQLAlchemy.

To create a new migrations folder:

    flask db init

To create a migration:

    flask db migrate -m "Description"

Then review the migration in `migrations/` before applying:

    flask db upgrade
"""
from maskhub import models
from flask_migrate import Migrate


def include_object(object, name, type_, reflected, compare_to):
    """
    Callback function to determine whether to include an object in the migration.
    """
    if type_ == 'table' and name in ("wafer_settings"):
        return False
    return True


def init_app(app):
    """
    Hooks up flask-migrate so that we can use alembic to
    automate database migrations
    """
    Migrate(app, models.db, render_as_batch=True, include_object=include_object)
