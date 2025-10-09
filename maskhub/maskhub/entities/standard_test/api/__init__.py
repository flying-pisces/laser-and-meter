import datetime
from hashlib import md5
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from flask import send_file, abort
from flask_restx import Namespace, Resource
from maskhub import models, storage
from maskhub.entities.standard_test.api import schemas, parsers
from maskhub.entities.standard_test.runfile import get_test_runfile_duration
from maskhub.core.api.v2 import crud
from maskhub.entities.standard_test.frontend import make_standard_test_status_change
from maskhub.entities.standard_test.runfile import generate_runfile
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import get_current_user, require_api_token


standard_test_api = Namespace("standardtests", "Standard Tests")


def init(api):
    api.add_namespace(standard_test_api, "/standardtests")


@standard_test_api.route("/<id>", endpoint="standardtest")
class StandardTestResource(Resource):
    def get(self, id):
        """Get a single Standard Test"""
        standard_test = models.StandardTest.query.get_or_404(id)
        return schemas.StandardTest().dump(standard_test)

    @standard_test_api.expect(crud.get_put_parser(parsers.standard_test))
    @standard_test_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def put(self, id):
        """Update an existing Standard Test"""
        standard_test_put_parser = crud.get_put_parser(parsers.standard_test)
        args = standard_test_put_parser.parse_args()
        standard_test = models.StandardTest.query.get_or_404(id)
        for key, value in args.items():
            if value is not None:
                setattr(standard_test, key, value)
        models.db.session.add(standard_test)
        models.db.session.commit()
        return schemas.StandardTest().dump(standard_test)

    @standard_test_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        """Delete a Standard Test"""
        standard_test = models.StandardTest.query.get_or_404(id)
        models.db.session.delete(standard_test)
        models.db.session.commit()
        return {"delete": "ok"}


@standard_test_api.route("/", endpoint="standardtests")
class StandardTestsResource(Resource):
    def get(self):
        """List all Standard Tests"""
        standard_tests = models.StandardTest.query.all()
        return schemas.StandardTest(many=True).dump(standard_tests)

    @standard_test_api.expect(parsers.standard_test)
    @standard_test_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self):
        """Create a new Standard Test or return existing based on name"""
        args = parsers.standard_test.parse_args()

        # Create the standard test
        standard_test = models.StandardTest(
            name=args["name"],
            description=args.get("description"),
            mask_id=args["mask_id"],
        )

        models.db.session.add(standard_test)
        models.db.session.commit()

        return schemas.StandardTest().dump(standard_test)


@standard_test_api.route("/<id>/runfiles", endpoint="standardtest_runfiles")
class StandardTestRunFilesResource(Resource):
    """Test run files for a standard test"""

    def get(self, id):
        """Get all the raw test run files under the standard test"""
        standardtest = models.StandardTest.query.get_or_404(id)
        if not standardtest.runfile:
            return {"error": "Standard test does not have a test run file. Please upload or generate one."}

        stream = BytesIO()
        with ZipFile(stream, 'w') as zf:
            for f in standardtest.runfile:
                data = ZipInfo(f.filename)
                zf.writestr(data, storage.get_runfile_file(standardtest, f).read())
        stream.seek(0)

        return send_file(
            stream,
            as_attachment=True,
            download_name=f"{standardtest.name}_test_run_files_{datetime.datetime.utcnow()}.zip"
        )

    @standard_test_api.expect(parsers.runfile)
    @standard_test_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        """Insert a test run file onto the standard test"""
        args = parsers.runfile.parse_args()
        standardtest = models.StandardTest.query.get_or_404(id)
        content = args["runfile"]
        try:
            test_duration = get_test_runfile_duration(content)
        except Exception:
            test_duration = 0
        runfile = models.StandardTestRunFile(
            filename=content.filename,
            hash=md5(content.read()).hexdigest(),
            standardtest_id=standardtest.id,
            test_duration=test_duration
        )
        models.db.session.add(runfile)
        models.db.session.commit()

        content.seek(0)
        storage.store_runfile_file(standardtest, runfile, content)
        user_id = get_current_user().id
        message = (f"Posted test run file '{runfile.filename}'")
        make_standard_test_status_change(standardtest.id, message, user_id)

        return {"Uploaded test run file": "OK"}


@standard_test_api.route("/<id>/runfile/<runfile_filename>", endpoint="standardtest_runfile")
class StandardTestRunFileResource(Resource):
    """Test run files for a standard test"""

    def get(self, id, runfile_filename):
        """Get a test run file under the standard test by """
        standardtest = models.StandardTest.query.get_or_404(id)
        runfile = models.StandardTestRunFile.query.filter(
            models.StandardTestRunFile.filename == runfile_filename
        ).one_or_none()
        if not runfile:
            abort(404, description="Runfile not found under mask")

        content = storage.get_runfile_file(standardtest, runfile)

        return send_file(
            content,
            as_attachment=True,
            download_name=runfile.filename,
        )

    @standard_test_api.expect(parsers.runfile)
    @standard_test_api.doc(security="apikey")
    @require_api_token()
    def put(self, id, runfile_filename):
        """Update a test run file under a standard test"""
        args = parsers.runfile.parse_args()
        content = args["runfile"]

        standardtest = models.StandardTest.get_or_404(id)
        runfile = models.StandardTestRunFile.query.filter(
            models.StandardTestRunFile.filename == runfile_filename
        ).one_or_none()
        if not runfile:
            abort(404, description="Runfile not found under mask")

        runfile.hash = md5(content.read()).hexdigest()
        models.db.session.add(runfile)
        models.db.session.commit()

        content.seek(0)
        storage.store_runfile_file(standardtest, runfile, content)
        user_id = get_current_user().id
        message = (f"Updated test run file '{runfile.filename}' ")
        make_standard_test_status_change(standardtest.id, message, user_id)

        return {"Updated test run file": "OK"}


@standard_test_api.route("/<id>/generate_runfile", endpoint="standardtest_generate_runfile")
class StandardTestGenerateRunFileResource(Resource):
    """Autogenerate runfile for a standard test"""

    @standard_test_api.expect(parsers.generate_runfile)
    @standard_test_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        standard_test = models.StandardTest.query.get_or_404(id)
        generate_runfile(standard_test.id)
        return {"success": 200}
