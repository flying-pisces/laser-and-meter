from maskhub import models
from maskhub.entities.data_set.drilldown.forms import DieDataSetStatus
from maskhub.entities.data_set.queries import get_dataset_measurements_query
from sqlalchemy import cast, Integer


def get_die_id_from_drilldown(wafer_name: str, die_x: int, die_y: int) -> int:
    die = (
        models.Die.query.join(models.Wafer)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .one_or_none()
    )
    if die:
        return die.id


def get_drilldown_analyses(dataset_id: int, wafer_name: str, die_x: int, die_y: int):
    die_id = get_die_id_from_drilldown(wafer_name, die_x, die_y)
    analyses = (
        models.Analysis.query.filter(models.Analysis.die_id == die_id)
        .filter(models.Analysis.die_id == die_id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .filter(cast(models.Analysis.parameters["dataset_id"], Integer) == dataset_id)
        .all()
    )

    return analyses


def get_drilldown_maaf_analyses(
    dataset_id: list[int] | int,
    wafer_name: list[str] | str,
    die_x: list[int] | int,
    die_y: list[int] | int,
    multi=False,
) -> list[models.Analysis]:
    analyzed_measurements_maaf = (
        models.Analysis.query.join(
            models.Measurement, models.Analysis.measurement_id == models.Measurement.id
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
    )
    if multi:
        analyzed_measurements_maaf = (
            analyzed_measurements_maaf.filter(models.Wafer.name.in_(wafer_name))
            .filter(models.Die.x.in_(die_x))
            .filter(models.Die.y.in_(die_y))
            .filter(
                models.measurement_dataset_association.c.data_set_id.in_(dataset_id)
            )
        )
    else:
        analyzed_measurements_maaf = (
            analyzed_measurements_maaf.filter(models.Wafer.name == wafer_name)
            .filter(models.Die.x == die_x)
            .filter(models.Die.y == die_y)
            .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        )

    analyzed_dies_maaf = (
        models.Analysis.query.join(models.Die, models.Analysis.die_id == models.Die.id)
        .join(models.Wafer)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
    )
    if multi:
        dataset_id = list(set(dataset_id))
        analyzed_dies_maaf = (
            analyzed_dies_maaf.filter(models.Die.x.in_(die_x))
            .filter(models.Die.y.in_(die_y))
            .filter(models.Wafer.name.in_(wafer_name))
            .filter(models.Analysis.parameters["dataset_id"] != "null")
            .filter(
                cast(models.Analysis.parameters["dataset_id"], Integer).in_(dataset_id)
            )
        )
    else:
        analyzed_dies_maaf = (
            analyzed_dies_maaf.filter(models.Die.x == die_x)
            .filter(models.Die.y == die_y)
            .filter(models.Wafer.name == wafer_name)
            .filter(models.Analysis.parameters["dataset_id"] != "null")
            .filter(
                cast(models.Analysis.parameters["dataset_id"], Integer) == dataset_id
            )
        )

    return analyzed_measurements_maaf.union(analyzed_dies_maaf).all()


def get_relevant_dataset_drilldowns(
    dataset: models.DataSet,
) -> list[tuple[int, str, int, int, int]]:
    drilldowns = (
        get_dataset_measurements_query(dataset.id, filter_by_study_meta_keys=True)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer)
        .filter(models.DataSet.id == dataset.id)
        .with_entities(
            models.DataSet.id,
            models.Wafer.name,
            models.Die.id,
            models.Die.x,
            models.Die.y,
        )
        .distinct()
    )

    non_por_completed_drilldowns = drilldowns.join(
        models.measurement_dataset_association,
        (models.Die.id == models.measurement_dataset_association.c.die_id)
        & (models.DataSet.id == models.measurement_dataset_association.c.data_set_id),
    ).filter(
        models.measurement_dataset_association.c.status
        == DieDataSetStatus.analysis_completed_non_por.value
    )

    por_completed_drilldowns = drilldowns.join(
        models.measurement_dataset_association,
        (models.Die.id == models.measurement_dataset_association.c.die_id)
        & (models.DataSet.id == models.measurement_dataset_association.c.data_set_id),
    ).filter(
        models.measurement_dataset_association.c.status
        == DieDataSetStatus.analysis_completed_por.value
    )

    drilldowns = set(drilldowns.distinct().all())
    non_por_completed_drilldowns = set(non_por_completed_drilldowns.distinct().all())
    por_completed_drilldowns = set(por_completed_drilldowns.distinct().all())
    non_completed_triggerable_drilldowns = (
        drilldowns - non_por_completed_drilldowns - por_completed_drilldowns
    )
    non_por_triggerable_drilldowns = drilldowns - por_completed_drilldowns

    drilldowns_dic = dict(
        drilldowns=drilldowns,
        non_por_completed_drilldowns=non_por_completed_drilldowns,
        por_completed_drilldowns=por_completed_drilldowns,
        non_completed_triggerable_drilldowns=non_completed_triggerable_drilldowns,
        non_por_triggerable_drilldowns=non_por_triggerable_drilldowns,
    )

    return drilldowns_dic
