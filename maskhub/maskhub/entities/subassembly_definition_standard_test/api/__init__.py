import datetime
from hashlib import md5
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from flask import send_file, abort
from flask_restx import Namespace, Resource
from maskhub import models
from maskhub.core.auth.startup import get_current_user, require_api_token
from maskhub.entities.subassembly_definition_standard_test.api import parsers
from maskhub.entities.subassembly_definition_standard_test.frontend import make_sad_standard_test_status_change
from maskhub.entities.subassembly_definition_standard_test.storage import (
    get_subassembly_definition_standard_test_runfile_file,
    store_subassembly_definition_standard_test_runfile_file,
)

subassembly_definition_standard_test_api = Namespace("subassemblydefinitionstandardtests", "Subassembly Definition Standard Tests")


@subassembly_definition_standard_test_api.route("/<id>/runfiles", endpoint="subassembly_definition_standard_test_runfiles")
class SubassemblyDefinitionStandardTestRunFilesResource(Resource):
    """Test run files for a SAD standard test"""

    def get(self, id):
        """Get all the raw test run files under the SAD standard test"""
        subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(id)
        if not subassembly_definition_standard_test.runfiles:
            return {"error": "SAD Standard test does not have a test run file. Please upload or generate one."}

        stream = BytesIO()
        with ZipFile(stream, 'w') as zf:
            for f in subassembly_definition_standard_test.runfiles:
                data = ZipInfo(f.filename)
                zf.writestr(
                    data,
                    get_subassembly_definition_standard_test_runfile_file(
                        subassembly_definition_standard_test,
                        f.filename
                    ).read()
                )
        stream.seek(0)

        return send_file(
            stream,
            as_attachment=True,
            download_name=f"{subassembly_definition_standard_test.name}_test_run_files_{datetime.datetime.utcnow()}.zip"
        )

    @subassembly_definition_standard_test_api.expect(parsers.runfile)
    @subassembly_definition_standard_test_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        """Insert a test run file onto the SAD standard test"""
        args = parsers.runfile.parse_args()
        subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(id)
        content = args["runfile"]
        runfile = models.SubassemblyDefinitionStandardTestRunfile(
            filename=content.filename,
            hash=md5(content.read()).hexdigest(),
            standard_test_id=subassembly_definition_standard_test.id,
        )
        models.db.session.add(runfile)
        models.db.session.commit()

        content.seek(0)
        store_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, content.filename, content)
        user_id = get_current_user().id
        message = (f"Posted test run file '{runfile.filename}'")
        make_sad_standard_test_status_change(subassembly_definition_standard_test.id, message, user_id)

        return {"Uploaded test run file": "OK"}


@subassembly_definition_standard_test_api.route("/<id>/runfile/<runfile_filename>", endpoint="subassembly_definition_standard_test_runfile")
class SubassemblyDefinitionStandardTestRunFileResource(Resource):
    """Test run files for a SAD standard test"""

    def get(self, id, runfile_filename):
        """Get a test run file under the SAD standard test by ID"""
        subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.query.get_or_404(id)
        runfile = models.SubassemblyDefinitionStandardTestRunfile.query.filter(
            models.SubassemblyDefinitionStandardTestRunfile.filename == runfile_filename
        ).one_or_none()
        if not runfile:
            abort(404, description="Runfile not found under Subassembly Definition")

        content = get_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, runfile.filename)

        return send_file(
            content,
            as_attachment=True,
            download_name=runfile.filename,
        )

    @subassembly_definition_standard_test_api.expect(parsers.runfile)
    @subassembly_definition_standard_test_api.doc(security="apikey")
    @require_api_token()
    def put(self, id, runfile_filename):
        """Update a test run file under a SAD standard test"""
        args = parsers.runfile.parse_args()
        content = args["runfile"]

        subassembly_definition_standard_test = models.SubassemblyDefinitionStandardTest.get_or_404(id)
        runfile = models.SubassemblyDefinitionStandardTestRunfile.query.filter(
            models.SubassemblyDefinitionStandardTestRunfile.filename == runfile_filename
        ).one_or_none()
        if not runfile:
            abort(404, description="Runfile not found under Subassembly Definition")

        runfile.hash = md5(content.read()).hexdigest()
        models.db.session.add(runfile)
        models.db.session.commit()

        content.seek(0)
        store_subassembly_definition_standard_test_runfile_file(subassembly_definition_standard_test, content.filename, content)
        user_id = get_current_user().id
        message = (f"Updated test run file '{runfile.filename}' ")
        make_sad_standard_test_status_change(subassembly_definition_standard_test.id, message, user_id)

        return {"Updated test run file": "OK"}
