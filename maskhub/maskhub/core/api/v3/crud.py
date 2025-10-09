from flask_restx import Resource, Namespace


def parser_with_optional_args(parser):
    """Modifies a parser so that all arguments are optional"""
    put_parser = parser.copy()
    for arg in put_parser.args:
        arg.required = False
    return put_parser


class CrudAPIRegistry(object):
    """A registry for CRUD APIs"""

    def __init__(self, api):
        """Constructor"""
        self.api = api

    def add_crud_namespace(self, crud_namespace):
        """Adds a crud namespace defined as a class"""
        self.api.add_namespace(crud_namespace())


class CrudNamespace(Namespace):
    """A CRUD namespace"""

    model = None

    def __init__(self):
        """Override the constructor"""
        self.model_name = self.model.model_name
        description = self.__class__.__doc__
        super().__init__(self.model_name, description)
        self.add_resources()

    def add_resources(self):
        """Create the resources for the API endpoint"""
        options = dict(model=self.model)

        # Add the endpoints for one object
        single = type(f"{self.model_name}SingleResource", (Resource,), options)
        single.get = self.get_one
        self.add_resource(single, "/<id>", endpoint=self.model_name)

        # Add the endpoint for multiple objects
        multi = type(f"{self.model_name}MultiResource", (Resource,), options)
        multi.get = self.get_many
        self.add_resource(multi, "/", endpoint=self.model_name + "_many")

    def get_one(self, id):
        """Get one thing"""
        return self.model

    def get_many(self):
        """Get many things"""
        return [self.model]
