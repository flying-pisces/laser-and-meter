from maskhub import models, counting


def test_blocking_non_blocking(run):  # noqa
    """Tests blocking, nonblocking, and cache behavior works as expected"""
    run = models.Run.query.get(1)

    # Cold cache
    count = counting.get_count(run, models.Measurement, None, blocking=False)
    assert count is None

    # Blocking call should populate cache
    count = counting.get_count(run, models.Measurement, None, blocking=True)
    assert count is not None

    # Now cache is hot
    count = counting.get_count(run, models.Measurement, None, blocking=False)
    assert count is not None


def test_clear_cache(run):  # noqa
    """Tests that clearing the cache works"""
    run = models.Run.query.get(1)

    # Cold cache
    count = counting.get_count(run, models.Measurement, None, blocking=False)
    assert count is None

    # Blocking call should populate cache
    count = counting.get_count(run, models.Measurement, None, blocking=True)
    assert count is not None

    # Now cache is hot
    count = counting.get_count(run, models.Measurement, None, blocking=False)
    assert count is not None

    # Clear the cache
    counting.delete_cached(models.Run, 1, None)

    # Check that cache is cold again
    count = counting.get_count(run, models.Measurement, None, blocking=False)
    assert count is None


def test_run_measurement_count(measurement):
    """Tests that we can count the number of measurements in a run"""
    run = models.Run.query.get(1)  # noqa
    untrusted_count = counting.get_count(run, models.Measurement, None, blocking=True)
    trusted_count = models.Measurement.query.join(models.Run).filter(models.Run.id == run.id).count()
    assert untrusted_count == trusted_count


def test_run_wafer_count(measurement):
    """Tests that we can count the number of wafers associated with a run"""
    run = models.Run.query.get(1)  # noqa
    untrusted_count = counting.get_count(run, models.Wafer, None, blocking=True)
    trusted_count = (
        models.Wafer.query.join(models.Wafer.dies)
        .join(models.Die.measurements)
        .join(models.Measurement.run)
        .filter(models.Run.id == run.id)
        .distinct()
        .count()
    )
    assert trusted_count == untrusted_count


def test_run_die_count(measurement):
    """Tests that we can count the number of dies associated with a run"""
    run = models.Run.query.get(1)  # noqa
    untrusted_count = counting.get_count(run, models.Die, None, blocking=True)
    trusted_count = (
        models.Die.query.join(models.Die.measurements).join(models.Measurement.run).filter(models.Run.id == run.id).distinct().count()
    )
    assert trusted_count == untrusted_count
