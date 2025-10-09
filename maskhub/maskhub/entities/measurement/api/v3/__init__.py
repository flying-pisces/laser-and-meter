import json
from flask import abort, request
from flask_restx import Resource
from pathlib import Path
from typing import Tuple
from sqlalchemy.orm.attributes import flag_modified

from maskhub import models
from maskhub.entities.measurement.api.v3 import parsers, schemas
from maskhub.core.api.v3.namespace import SecureNamespace
from maskhub.cache import cache
from maskhub.counting import delete_cached
from maskhub.entities.measurement.process import process_measurement_pipeline
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token, get_current_user
from maskhub.core.upsert import upsert


measurement_api = SecureNamespace("measurements", "Measurement data")


@measurement_api.route("/", endpoint="measurements")
class MeasurementsResource(Resource):
    @measurement_api.expect(parsers.measurement)
    @measurement_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def post(self):
        form_data = parsers.measurement.parse_args()

        if form_data["lot_name"] or form_data["device_name"]:
            mask_id, project_id = form_data["mask_id"], form_data["project_id"] = self._get_mask_id_and_associated_project_id(
                form_data["mask_id"]
            )
        run_id = form_data["run_id"] = _get_run_id(form_data["run_name"])

        meta = form_data.get("meta") or "{}"
        test_meta = form_data.get("test_meta") or "{}"

        try:
            meta = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse measurement metadata as JSON: {str(e)}.")

        if form_data["lot_name"] or form_data["wafer_name"] or form_data["die_x"] is not None or form_data["die_y"] is not None:  # noqa
            if form_data["lot_name"] and form_data["wafer_name"] and form_data["die_x"] is not None and form_data["die_y"] is not None:  # noqa
                lot_id, lot_name = self._get_or_create_lot_id_and_name(form_data["lot_name"], project_id)
                form_data["lot_id"], form_data["lot_name"] = lot_id, lot_name
                wafer_id, wafer_name = self._get_or_create_wafer_id_and_name(form_data["wafer_name"], lot_id)
                form_data["wafer_id"], form_data["wafer_name"] = wafer_id, wafer_name
                die_id, die_name = form_data["die_id"], form_data["die_name"] = self._get_or_create_die_id_and_name(
                    form_data["die_x"], form_data["die_y"], wafer_id
                )
                if form_data.get("die_ids", None):
                    form_data["die_ids"].append(die_id)
                else:
                    form_data["die_ids"] = [die_id]
                meta["die"] = die_name
                meta["lot"] = lot_name
                meta["wafer"] = wafer_name
            else:
                abort(400, "Must provide values for lot_name, wafer_name, die_x, and die_y all together.")
        if form_data["device_name"]:
            device_id, device_name, manifest_dg = form_data["device_id"], form_data["device_name"], form_data["device_group_name"] = (
                self._get_device_id_cell_name_and_manifest_device_group(form_data["device_name"], mask_id)
            )
            if form_data.get("device_ids", None):
                form_data["device_ids"].append(device_id)
            else:
                form_data["device_ids"] = [device_id]
            meta["device"] = device_name
            meta["device_group"] = manifest_dg

        test_station_id, test_station_name = _get_test_station_id_and_name(form_data["test_station_name"])
        form_data["test_station_id"], form_data["test_station_name"] = test_station_id, test_station_name

        if form_data["lot_name"] or form_data["device_name"]:
            meta["mask_id"] = mask_id

        if form_data["tag"]:
            meta["tag"] = form_data["tag"]

        meta["station"] = test_station_name

        try:
            test_meta = json.loads(test_meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse test/tool metadata as JSON: {str(e)}.")

        meas_format = _validate_and_return_measurement_file_format()

        measurement = models.Measurement(
            test_meta=test_meta,
            type=form_data["type"],
            format=meas_format,
            teststation_id=test_station_id,
            run_id=run_id,
            owner_id=get_current_user().id,
            meta=meta,
        )
        process_measurement_pipeline(measurement, form_data)

        return schemas.Measurement().dump(measurement)

    @staticmethod
    @cache.memoize()
    def _get_mask_id_and_associated_project_id(mask_id: int) -> Tuple[int, int]:
        mask = models.Mask.query.get(mask_id)
        if not mask:
            abort(400, f"Could not find mask #{mask_id} in the database.")
        return mask.id, mask.project_id

    @staticmethod
    @cache.memoize()
    def _get_or_create_lot_id_and_name(lot_name: str, project_id: int) -> int:
        lot_model_args = {"name": lot_name.strip(), "project_id": project_id}
        lot = upsert(models.Lot, lot_model_args, "name", "project_id")
        return lot.id, lot.name

    @staticmethod
    @cache.memoize()
    def _get_or_create_wafer_id_and_name(wafer_name: str, lot_id: int) -> int:
        wafer_model_args = {"name": wafer_name.strip(), "lot_id": lot_id}
        wafer = upsert(models.Wafer, wafer_model_args, "name", "lot_id")
        return wafer.id, wafer.name

    @staticmethod
    @cache.memoize()
    def _get_or_create_die_id_and_name(die_x: int, die_y: int, wafer_id: int) -> int:
        die_model_args = {
            "name": f"Die_{die_x}_{die_y}",
            "x": die_x,
            "y": die_y,
            "wafer_id": wafer_id,
        }
        die = upsert(models.Die, die_model_args, "name", "x", "y", "wafer_id")
        return die.id, die.name

    @staticmethod
    @cache.memoize()
    def _get_device_id_cell_name_and_manifest_device_group(device_name: str, mask_id: int) -> int:
        device = (
            models.Device.query.join(models.Cell)
            .join(models.Mask, models.Cell.mask_id == models.Mask.id)
            .filter(models.Mask.id == mask_id)
            .filter(models.Cell.name == device_name)
        ).one_or_none()
        if not device:
            abort(
                400,
                f"Could not find device {device_name} under mask #{mask_id} in the database.",
            )

        return device.id, device.cell.name, device.cell.meta.get("device_group_id")


@measurement_api.route("/subassemblies", endpoint="measurements_subassemblies")
class MeasurementsSubassembliesResource(Resource):
    @measurement_api.expect(parsers.measurements_subassemblies)
    @measurement_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def post(self):
        form_data = parsers.measurements_subassemblies.parse_args()
        run_id = form_data["run_id"] = _get_run_id(form_data["run_name"])

        form_data["subassembly_id"] = self._get_subassembly_id(form_data["subassembly_name"])

        optical_path_name = form_data.get("optical_path_name")
        if optical_path_name:
            form_data["optical_path_id"] = self._get_optical_path_id(optical_path_name, form_data["subassembly_id"])
        else:
            form_data["optical_path_id"] = None

        test_station_id, test_station_name = _get_test_station_id_and_name(form_data["test_station_name"])

        meta = form_data.get("meta") or "{}"
        test_meta = form_data.get("test_meta") or "{}"

        try:
            meta = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse measurement metadata as JSON: {str(e)}.")

        meta["subassembly"] = form_data["subassembly_name"]
        meta["station"] = test_station_name
        if optical_path_name:
            meta["optical_path"] = optical_path_name

        if form_data["tag"]:
            meta["tag"] = form_data["tag"]

        try:
            test_meta = json.loads(test_meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse test/tool metadata as JSON: {str(e)}.")

        meas_format = _validate_and_return_measurement_file_format()
        measurement = models.Measurement(
            test_meta=test_meta,
            type=form_data["type"],
            format=meas_format,
            teststation_id=test_station_id,
            run_id=run_id,
            owner_id=get_current_user().id,
            meta=meta,
        )

        process_measurement_pipeline(measurement, form_data)

        return schemas.Measurement().dump(measurement)

    @staticmethod
    @cache.memoize()
    def _get_subassembly_id(subassembly_name: str) -> int:
        subassembly = models.Subassembly.query.filter_by(container_name=subassembly_name).one_or_none()
        if not subassembly:
            abort(400, f"Could not find subassembly {subassembly_name} in the database.")
        return subassembly.id

    @staticmethod
    @cache.memoize()
    def _get_optical_path_id(optical_path_name: str, subassembly_id: int) -> int:
        subassembly = models.Subassembly.query.get(subassembly_id)
        optical_path_id = [
            o.id
            for o in subassembly.subassembly_request.subassembly_definition.optical_paths
            if o.name == optical_path_name  # noqa
        ]
        if not optical_path_id:
            abort(400, f"Could not find optical path {optical_path_name} linked to the subassembly definition for the subassembly.")  # noqa

        return optical_path_id[0]


@measurement_api.route("/<id>/data", endpoint="measurement_data")
class MeasurementDataResource(Resource):
    @measurement_api.expect(parsers.measurement_data)
    @measurement_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN, roles.MEASUREMENT_ADMIN])
    def put(self, id):
        form_data = parsers.measurement_data.parse_args()
        meta = form_data.get("meta")
        test_meta = form_data.get("test_meta")
        raw_data = request.files.get("raw_data")

        if not meta and not test_meta and not raw_data:
            return abort(400, "One of 'meta', 'test_meta', or 'raw_data' must be specified to update measurement.")

        measurement = models.Measurement.query.get_or_404(int(id))
        self._validate_and_update_jsonb_field(measurement, "meta", meta)
        self._validate_and_update_jsonb_field(measurement, "test_meta", test_meta)
        if request.files.get("raw_data"):
            measurement.format = _validate_and_return_measurement_file_format()

        if measurement.heuristic_results:
            (
                models.db.session.query(models.HeuristicResult)
                .filter(models.HeuristicResult.id.in_([hr.id for hr in measurement.heuristic_results]))
                .delete()
            )
        if measurement.analysis:
            (models.db.session.query(models.Analysis).filter(models.Analysis.id.in_([a.id for a in measurement.analysis])).delete())

        models.db.session.commit()
        process_measurement_pipeline(measurement, update=True)
        delete_cached(models.Measurement, measurement.id, None)

        return schemas.Measurement().dump(measurement)

    @staticmethod
    def _validate_and_update_jsonb_field(measurement: models.Measurement, field_name: str, field_value: str) -> None:
        if field_value:
            try:
                measurement_attribute = json.loads(field_value)
                setattr(measurement, field_name, measurement_attribute)
                flag_modified(measurement, field_name)
            except json.JSONDecodeError as e:
                abort(400, f"Could not parse measurement {field_name} as JSON: {str(e)}.")


@cache.memoize()
def _get_run_id(run_name: str) -> int:
    run = (models.Run.query.filter(models.Run.name == run_name)).one_or_none()

    if not run:
        abort(
            400,
            f"Could not find run {run_name} in the database.",
        )

    return run.id


@cache.memoize()
def _get_test_station_id_and_name(test_station_name: str) -> int:
    test_station = (models.TestStation.query.filter(models.TestStation.name == test_station_name.strip())).one_or_none()

    if not test_station:
        abort(400, f"Could not find station {test_station_name} in the database.")

    return test_station.id, test_station.name


def _validate_and_return_measurement_file_format() -> str:
    meas_format = Path(request.files["raw_data"].filename).suffix.strip(".")
    if meas_format not in ["parquet", "json"]:
        abort(400, "Could not upload raw data file. Must be a .parquet or .json file.")
    return meas_format
