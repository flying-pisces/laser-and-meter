"""
Automates the creation of boring endpoints for specific data models.
"""

import json
from enum import Flag
from sqlite3 import IntegrityError
from flask_restx import Resource, Namespace
from flask_restx.reqparse import RequestParser
from marshmallow import Schema

from maskhub import models
from maskhub.links import OWNER_SYNONYMS
from maskhub.core.frontend.filters import plural
from maskhub.core.auth.access import roles as access_roles
from maskhub.core.auth.startup import require_api_token, get_current_user
from flask import abort, current_app
from flask import jsonify
from sqlalchemy.orm.relationships import _RelationshipDeclared
from sqlalchemy.orm.properties import ColumnProperty
from sqlalchemy.dialects.postgresql.json import JSONB


class Components(Flag):
    SINGLE = 1
    MULTI = 2
    BOTH = 3


def get_put_parser(parser):
    put_parser = parser.copy()
    for arg in put_parser.args:
        arg.required = False
    return put_parser


def default_model_search(model, parser: RequestParser, schema: type[Schema]):
    args = parser.parse_args()
    args = {k: v for k, v in args.items() if v is not None}
    query = model.query.filter_by(**args)
    things = query.limit(current_app.config["DEFAULT_QUERY_LIMIT"]).all()
    return jsonify(schema(many=True).dump(things))


def autocrud(
    api,
    model,
    description,
    parser,
    schema,
    component: Components = Components.BOTH,
    roles=[access_roles.ADMIN],
    include_delete=True,
    namespace: Namespace | None = None,
    overwrite_namespace_name: str | None = None,
):
    class CrudNamespace(Namespace):
        """A hacked namespace"""

        def _build_doc(self, cls, doc):
            """Hack build_doc to ignore GET where appropriate"""
            output = super()._build_doc(cls, doc)
            expecter = {"expect": output["expect"], "docsstring": "blahblah"}
            output = {"post": expecter, "put": expecter}
            return output

    class CrudsResource(Resource):
        """Get all the things"""

        @api.expect()
        def get(self):
            """Get complete table or lookup"""
            return default_model_search(self.model, self.put_parser, self.schema)

        def post(self):
            """Create a new object"""
            try:
                args = self.parser.parse_args()
                cleaned_args = handle_relationship_inputs(self.model, args)
                cleaner_cleaned_args = handle_json_inputs(self.model, cleaned_args)
                user_col = [c for c in model.__mapper__.attrs if isinstance(c, _RelationshipDeclared) and c.key in OWNER_SYNONYMS]
                if user_col:
                    for c in user_col:
                        if not cleaner_cleaned_args.get(c.key + "_id"):
                            cleaner_cleaned_args[c.key + "_id"] = get_current_user().id
                thing = self.model(**cleaner_cleaned_args)
                models.db.session.add(thing)
                models.db.session.commit()
            except IntegrityError as e:
                abort(400, str(e))
            return jsonify(self.schema().dump(thing))

    class CrudResource(Resource):
        """Just one thing"""

        def get(self, id):
            """Get a single object by ID"""
            thing = self.model.query.get_or_404(id)
            return jsonify(self.schema().dump(thing))

        def put(self, id):
            """Update an existing object"""
            try:
                args = self.put_parser.parse_args()
                thing = self.model.query.get(id)
                cleaned_args = handle_relationship_inputs(self.model, args)
                cleaner_cleaned_args = handle_json_inputs(self.model, cleaned_args)
                for key, value in cleaner_cleaned_args.items():
                    if value is not None:
                        setattr(thing, key, value)
                        if key.endswith("_ids") and hasattr(thing, plural(key[:-4])):
                            setattr(thing, plural(key[:-4]), value)
                models.db.session.add(thing)
                models.db.session.commit()
            except IntegrityError as e:
                abort(400, str(e))
            return jsonify(self.schema().dump(thing))

        if include_delete:

            def delete(self, id):
                """Delete an existing object"""
                thing = self.model.query.get_or_404(id)
                models.db.session.delete(thing)
                models.db.session.commit()
                return {"delete": "ok"}

    """Useful for building really boring endpoints"""
    model_name = overwrite_namespace_name or model.__name__.lower()
    crud_namespace = CrudNamespace(plural(model_name), description)
    # Add existing resources to crud namespace
    if namespace:
        for resource_route in namespace.resources:
            for url in resource_route.urls:
                crud_namespace.add_resource(resource_route.resource, url, **resource_route.kwargs)

    # Make a separate parser for PUTs which does not require anything
    put_parser = get_put_parser(parser)

    options = dict(model=model, schema=schema, parser=parser)

    if component & Components.SINGLE:
        single = type(f"{model.__name__}Resource", (CrudResource,), options)
        single.put = require_api_token(roles)(api.doc(security="apikey")(api.expect(put_parser)(single.put)))
        if include_delete:
            single.delete = require_api_token(roles)(api.doc(security="apikey")(single.delete))
        single.put_parser = put_parser
        single.get = single.get

        # Add the endpoint
        crud_namespace.add_resource(single, "/<id>", endpoint=model_name)

    if component & Components.MULTI:
        multi = type(f"{model.__name__}sResource", (CrudsResource,), options)
        multi.post = require_api_token(roles)(api.doc(security="apikey")(api.expect(parser)(multi.post)))
        multi.put_parser = put_parser
        multi.get = api.expect(put_parser)(multi.get)
        # Add the endpoint
        crud_namespace.add_resource(multi, "/", endpoint=plural(model_name))

    api.add_namespace(crud_namespace, "/" + plural(model_name))


def handle_relationship_inputs(model, args: dict) -> dict:
    """
    Converts relationship args to model instances if they match column names on the given database model.

    Examples:
        Input: args = {"subassembly": 1}
        Output: {"subassembly": Subassembly(1)}

        Input: args = {"subassemblies": [1, 2, 3]}
        Output: {"subassemblies": [Subassembly(1), Subassembly(2), Subassembly(3)]}
    """
    relationship_inputs = [col for col in model.__mapper__.attrs if isinstance(col, _RelationshipDeclared)]
    for col in relationship_inputs:
        model_instances = []
        if isinstance(col.argument, str):
            target_model = models.lookup(col.argument)
        else:
            target_model = col.argument

        args_key = None
        if args.get(col.key):
            args_key = col.key
        elif col.secondary_synchronize_pairs and args.get(plural(col.secondary_synchronize_pairs[0][1].key)):
            args_key = plural(col.secondary_synchronize_pairs[0][1].key)

        if args_key:
            values = args[args_key] if isinstance(args[args_key], list) else [args[args_key]]
            for value in values:
                model_instances.append(target_model.query.filter(target_model.id == value).one_or_none())
            args[args_key] = model_instances if isinstance(args[args_key], list) else model_instances[0]
    return args


def handle_json_inputs(model, args: dict) -> dict:
    column_inputs = [col for col in model.__mapper__.attrs if isinstance(col, ColumnProperty)]
    json_inputs = [col for col in column_inputs if isinstance(col.columns[0].type, JSONB)]
    for col in json_inputs:
        if args.get(col.key) and isinstance(args.get(col.key), str):
            args[col.key] = json.loads(args.get(col.key))
    return args
