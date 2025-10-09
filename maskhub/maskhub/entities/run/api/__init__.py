import io
import json
import tarfile
import tempfile
from flask import abort, current_app, request, send_file
from flask_restx import Namespace, Resource
from maskhub import models, storage
from maskhub.analysis_functions import (
    trigger_manifest_configured_die_run_device_group_analysis_by_run_id,
)
from maskhub.core import aws
from maskhub.core.upsert import upsert
from maskhub.core.api.v2 import crud, search
from maskhub.entities.measurement.api.v2.schemas import Measurement
from maskhub.entities.measurement.paths import get_download_filename
from maskhub.entities.run.api import parsers, schemas
from maskhub.frontend.formats import convert_to_json_compatible
from maskhub.heuristics import trigger_measurement_heuristics_job
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.test_request.run_file import set_test_request, BadRunMappingError
from maskhub.entities.run.marking import run_mark_bad, run_mark_por, run_unmark_flags
from maskhub.entities.run.frontend import trigger_specs
from maskhub.entities.run.runfile_parser import create_retest_runfile
from maskhub.entities.test_request.status_update import step_forward
from maskhub.entities.test_request.enums import TestRequestStatus


run_api = Namespace("runs", "Run data")


@run_api.route("/<id>", endpoint="run")
class RunResource(Resource):
    """Get a single run"""

    def get(self, id):
        run = models.Run.query.get_or_404(id)
        return schemas.Run().dump(run)

    @run_api.expect(crud.get_put_parser(parsers.run))
    @run_api.doc(security="apikey")
    @require_api_token([roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def put(self, id):
        """Update an existing object"""
        run_put_parser = crud.get_put_parser(parsers.run)
        args = run_put_parser.parse_args()
        run = models.Run.query.get_or_404(id)

        run_is_por = run.is_por
        run_is_bad = run.is_bad
        run_is_spc = run.is_spc

        is_por = args.get("is_por") or run_is_por
        is_bad = args.get("is_bad") or run_is_bad
        is_spc = args.get("is_spc") or run_is_spc

        if is_por is not None:
            run.is_por = is_por

        if is_bad is not None:
            run.is_bad = is_bad

        if is_spc is not None:
            run.is_spc = is_spc

        if is_por != run_is_por or is_bad != run_is_bad:
            for m in run.measurements:
                m.is_bad = is_bad
                m.is_por = is_por
                models.db.session.add(m)

        for key, value in args.items():
            if value is not None:
                setattr(run, key, value)
        models.db.session.add(run)
        models.db.session.commit()
        return schemas.Run().dump(run)

    @run_api.doc(security="apikey")
    @require_api_token([roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def delete(self, id):
        """Delete a Run"""
        run = models.Run.query.get_or_404(id)
        models.db.session.delete(run)
        models.db.session.commit()
        return {"delete": "ok"}


@run_api.route("/", endpoint="runs")
class RunsResource(Resource):
    """All runs"""

    def get(self):
        """Get Runs matching criteria
        A free-form search which allows you search for various combinations.
        You can search for multiple values for the same field using comma separated list

        Examples:

            /runs/?name=BMENT06000_C1LT_49_xgzZqT_h5
            /runs/?measurement_meta[mask_id]=895
            /runs/?measurement_device_id=195414244
        """
        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}

        run_search = search.Search(app=current_app, model=models.Run)
        run_search.top = None
        run_search.columns = [models.Run]
        query, args, unmatched_args = run_search.query(args, None)
        runs = query.all()
        return schemas.Run(many=True).dump(runs)

    @run_api.expect(parsers.run)
    @run_api.doc(security="apikey")
    @require_api_token([roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def post(self):
        """Create a new Run or return existing based on name"""
        args = parsers.run.parse_args()
        if not args.get("project_id"):
            args["project_id"] = _get_project_id_from_mask_id_args(args)

        if args.get("expected_material_counts", ""):
            raw_counts = args["expected_material_counts"]
            try:
                parsed_counts = json.loads(convert_to_json_compatible(raw_counts))
                if not is_valid_expected_material_counts(parsed_counts):
                    raise ValueError("Expected a list of [str, int, int, int] items.")
            except (ValueError, json.JSONDecodeError) as e:
                abort(400, f"Error decoding expected_material_counts: {str(e)}")
            args["expected_material_counts"] = parsed_counts

        try:
            input_args_in_model = {k: v for k, v in args.items() if k in models.Run.__table__.columns}
            run = upsert(models.Run, input_args_in_model, "name", "project_id", "test_request_id")

            if "spc__" in run.name.lower():
                run.is_spc = True
                models.db.session.add(run)
                models.db.session.commit()

            _try_to_upload_runfile_and_set_test_request(run, args.get("runfile"))

            if run.test_request_id:
                test_request = models.TestRequest.query.get_or_404(run.test_request_id)
                step_forward(test_request, TestRequestStatus.testing_in_progress)

        except Exception as e:
            abort(400, str(e))
        return schemas.Run().dump(run)


@run_api.route("/<id>/raw", endpoint="run_raw")
class RunDataResource(Resource):
    """Download Runs including measurements and data"""

    def get(self, id):
        run = models.Run.query.get_or_404(id)
        tf = io.BytesIO()
        # write the gzip tarball
        with tarfile.open(name=f"{run.id}.tar.gz", mode="w:gz", fileobj=tf) as tar:
            # Write run metadata into the tarball.
            with tempfile.NamedTemporaryFile(mode="wt") as tempmeta:
                metainfo = tarfile.TarInfo(name="run_metadata.json")
                json.dump(schemas.Run().dump(run), tempmeta, indent=4)
                metainfo.size = tempmeta.tell()
                with open(tempmeta.name, mode="rb") as tempmetar:
                    tar.addfile(tarinfo=metainfo, fileobj=tempmetar)
            # Write the raw data and measurements metadata into the tarball.
            measurementschema = Measurement()
            for m in run.measurements:
                with tempfile.NamedTemporaryFile(mode="wt") as tempmeta:
                    metainfo = tarfile.TarInfo(name=f"measurement_metadata_{m.id}.json")
                    json.dump(measurementschema.dump(m), tempmeta, indent=4)
                    metainfo.size = tempmeta.tell()
                    with open(tempmeta.name, "rb") as tempmetar:
                        tar.addfile(tarinfo=metainfo, fileobj=tempmetar)
                    datainfo = tarfile.TarInfo(name=get_download_filename(m))
                    datainfo.size = aws.get_size(m.filename)
                    tar.addfile(tarinfo=datainfo, fileobj=aws.download_from_s3(m.filename))
        tf.seek(0)
        return send_file(
            tf,
            as_attachment=True,
            download_name=f"{run.id}-{run.name}.tar.gz",
            mimetype="octet-stream",
            max_age=-1,
        )


@run_api.route("/<id>/runfile", endpoint="run_runfile")
class RunRunfileResource(Resource):
    """Test run file for a run"""

    def get(self, id):
        """Get the raw test run file"""
        run = models.Run.query.get_or_404(id)
        if not run.has_runfile:
            return {"error": "Run does not have a run file"}
        return send_file(
            storage.get_run_file(run),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=f"{run.name}.xlsx",
        )

    @run_api.expect(parsers.run_runfile)
    @run_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        """Insert a run file"""
        args = parsers.run_runfile.parse_args()
        runfile_stream = args["runfile"]
        run = models.Run.query.get_or_404(id)
        _try_to_upload_runfile_and_set_test_request(run, runfile_stream)
        return {"Uploaded runfile": "OK"}


@run_api.route("/<id>/retest_runfile", endpoint="run_retest_runfile")
class RunRetestRunfileResource(Resource):
    """Restest run file for a run"""

    def get(self, id):
        """Get the retest run file"""
        run = models.Run.query.get_or_404(id)
        if not run.has_runfile:
            return {"error": "Run does not have a run file"}
        return send_file(
            create_retest_runfile(run.id, storage.get_run_file(run).getvalue()),
            mimetype="application/octet-stream",
            as_attachment=True,
            download_name=f"retest-{run.name}.xlsx",
        )


@run_api.route("/<name>/trigger_die_analysis", endpoint="run_analysis")
class RunTriggerAnalysis(Resource):
    # TODO: Remove this when we fully migrate to psiqic - psiqtest is slow to upgrade and still works but horrible.

    @run_api.expect(parsers.run_analysis)
    @run_api.doc(security="apikey")
    @require_api_token()
    def post(self, name):
        run = models.Run.query.filter(models.Run.name == name).order_by(models.Run.timestamp.desc()).first()
        if not run:
            abort(404, "Could not find run ID for given run name")

        run.run_completed = True
        models.db.session.add(run)
        models.db.session.commit()
        trigger_manifest_configured_die_run_device_group_analysis_by_run_id(run.id)

        return {"Success": run.id}


@run_api.route("/<id>/trigger_specs", endpoint="run_specs_trigger")
class RunTriggerSpecs(Resource):
    def post(self, id):
        try:
            trigger_specs(id)
        except Exception as e:
            abort(400, str(e))
        return {"Success": 200, "run_id": id}


@run_api.route("/<id>/trigger_die_analysis_by_id", endpoint="run_analysis_by_id")
class RunTriggerAnalysisByID(Resource):
    @run_api.expect(parsers.run_analysis)
    @run_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        try:
            int(id)
        except ValueError:
            abort(400, "Must provide an integer ID.")

        run = models.Run.query.get_or_404(id)

        run.run_completed = True
        models.db.session.add(run)
        models.db.session.commit()
        trigger_manifest_configured_die_run_device_group_analysis_by_run_id(id)

        return {"Success": run.id}


@run_api.route("/<id>/calculate_heuristics", endpoint="run_heuristics")
class RunTriggerHeuristics(Resource):
    """Calculate heuristics on all measurements in a run"""

    @run_api.expect(parsers.run_heuristics)
    @run_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        measurement_ids = models.Measurement.query.join(models.Run).filter(models.Run.id == id).with_entities(models.Measurement.id).all()
        mids = [m[0] for m in measurement_ids]

        for m in mids:
            trigger_measurement_heuristics_job(m)

        return {"Success": id}


@run_api.route("/<id>/mark_unmark_flags", endpoint="run_mark_unmark_flags")
class RunMarkUnmarkFlags(Resource):
    @run_api.expect(parsers.run_flags)
    @run_api.doc(security="apikey")
    @require_api_token()
    def post(self, id):
        flag_args = {
            "flag": request.form.get("flag"),
        }
        if flag_args["flag"] == "POR":
            run_mark_por(id)
        elif flag_args["flag"] == "BAD":
            run_mark_bad(id)
        elif flag_args["flag"] == "UNMARK":
            run_unmark_flags(id)
        else:
            abort(
                400,
                "Invalid Flag choice given! The input should be either POR, BAD or UNMARK.",
            )

        return {"Success": id}


def is_valid_expected_material_counts(expected_material_counts: list[list[str, int, int, int]]) -> bool:
    if not isinstance(expected_material_counts, list):
        return False

    seen_locations = set()

    for item in expected_material_counts:
        if (
            not isinstance(item, list)
            or len(item) != 4
            or not isinstance(item[0], str)
            or not isinstance(item[1], int)
            or not isinstance(item[2], int)
            or not isinstance(item[3], int)
        ):
            return False

        key = (item[0], item[1], item[2])
        if key in seen_locations:
            return False
        seen_locations.add(key)

    return True


def _get_project_id_from_mask_id_args(args: dict) -> int | None:
    if not args.get("mask_id") and not args.get("project_id"):
        abort(400, "You must provide one of 'mask_id' or 'project_id'.")

    if args.get("mask_id") and not args.get("project_id"):
        mask = models.Mask.query.get(args["mask_id"])
        if not mask:
            abort(404, f"Could not find mask {args['mask_id']} in the database.")

    return mask.project_id


def _try_to_upload_runfile_and_set_test_request(run: models.Run, runfile_stream: io.BytesIO):
    if runfile_stream:
        try:
            storage.store_run_file(run, runfile_stream)
        except Exception as e:
            abort(400, str(e))
        run.has_runfile = True

    if not run.test_request_id and runfile_stream:
        try:
            set_test_request(run, runfile_stream)
        except BadRunMappingError:
            current_app.logger.warning("Ignoring optional Run -> Test Request mapping", exc_info=True)

    if not runfile_stream and run.test_request_id:
        try:
            request_runfile = storage.get_request_runfile(models.TestRequest.query.get(run.test_request_id))
        except FileNotFoundError:
            request_runfile = None

        if request_runfile:
            storage.store_run_file(run, request_runfile)
            run.has_runfile = True

    models.db.session.add(run)
    models.db.session.commit()
