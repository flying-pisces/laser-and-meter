import datetime
from werkzeug.datastructures import ImmutableMultiDict

from flask import send_file
from maskhub.entities.test_request.run_file import get_complete_runfile
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.entities.test_request.api import schemas, parsers
from maskhub.core.api.v2 import crud
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token, get_current_user
from maskhub.entities.test_request.configuration import standard_test_types
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.test_request_definition import DieSelection

import json
import sqlalchemy

test_request_api = Namespace("testrequests", "Test Requests")


@test_request_api.route("/<id>", endpoint="testrequest")
class TestRequestResource(Resource):
    def get(self, id):
        """Get a single Test Request"""
        test_request = models.TestRequest.query.get_or_404(id)
        return schemas.TestRequest().dump(test_request)

    @test_request_api.expect(crud.get_put_parser(parsers.test_request))
    @test_request_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def put(self, id):
        """Update an existing Test Request"""
        test_request_put_parser = crud.get_put_parser(parsers.test_request)
        args = test_request_put_parser.parse_args()
        test_request = models.TestRequest.query.get_or_404(id)
        for key, value in args.items():
            if value is not None:
                setattr(test_request, key, value)
        models.db.session.add(test_request)
        models.db.session.commit()
        return schemas.TestRequest().dump(test_request)

    @test_request_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        """Delete a Test Request"""
        test_request = models.TestRequest.query.get_or_404(id)
        models.db.session.delete(test_request)
        models.db.session.commit()
        return {"delete": "ok"}


@test_request_api.route("/", endpoint="testrequests")
class TestRequestsResource(Resource):
    def get(self):
        """List all Test Requests"""
        test_requests = models.TestRequest.query.all()
        return schemas.TestRequest(many=True).dump(test_requests)

    @test_request_api.expect(parsers.test_request)
    @test_request_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self):
        """Create a new Test Request"""
        args = parsers.test_request.parse_args()

        # If there is a requestor specified use that, otherwise default to the current user
        if args.get("requestor_id"):
            requestor = models.MaskhubUser.query.get_or_404(args.get("requestor_id"))
        else:
            requestor = get_current_user()

        # If a specific test status is specified us that, otherwise default to "T&M Inbox"
        if args.get("status"):
            status = args.get("status")
        else:
            status = TestRequestStatus.test_definition_inbox.name

        # Get the mask associated with the request
        mask = models.Mask.query.get_or_404(args["mask_id"])

        meta = self.build_request_meta_data(args, requestor)
        db_wafers, unique_wafer_ids = get_db_wafers_and_unique_wafer_ids(meta["form_data"])
        if db_wafers:
            meta["form_data"]["material_details"]["db_wafer_ids"] = ",".join([str(w.id) for w in db_wafers])

        # Create the test setting
        test_request = models.TestRequest(
            requestor_id=requestor.id,
            mask_id=mask.id,
            meta=meta,
            description=args["test_objective"],
            test_instructions=args["test_instructions"],
            status=status,
            test_request_group_id=args.get("test_request_group_id"),
            test_goal=args.get("test_goal"),
            wafers=db_wafers or [],
        )
        models.db.session.add(test_request)
        try:
            models.db.session.commit()
        except sqlalchemy.exc.IntegrityError as e:
            models.db.session.rollback()
            return str(e)

        return schemas.TestRequest().dump(test_request)

    @staticmethod
    def build_request_meta_data(args, requestor):
        mask = models.Mask.query.get_or_404(args["mask_id"])
        testsite = mask.testsite

        for definition in standard_test_types:
            if args["test_measurement_type"].casefold().strip() == definition.test_type.casefold().strip():
                test_type = definition.test_type
                test_subtype = definition.test_subtypes[0]

        die_selection = DieSelection(**testsite.die_selection_presets[0])
        for preset in testsite.die_selection_presets:
            if "default" in preset.get("name"):
                die_selection = DieSelection(**preset)

        if args.get("estimated_arrival"):
            arrival = args.get("estimated_arrival").strftime("%Y-%m-%d")
        else:
            arrival = datetime.date.today().strftime("%Y-%m-%d")

        return {
            "form_data": {
                "overview": {
                    "name": requestor.username,
                    "mask_id": mask.id,
                    "priority": args["priority"],
                    "mask_name": mask.name,
                    "csrf_token": "API_Upload - there is no CSRF token",
                    "department": args["department"],
                    "description": args["test_objective"],
                },
                "test_type": args["test_type"],
                "csrf_token": None,
                "test_details": {
                    "test_type": test_type,
                    "csrf_token": "API_Upload - there is no CSRF token",
                    "test_subtype": test_subtype,
                    "test_instructions": args["test_instructions"],
                    "custom_device_list": [],
                    "standard_device_list": [],
                    "test_goal": args.get("test_goal"),
                },
                "material_details": {
                    "dies": testsite.wafer_dies,
                    "fab_id": args["fab"],
                    "lot_id": args["lot_id"],
                    "lot_description": args["lot_description"],
                    "arrival": arrival,
                    "die_size": f'{{"x": {testsite.die_size_x}, "y": {testsite.die_size_y}}}',
                    "wafer_id": args["wafer_ids"],
                    "csrf_token": "API_Upload - there is no CSRF token",
                    "die_offset": f'{{"x": {testsite.die_offset_x}, "y": {testsite.die_offset_y}}}',
                    "tracking_id": args["tracking_number"],
                    "die_selection": json.dumps(die_selection.to_ui_dict()),
                    "validation_lot_id": args.get("validation_lot_id"),
                },
            }
        }


@test_request_api.route("/<id>/runfile", endpoint="testrequest_runfile")
class TestRequestRunfileResource(Resource):
    def get(self, id):
        test_request = models.TestRequest.query.get_or_404(id)
        testsite = test_request.mask.testsite.name
        if test_request.meta["form_data"].get("material"):
            lot_id = test_request.meta["form_data"]["material"]["lot_id"]
        else:
            lot_id = test_request.meta["form_data"]["material_details"]["lot_id"]
        test_type = test_request.meta["form_data"]["test_type"]

        return send_file(
            get_complete_runfile(test_request),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=f"Runfile_TestRequest{test_request.id}_{testsite}_{lot_id}_{test_type}.xlsx",
        )


def get_db_wafers_and_unique_wafer_ids(form_data):
    wafer_ids = []
    if isinstance(form_data, ImmutableMultiDict) and form_data.getlist("wafer_id"):
        wafer_ids = form_data.getlist("wafer_id")
    elif isinstance(form_data, dict) and form_data.get("material_details", {}).get("wafer_id"):
        wafer_ids = form_data.get("material_details", {}).get("wafer_id")
        if not isinstance(wafer_ids, list):
            wafer_ids = [w.strip() for w in wafer_ids.split(",")]
    unique_wafer_ids = list(set(wafer_ids))
    db_wafers = [w for w in models.Wafer.query.filter(models.Wafer.name.in_(unique_wafer_ids)).all()]
    return db_wafers, unique_wafer_ids
