import io
import json
import pandas as pd
import tarfile
import tempfile
from flask import abort, current_app, jsonify, request, send_file
from flask_restx import Namespace, Resource

from maskhub import models, storage
from maskhub.core import aws
from maskhub.core.api.v2 import search
from maskhub.entities.measurement.api.v2 import parsers, schemas
from maskhub.entities.measurement.process import process_measurement_pipeline
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.measurement.paths import get_download_filename
from maskhub.entities.measurement.parse import parse
from maskhub.entities.measurement.load import (
    get_measurement_data,
)


MEASUREMENT_EXCLUDES = ["data", "lot_id", "wafer_id", "device_group_id", "children", "parents", "process_step_id"]
measurement_api = Namespace("measurements", "Measurement data")


@measurement_api.route("/", endpoint="measurements")
class MeasurementsResource(Resource):
    """All measurements"""

    @measurement_api.expect(parsers.measurement)
    @measurement_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def post(self):
        # TODO: this is massively convoluted, we can clean this up a ton
        args = parsers.measurement.parse_args()
        args = {k: args.get(k) for k in args if args.get(k)}

        # TODO: temporary until test stations get updated
        for item in MEASUREMENT_EXCLUDES:
            if args.get(item):
                del args[item]

        args["meta"] = json.loads(args["meta"]) if "meta" in args else {}

        measurement = models.Measurement()
        for k, v in args.items():
            if hasattr(measurement, k) and k not in ["start_time", "end_time"]:
                setattr(measurement, k, v)
        parsed_data = parse(request.files["data"])
        measurement.test_meta = parsed_data["test_meta"]
        measurement.format = parsed_data["format"].replace(".", "")
        process_measurement_pipeline(measurement, args)

        return schemas.Measurement().dump(measurement)

    def get(self):
        """Get measurement IDs matching criteria
        A free-form search which allows you search for various combinations.
        You can search for multiple values for the same field using comma separated list

        Examples:

            /measurements/?cell_name=DC123_S234_CL_L5_TEG1&wafer_id=116,117
            /measurements/?device=194438482&wafer_id=116&die_x=0&die_y=-1
            /measurements/?wafer=116&measurement_type=Spectrum&die=6359
            /measurements/?device=194438482&wafer=116&die=Die_-1_-2
            /measurements/?wafer_id=116&die_name=Die_-1_-2,Die_0_0
            /measurements/?cell_meta[device_group_id]=SMSS_PL_CB&wafer_id=124,125
        """
        # convert comma separated args
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}
        all_columns = args.pop("all_columns", "False") in ["True", "true"]
        exclude = args.pop("exclude", None)
        if exclude and not isinstance(exclude, list):
            exclude = [exclude]
        if exclude:
            exclude = [e for e in exclude if e.strip() not in ("parents", "children")]
        if not args:
            abort(406, "must provide some search criteria")

        measurements_search = search.Search(app=current_app, model=models.Measurement)
        measurements_search.top = None
        measurements_search.columns = [models.Measurement]
        query, args, unmatched_args = measurements_search.query(args, None, not all_columns)
        if all_columns:
            if exclude:
                m_loader = models.db.Load(models.Measurement)
                columns = [c.name for c in models.Measurement.__table__.c if c.name not in exclude]
                m_loader.load_only(*columns)
                query = query.options(m_loader)
                return schemas.Measurement(many=True, exclude=exclude).dump(query.all())
            else:
                return schemas.Measurement(many=True).dump(query.all())
        else:
            measurement_ids = [result.id for result in query.all()]
            return jsonify(measurement_ids)


@measurement_api.route("/raw", endpoint="measurements_data")
class MeasurementsRawResource(Resource):
    """Download raw data of a measurement search
    The syntax is the same as the corresponding search.

        Examples:

            /api/v2/measurements/raw?cell_name=DC123_S234_CL_L5_TEG1&wafer_id=116,117
            /api/v2/measurements/raw?device=194438482&wafer_id=116&die_x=0&die_y=-1
            /api/v2/measurements/raw?wafer=116&measurement_type=Spectrum&die=6359
            /api/v2/measurements/raw?device=194438482&wafer=116&die=Die_-1_-2
            /api/v2/measurements/raw?wafer_id=116&die_name=Die_-1_-2,Die_0_0
            /api/v2/measurements/raw?cell_meta[device_group_id]=SMSS_PL_CB&wafer_id=124,125

    """

    def get(self):
        args = {k: v.split(",") if "," in v else v for (k, v) in request.args.items()}
        if not args:
            abort(406, "must provide some search criteria")
        measurements_search = search.Search(app=current_app, model=models.Measurement)
        measurements_search.top = None
        measurements_search.columns = [models.Measurement]
        query, args, unmatched_args = measurements_search.query(args, None, True)
        tf = io.BytesIO()
        arg_name = "_".join(f"{k}={v}" for k, v in args.items())
        with tarfile.open(name=f"measurements_{arg_name}.tar.gz", mode="w:gz", fileobj=tf) as tar:
            measurementschema = schemas.Measurement()
            # write the gzip tarball
            for m in query.all():
                with tempfile.NamedTemporaryFile(mode="wt") as tempmeta:
                    metainfo = tarfile.TarInfo(name=f"measurement_metadata_{m.id}.json")
                    json.dump(dict(measurementschema.dump(m)), tempmeta, indent=4)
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
            download_name=f"measurements_{arg_name}.tar.gz",
            mimetype="octet-stream",
            max_age=-1,
        )


@measurement_api.route("/<id>/data", endpoint="measurement_data")
class MeasurementDataResource(Resource):
    """Measurement test data"""

    def get(self, id):
        """Get test_meta for a single measurement by id"""
        measurement = (
            models.Measurement.query.with_entities(
                models.Measurement.id,
                models.Measurement.format,
                models.Measurement.filename,
            )
            .filter(models.Measurement.id == id)
            .first()
        )
        if not measurement:
            abort(404)

        measurement_data = get_measurement_data(measurement)
        if not measurement_data:
            abort(404)

        return jsonify(measurement_data)


@measurement_api.route("/<id>/raw", endpoint="measurement_raw")
class MeasurementRawResource(Resource):
    """Get the measurment data file"""

    def get(self, id):
        """Get the measurement raw data file"""
        measurement = models.Measurement.query.get_or_404(id)

        return send_file(
            storage.get_measurement_file_data(measurement.filename),
            as_attachment=True,
            download_name=get_download_filename(measurement),
            mimetype="octet-stream",
        )


@measurement_api.route("/<id>/thumbnail", endpoint="measurement_thumbnail")
class MeasurementThumbnailResource(Resource):
    def get(self, id):
        measurement = models.Measurement.query.get_or_404(id)

        return send_file(
            storage.get_measurement_thumbnail(measurement.id),
            as_attachment=True,
            download_name=f"measurement_{id}_thumbnail.png",
            mimetype="octet-stream",
        )


@measurement_api.route("/<id>/raw_json", endpoint="measurement_raw_json")
class MeasurementRawJSONResource(Resource):
    """Get the measurment data file as a .json"""

    def get(self, id):
        """Get the measurement raw data file"""
        measurement = models.Measurement.query.get_or_404(id)
        if measurement.format == "json":
            return send_file(
                storage.get_measurement_file_data(measurement.filename),
                as_attachment=True,
                download_name=get_download_filename(measurement),
                mimetype="octet-stream",
            )
        elif measurement.format == "parquet":
            return send_file(
                _convert_parquet_to_json(measurement),
                as_attachment=True,
                download_name=f"measurement_{measurement.id}.json",
                mimetype="octet-stream",
            )
        else:
            abort(400, f"Seems like measurement {measurement.id} cannot be converted to .json.")


def _convert_parquet_to_json(measurement: models.Measurement):
    m_data = pd.read_parquet(get_measurement_data(measurement), engine="fastparquet")
    m_data_dict = m_data.to_dict(orient="split")
    return io.BytesIO(json.dumps(m_data_dict).encode())
