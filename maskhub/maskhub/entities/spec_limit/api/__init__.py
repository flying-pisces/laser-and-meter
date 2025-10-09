import json
import sqlalchemy
from flask_restx import Namespace, Resource
from flask import abort, request, current_app
from maskhub.core.api.v2 import crud, search
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub import models
from maskhub.entities.spec_limit.api import parsers, schemas
from maskhub.entities.spec_limit.frontend import create_new_revision, create_spec_limit
from maskhub.entities.spec_limit.forms import SpecLimitNewForm


spec_limit_api = Namespace("spec_limits", "Spec Limits")


@spec_limit_api.route("/<id>", endpoint="spec_limit")
class SpecLimitResource(Resource):
    """Get a single spec limit"""

    def get(self, id):
        spec_limit = models.SpecLimit.query.get_or_404(id)
        return schemas.SpecLimit().dump(spec_limit)

    @spec_limit_api.expect(crud.get_put_parser(parsers.spec_limit))
    @spec_limit_api.doc(security="apikey")
    @require_api_token([roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def put(self, id):
        """Update an existing object"""
        args = parsers.spec_limit.parse_args()
        spec_limit = models.SpecLimit.query.get_or_404(id)
        try:
            bin_limits = json.loads(args.get("bin_limits"))
            criteria = json.loads(args.get("criteria"))
            list_bin_strategy = args.get("list_bin_strategy")
            # If important information hasn't been changed, then edit the object otherwise create a revision
            if bin_limits == spec_limit.bin_limits and criteria == spec_limit.criteria and list_bin_strategy == spec_limit.bin_limits:
                form = SpecLimitNewForm(obj=spec_limit, **args)
                if not form.validate():
                    abort(400, f"Form validation failed: {form.errors}")
                form.populate_obj(spec_limit)
                models.db.session.add(spec_limit)
                models.db.session.commit()
                return schemas.SpecLimit().dump(spec_limit)
            else:
                spec_limit_revision = create_new_revision(spec_limit, args)
                return schemas.SpecLimit().dump(spec_limit_revision)
        except sqlalchemy.exc.IntegrityError as e:
            models.db.session.rollback()
            abort(400, str(e))
        except Exception as e:
            abort(400, str(e))

    @spec_limit_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        """Delete a Spec Limit"""
        spec_limit = models.SpecLimit.query.get_or_404(id)
        models.db.session.delete(spec_limit)
        models.db.session.commit()
        return {"delete": "ok"}


@spec_limit_api.route("/", endpoint="spec_limits")
class SpecLimitsResource(Resource):
    """All spec limits"""

    def get(self):
        """Get Spec Limits matching criteria
        """
        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}

        spec_limit_search = search.Search(app=current_app, model=models.SpecLimit)
        spec_limit_search.top = None
        spec_limit_search.columns = [models.SpecLimit]
        query, args, unmatched_args = spec_limit_search.query(args, None)
        spec_limits = query.all()
        return schemas.SpecLimit(many=True).dump(spec_limits)

    @spec_limit_api.expect(parsers.spec_limit)
    @spec_limit_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self):
        """Create a new Spec limit"""
        args = parsers.spec_limit.parse_args()
        args["bin_limits"] = json.loads(args["bin_limits"])
        if args.get("criteria"):
            args["criteria"] = json.loads(args["criteria"])
        try:
            spec_limit = create_spec_limit(args)
            return schemas.SpecLimit().dump(spec_limit)
        except sqlalchemy.exc.IntegrityError as e:
            models.db.session.rollback()
            abort(400, str(e))
