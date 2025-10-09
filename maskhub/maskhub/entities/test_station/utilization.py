from datetime import datetime, timedelta
from flask import current_app
from maskhub import models
from sqlalchemy import and_, func


def get_utilization_table(obj):
    """Fetches the full utilization table for a teststation"""
    measurements = _histogram(models.Measurement, models.Measurement.teststation_id == obj.id)
    heartbeats = _histogram(models.Heartbeat, models.Heartbeat.teststation_id == obj.id)
    errors = _histogram(
        models.Heartbeat,
        and_(models.Heartbeat.teststation_id == obj.id, models.Heartbeat.code < 0),
    )
    run_time = _measurement_duration_histogram(models.Measurement.teststation_id == obj.id)

    # Integrate the two histograms together
    times = sorted(set(measurements.keys()) | set(heartbeats.keys()) | set(run_time.keys()))
    return list(
        reversed(
            [
                dict(
                    time=time,
                    measurements=measurements.get(time, 0),
                    heartbeats=heartbeats.get(time, 0),
                    errors=errors.get(time, 0),
                    run_hours=round(run_time.get(time), 2) if run_time.get(time) else 0,
                )
                for time in times
            ]
        )
    )


def _histogram(model, condition):
    """Creates a daily histogram of timestamps for a model"""
    if current_app.config.get("SQLALCHEMY_DATABASE_URI").startswith("sqlite"):
        day = func.strftime("%Y-%m-%d", model.timestamp)
    else:
        utc_timestamp = func.timezone("UTC", model.timestamp)
        day = func.to_char(func.timezone("America/Los_Angeles", utc_timestamp), "YYYY-MM-DD")
    query = models.db.session.query(day, func.count(model.id))
    query = query.filter(condition).group_by(day).limit(1000)
    return _fill_blanks(query.all())


def _measurement_duration_histogram(condition):
    """Sums total measurement durations (in hours) per day"""
    if current_app.config.get("SQLALCHEMY_DATABASE_URI").startswith("sqlite"):
        day = func.strftime("%Y-%m-%d", models.Measurement.timestamp)
    else:
        utc_timestamp = func.timezone("UTC", models.Measurement.timestamp)
        day = func.to_char(func.timezone("America/Los_Angeles", utc_timestamp), "YYYY-MM-DD")

    duration_hours = func.sum(func.extract("epoch", models.Measurement.end_time - models.Measurement.start_time))

    query = models.db.session.query(day, duration_hours).filter(condition).group_by(day).limit(1000)

    return _fill_blanks(query.all())


def _fill_blanks(data):
    """Fills blank dates for the purposes of making tables"""
    lookup = dict(data)

    # Convert to datetimes
    data = [[datetime.strptime(time, "%Y-%m-%d"), count] for time, count in data]

    # Handle empty list
    if not data:
        return {}

    # Figure out the start, end and total duration, and generate all the rows
    start = min(time for time, count in data)
    end = max(time for time, count in data)
    total_days = int((end - start) / timedelta(days=1))
    times = [start + timedelta(days=i) for i in range(total_days + 1)]
    return {time: lookup.get(time.strftime("%Y-%m-%d"), 0) for time in times}
