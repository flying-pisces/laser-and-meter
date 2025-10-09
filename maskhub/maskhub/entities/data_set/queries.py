from maskhub import joins, models
from maskhub.entities.data_set.utils import get_dataset_study_meta_key
from sqlalchemy import or_


def get_bad_measurements_for_dataset(dataset: models.DataSet) -> list:
    bad_measurements = (
        models.Measurement.query.join(models.DataSet.measurements)
        .filter(models.DataSet.id == dataset.id)
        .filter(models.Measurement.is_bad.is_(True))
        .with_entities(models.Measurement.id)
    )

    return bad_measurements.all()


def get_dataset_measurements_for_object(dataset_id: int, obj_model, obj_id: int) -> set:
    measurements = (
        joins.query(models.Measurement, obj_model)
        .filter(obj_model.id == obj_id)
        .join(models.Measurement.data_sets)
        .filter(models.DataSet.id == dataset_id)
        .with_entities(models.Measurement.id)
        .distinct(models.Measurement.id)
        .all()
    )

    return set(x.id for x in measurements)


def get_dataset_measurements_query(dataset_id: int, filter_by_study_meta_keys: bool = False) -> list[models.Measurement]:  # noqa
    measurement_query = models.Measurement.query.join(models.DataSet.measurements).filter(models.DataSet.id == dataset_id)

    if filter_by_study_meta_keys:
        dataset = models.DataSet.query.get(dataset_id)
        device_groups = get_dataset_study_meta_key(dataset, "device_group_name")
        measurement_types = get_dataset_study_meta_key(dataset, "measurement_type_name")

        if device_groups:
            measurement_query = (
                measurement_query.join(models.Device, models.Measurement.device_id == models.Device.id)
                .join(
                    models.device_device_group_association,
                    models.Device.id == models.device_device_group_association.c.device_id,
                )
                .join(
                    models.DeviceGroup,
                    models.DeviceGroup.id == models.device_device_group_association.c.device_group_id,
                )
                .filter(models.DeviceGroup.name.in_(device_groups))
            )

        if measurement_types:
            measurement_query = measurement_query.filter(models.Measurement.type.in_(measurement_types))

    return measurement_query


def get_devices_for_dataset(dataset_id: int, wafer_name: str, die_x: int, die_y: int) -> list:
    devices = (
        models.Cell.query.join(models.Device)
        .join(models.Measurement, models.Device.id == models.Measurement.device_id)
        .join(models.measurement_dataset_association)
        .join(models.HeuristicResult, models.Measurement.id == models.HeuristicResult.measurement_id, isouter=True)
        .join(models.Analysis, models.Measurement.id == models.Analysis.measurement_id, isouter=True)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .filter(or_(models.Analysis.is_latest.is_(True), models.Analysis.is_latest.is_(None)))
    )

    if wafer_name and die_x is not None and die_y is not None:
        devices = (
            devices.join(models.Die, models.Measurement.die_id == models.Die.id)
            .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
            .filter(models.Wafer.name == wafer_name)
            .filter(models.Die.x == die_x)
            .filter(models.Die.y == die_y)
        )

    return devices.with_entities(
        models.Cell.name,
        models.Measurement.is_bad,
        models.HeuristicResult.success,
        models.Analysis.is_latest,
        models.Analysis.is_bad,
    ).all()


def get_dies_for_dataset(dataset: models.DataSet) -> list:
    dies = (
        models.Die.query.join(models.Measurement, models.Measurement.die_id == models.Die.id)
        .join(models.Measurement.data_sets)
        .filter(models.DataSet.id == dataset.id)
    )

    return dies.all()


def get_failed_measurements_for_dataset(dataset: models.DataSet) -> list:
    failed_measurements = (
        models.HeuristicResult.query.join(models.HeuristicResult.measurement)
        .join(models.Measurement.data_sets)
        .filter(models.DataSet.id == dataset.id)
        .filter(models.HeuristicResult.success.is_(False))
        .with_entities(models.Measurement.id)
    )

    return failed_measurements.all()


def get_wafer_testsite(wafer_id: int) -> models.Testsite | None:
    testsite = (
        models.Testsite.query.join(models.Testsite.masks)
        .join(models.Mask.cells)
        .join(models.Cell.devices)
        .join(models.Device.measurements)
        .join(models.Measurement.dies)
        .join(models.Die.wafer)
        .filter(models.Wafer.id == wafer_id)
    )

    return testsite.first()


def get_runs_for_dataset(dataset: models.DataSet) -> list:
    runs = (
        models.Run.query.join(models.Project)
        .filter(models.Project.id == dataset.project_id)
        .with_entities(models.Run.id, models.Run.name)
        .order_by(models.Run.id.desc())
        .limit(100)
    )

    return runs.all()
