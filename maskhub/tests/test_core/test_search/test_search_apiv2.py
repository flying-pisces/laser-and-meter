from maskhub import models
from maskhub.core.api.v2 import search


def _normalize(text):
    return " ".join(text.split())


def _get_search_engine(app_context, model):
    engine = search.Search(app=app_context, model=model)
    engine.top = None
    engine.columns = [model]
    return engine


def test_search_runs(app, database):
    engine = _get_search_engine(app, models.Run)

    args = {}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT run.id AS run_id
    FROM run
    ORDER BY run.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"name": "BMENT06000_C1LT_49_xgzZqT_h5"}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT run.id AS run_id
    FROM run
    WHERE run.name = CAST(? AS VARCHAR(256))
    ORDER BY run.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"measurement_meta[mask_id]": 895}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT DISTINCT run.id AS run_id
    FROM run, measurement
    WHERE measurement.meta = CAST(? AS JSON)
    AND measurement.run_id = run.id
    ORDER BY run.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"measurement_device_id": 195414244}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT DISTINCT run.id AS run_id
    FROM run, measurement
    WHERE measurement.device_id = CAST(? AS INTEGER)
    AND measurement.run_id = run.id
    ORDER BY run.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)


def test_search_measurements(app, database):
    engine = _get_search_engine(app, models.Measurement)

    args = {}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"cell_name": "DC123_S234_CL_L5_TEG1"}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement, cell, device
    WHERE cell.name = CAST(? AS VARCHAR(256))
    AND measurement.device_id = device.id
    AND device.cell_id = cell.id
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"device": "194438482", "die_x": 0, "die_y": -1}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement, device, die
    WHERE device.id = ?
    AND measurement.device_id = device.id
    AND die.x = CAST(? AS INTEGER) AND measurement.die_id = die.id
    AND die.y = CAST(? AS INTEGER) AND measurement.die_id = die.id
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"measurement_type": "Spectrum", "die": 6359}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement, die
    WHERE measurement.type = CAST(? AS VARCHAR(256))
    AND die.id = ?
    AND measurement.die_id = die.id
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"die_name": ["Die_-1_-2", "Die_0_0"]}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement, die
    WHERE die.name IN (__[POSTCOMPILE_name_1])
    AND measurement.die_id = die.id
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"cell_meta[device_group_id]": "SMSS_PL_CB"}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement, cell, device
    WHERE cell.meta = CAST(? AS JSON)
    AND measurement.device_id = device.id
    AND device.cell_id = cell.id
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)

    args = {"test_meta[('test_run', 'test_method')]": "Spectrum_1xN"}
    query, args, unmatched_args = engine.query(args, None, True)
    query_sql = f"{query}"
    expected_sql = """
    SELECT measurement.id AS measurement_id
    FROM measurement
    WHERE measurement.test_meta = CAST(? AS JSON)
    ORDER BY measurement.id DESC
    """
    assert _normalize(query_sql) == _normalize(expected_sql)
