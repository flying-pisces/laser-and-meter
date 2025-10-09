from flask_restx import abort, Namespace, Resource
from maskhub import models
from maskhub.entities.data_set.api import parsers
from maskhub.entities.data_set.measurement_operations import add_measurements_to_dataset
from maskhub.entities.data_set.frontend import create_dataset_from_run
from maskhub.entities.data_set.frontend import trigger_refresh_measurements
from sqlalchemy import select


dataset_api = Namespace("datasets", "Datasets")


@dataset_api.route("/create_from_run", endpoint="dataset_create_from_run")
class DatasetsResource(Resource):
    """Creates dataset from a run ID"""

    @dataset_api.expect(parsers.dataset_create_from_run)
    @dataset_api.doc(security="apikey")
    def post(self):
        create_dataset_from_run()
        return {"code": 200}


@dataset_api.route("/<id>/measurement_ids", endpoint="dataset")
class DataSetResource(Resource):
    """Get a single dataset"""

    def get(self, id):
        dataset = models.DataSet.query.get_or_404(id)
        results = [
            m[0] for m in (
                models.db.session.execute(
                    select(models.measurement_dataset_association.c.measurement_id)
                    .where(models.measurement_dataset_association.c.data_set_id == dataset.id)
                    .distinct()
                ).fetchall()
            )
        ]
        return results


@dataset_api.route("/<id>/add_measurements", endpoint="dataset_add_measurements")
class AddMeasurementsToDatasetResource(Resource):
    @dataset_api.expect(parsers.dataset_add_measurements)
    @dataset_api.doc(security="apikey")
    def post(self, id):
        dataset = models.DataSet.query.get_or_404(id)
        args = parsers.dataset_add_measurements.parse_args()
        measurements = (
            models.Measurement.query
            .filter(models.Measurement.id.in_(args["measurement_ids"]))
            .all()
        )
        if not measurements:
            abort(404, "Could not find the measurements in the database.")
        add_measurements_to_dataset(measurements, dataset, api=True)
        return {
            "code": 200,
            "message": f"Added the {len(measurements)} measurements to the dataset."
        }


@dataset_api.route("/<id>/add_measurements_via_meta", endpoint="dataset_add_measurements_via_meta")
class DatasetsAddMeasurementResource(Resource):
    def post(self, id):
        trigger_refresh_measurements(dataset_id=id)
        return {"code": 200}
