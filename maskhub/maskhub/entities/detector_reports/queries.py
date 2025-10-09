from maskhub import models


def get_tested_wafer_ids_for_datasets(dataset_ids: list[int]) -> dict[int, str]:
    wafer_rows = (
        models.Wafer.query.with_entities(models.Wafer.id, models.Wafer.name)
        .join(models.Die, models.Wafer.id == models.Die.wafer_id)
        .join(models.Measurement, models.Die.id == models.Measurement.die_id)
        .join(models.measurement_dataset_association, models.measurement_dataset_association.c.measurement_id == models.Measurement.id)
        .join(models.DataSet, models.measurement_dataset_association.c.data_set_id == models.DataSet.id)
        .filter(models.DataSet.id.in_(dataset_ids))
        .distinct()
        .order_by(models.Wafer.name.asc())
        .all()
    )
    return {wafer_id: wafer_name for wafer_id, wafer_name in wafer_rows}
