from abc import abstractmethod
from flask import render_template, redirect, url_for
from flask_bootstrap import Bootstrap
from maskhub.core.auth.blueprint_wrapper import AuthBlueprint
from maskhub.core.frontend import crud


def config():
    """Display current configuration"""
    return render_template("config.html")


def favicon():
    """Deal with weird behaviour in blueprints"""
    return redirect(url_for("static", filename="img/favicon.ico"))


class Frontend:
    """Super light wrapper around a blueprint"""

    def __init__(self, app):
        self.app = app
        self.blueprint = AuthBlueprint("frontend", __name__)
        self.blueprint.add_url_rule("/config", endpoint="config", view_func=config)
        self.blueprint.add_url_rule("/favicon.ico", view_func=favicon)

        app.bootstrap = Bootstrap()
        app.bootstrap.init_app(app)
        app.frontend = self
        self.cruds = {}

    def add_crud(self, model):
        """Mount CRUD endpoints"""
        c = crud.Crud(self.app, model=model)
        c.bind(self.blueprint)

    def add_crud_class(self, crud_class):
        """Mount CRUD endpoints defined as classes"""
        c = crud_class(self.app)
        c.bind(self.blueprint)
        self.cruds[c.model_name] = c

    def get_crud(self, name):
        """Look up a crud class"""
        return self.cruds.get(name)

    def add_url_rule(self, *args, **kwargs):
        """Just wrap"""
        self.blueprint.add_url_rule(*args, **kwargs)

    def add_rule(self, *args, **kwargs):
        """Just wrap"""
        self.blueprint.add_url_rule(*args, **kwargs)


class ModelBlueprints:
    """
    Basic class for models to inherit and add their blueprints
    """
    def __init__(self, bp):
        self.init(bp)

    @abstractmethod
    def init(self, api):
        """Add relevant namespaces to the API"""
        pass
