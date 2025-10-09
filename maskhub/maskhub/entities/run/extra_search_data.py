from datetime import timedelta
from maskhub import models
from sqlalchemy import func


def get_extra_data_for_preview(run_ids):
    """Just gets a bit of extra data to render previews"""
    query = (
        models.Measurement.query.with_entities(
            models.Measurement.run_id,
            func.avg(models.Measurement.end_time - models.Measurement.start_time).label("average_measurement_time"),
            func.count(models.Measurement.id).label("measurement_count"),
        )
        .filter(models.Measurement.run_id.in_(run_ids))
        .group_by(models.Measurement.run_id)
    ).all()

    run_measurement_info = {
        q.run_id: (
            round(q.average_measurement_time.total_seconds(), 2)
            if q.average_measurement_time is not None and isinstance(q.average_measurement_time, timedelta)
            else None
        )
        for q in query
    }

    return dict(
        run_measurement_info=run_measurement_info,
        runs_with_measurements=[r for r in run_measurement_info],
        run_measurement_counts={q.run_id: q.measurement_count for q in query},
    )


def get_measurement_info(obj, rows):
    return get_extra_data_for_preview([row.id for row in rows])
