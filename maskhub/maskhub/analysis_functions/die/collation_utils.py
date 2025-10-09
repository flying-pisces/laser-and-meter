import inspect
import json
import pickle
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import List

import pandas as pd
import requests
from PIL import Image
from tqdm.auto import tqdm
from tqdm.contrib.concurrent import thread_map

from maskhub import models
from maskhub.analysis_functions.measurement import (
    FUNCTION_LOOKUP,
    MEASUREMENT_TYPE_MAP,
)

MASKHUB_URL = "https://maskhub.psiquantum.com/api/v2/"


PREFIX_MAP = {
    "PNRD Flood - PNRD IV": "iv",
    "PNRD Time Trace": "tt",
    "PNRD Flood - PNRD Atten": "atten",
    "PNRD Flood - PNRD PCR": "pcr",
    "PNRD Flood - PNRD thresh": "thresh",
    "SNSPD Flood-Count Rate": "atten",
    "SNSPD Flood": "pcr",
    "SNSPD Flood-SNSPD IV": "iv",
    "Snspd Time Trace": "tt",
}


def get_measurement_set_from_meas_id(measurement_id):
    """Find set of measurements with same start_time."""
    measurement = models.Measurement.query.get(measurement_id)
    meas_start_time = measurement.test_meta["test_run"]["start_time"]
    start_time = datetime.fromisoformat(meas_start_time) - timedelta(days=1)
    end_time = datetime.fromisoformat(meas_start_time) + timedelta(days=30)
    query = models.Measurement.query.filter(models.Measurement.timestamp.between(start_time, end_time)).filter(
        models.Measurement.test_meta["test_run"]["start_time"].astext == measurement.test_meta["test_run"]["start_time"]
    )
    return query.all()


def get_measurement_sets(run_ids: List[int]):
    """Gets all measurements from a list of runs and groups them by start_time."""
    measurement_sets = []
    for run_id in run_ids:
        run = models.Run.query.get(run_id)
        measurements = pd.DataFrame([{"meas": meas, "timestamp": meas.test_meta["test_run"]["start_time"]} for meas in run.measurements])
        measurement_sets += measurements.groupby("timestamp").meas.apply(list).tolist()
    return measurement_sets


def _trigger_job(target_model, target_model_id, function_name, parameters):
    params = {"target_model": target_model, "function_name": function_name}
    data = {"parameters": json.dumps(parameters), "ids": str(target_model_id)}
    job_id = requests.post(f"{MASKHUB_URL}/analysis/batch", params=params, data=data)
    return job_id


def trigger_analysis(
    measurements: List[models.Measurement],
    fn_analysis_func_and_params=lambda meas: (MEASUREMENT_TYPE_MAP[meas.type][0], {}),
):
    """Trigger (remote) analysis of measurements, allowing for custom params for each analysis name."""
    fn_and_params = [fn_analysis_func_and_params(meas) for meas in measurements]
    results = list(
        thread_map(
            partial(_trigger_job, "measurement"),
            [meas.id for meas in measurements],
            (fn for fn, params in fn_and_params),
            (params for fn, params in fn_and_params),
            total=len(measurements),
            max_workers=10,
        )
    )
    triggered_jobs = [res for res in results if res is not None]
    return triggered_jobs


def analyze_locally(measurement_id, save_path=None, func_name=None, params={}):
    """Analyze the measurement locally and store a pickled result at the path."""
    measurement = models.Measurement.query.get(measurement_id)
    if func_name is None:
        func_name = MEASUREMENT_TYPE_MAP[measurement.type][0]
    func = FUNCTION_LOOKUP[func_name]
    default_params = {k: v.default for k, v in inspect.signature(func).parameters.items() if v.default is not inspect.Parameter.empty}
    params = {
        "measurement_id": measurement_id,
        **default_params,
        **params,
    }
    analysis = func(**params)
    res = {
        "measurement_id": measurement_id,
        "measurement_type": measurement.type,
        "measurement_is_bad": measurement.is_bad,
        "function": func_name,
        "output": analysis.output,
        "meta": analysis.meta,
        "plots": {
            "Summary": Image.open(analysis.summary_plot),
            **{name: Image.open(plot) for name, plot in analysis.supplementary_plots.items()},
        },
        "parameters": params,
    }
    if save_path is None:
        return res
    else:
        with open(Path(save_path) / f"{measurement_id}.pk", "wb") as f:
            pickle.dump(res, f)


def run_local_analyses(
    app,
    path,
    measurement_ids,
    fn_analysis_func_and_params=lambda meas: (MEASUREMENT_TYPE_MAP[meas.type][0], {}),
):
    """Analyzes a list of measurement ids locally."""
    path = Path(path) / "analysis_db"
    path.mkdir(parents=True, exist_ok=True)

    exceptions = []

    def _run_and_save(mid, fn=None, params={}):
        try:
            with app.app_context():
                analyze_locally(mid, save_path=path, func_name=fn, params=params)
        except Exception as e:
            tqdm.write(f"Analysis failed for measurement id #{mid}: {str(e)}")
            exceptions.append((mid, e))

    measurements = [models.Measurement.query.get(meas_id) for meas_id in measurement_ids]
    fn_and_params = [fn_analysis_func_and_params(meas) for meas in measurements]
    results = list(
        thread_map(
            _run_and_save,
            [meas_id for meas_id in measurement_ids],
            (fn for fn, params in fn_and_params),
            (params for fn, params in fn_and_params),
            total=len(measurement_ids),
            max_workers=10,
        )
    )
    [res for res in results if res is not None]
    return exceptions


def get_local_analysis_df(path, measurement_ids):
    """Pulls analysis results dataframe from local database.  Equivalent to query run in collate_analyses for remote analyses."""
    path = Path(path) / "analysis_db"
    results = []
    for mid in tqdm(measurement_ids):
        try:
            with open(path / f"{mid}.pk", "rb") as f:
                res = pickle.load(f)
            results.append(res)
        except Exception as e:
            tqdm.write(f"Loading analysis for measurement {mid} failed: {str(e)}")
    df = (
        pd.DataFrame(results)
        .rename(
            columns={
                "measurement_is_bad": "is_bad",
                "function": "analysis_function",
                "parameters": "analysis_parameters",
                "output": "analysis_output",
                "meta": "analysis_meta",
            }
        )
        .drop(columns="plots")
    )
    df["analysis_id"] = [f"L{i}" for i in range(len(results))]
    return df


def collate_analyses(measurement_sets, locally_analyzed_measurement_ids=[], local_analysis_folder=""):
    """
    Pulls remote analysis results, combines with local analysis results, and collates all results into table with a row
    for each set of measurement ids.
    """
    df_meas_sets = pd.Series(measurement_sets).rename("measurement_id").explode().astype(int)

    query_ = (
        models.Measurement.query.join(models.measurement_analysis_association)
        .join(models.Analysis, models.measurement_analysis_association.c.analysis_id == models.Analysis.id)
        .filter(models.Measurement.id.in_(df_meas_sets))
        .with_entities(
            models.Measurement.id,
            models.Measurement.type,
            models.Measurement.is_bad,
            # models.Device.id,
            models.Analysis.id,
            models.Analysis.function_name,
            models.Analysis.parameters,
            models.Analysis.output,
            models.Analysis.meta,
        )
        .order_by(models.Measurement.id)
        .order_by(models.Analysis.timestamp)
    )

    # pull analysis outputs, analyze locally as necessary, and combine
    df_analyses = pd.DataFrame(
        query_.limit(3000000).all(),
        columns=[
            "measurement_id",
            "measurement_type",
            "is_bad",
            "analysis_id",
            "analysis_function",
            "analysis_parameters",
            "analysis_output",
            "analysis_meta",
        ],
    )
    if len(locally_analyzed_measurement_ids) > 0:
        df_analyses = df_analyses[~df_analyses.measurement_id.isin(locally_analyzed_measurement_ids)]
        df_analyses_local = get_local_analysis_df(local_analysis_folder, locally_analyzed_measurement_ids)
        df_analyses = pd.concat([df_analyses, df_analyses_local])

    # take latest analysis for each measurement, ignoring analyses of wrong type
    df_analyses = (
        df_analyses[df_analyses.analysis_function == df_analyses.measurement_type.apply(lambda row: MEASUREMENT_TYPE_MAP[row][0])]
        .groupby("measurement_id")
        .last()
        .drop(columns="analysis_function")
    )

    # generate mapping of measurement types to output columns
    output_cols = {
        meas_type: set().union(*type_group.analysis_output.apply(lambda d: set(d.keys())).values)
        for meas_type, type_group in df_analyses.groupby("measurement_type")
    }
    output_cols = {meas_type: {f"{PREFIX_MAP[meas_type]}_{key}" for key in cols} for meas_type, cols in output_cols.items()}

    dfs = [pd.Series(measurement_sets).rename("measurement_ids").reset_index().set_index("index")]
    for type_, df in df_analyses.groupby("measurement_type"):
        df = (
            pd.concat(
                [
                    df,
                    pd.DataFrame(df.analysis_parameters.tolist()).set_index(df.index).drop(columns="measurement_id"),
                    pd.DataFrame(df.analysis_output.tolist()).set_index(df.index),
                ],
                axis=1,
            )
            .drop(columns=["analysis_parameters", "analysis_output", "analysis_meta", "measurement_type"])
            .join(df_meas_sets.reset_index().set_index("measurement_id"))
            .assign(measurement_id=df.index)
            .add_prefix(f"{PREFIX_MAP[type_]}_")
            .join(pd.DataFrame(df["analysis_meta"].tolist()).set_index(df.index))
            .rename(columns={f"{PREFIX_MAP[type_]}_index": "index"})
            .set_index("index")
        )
        dfs.append(df)
    table = pd.concat(dfs, axis=1)
    table = table.loc[:, ~table.columns.duplicated()]  # .copy()
    return table, output_cols


def add_cell_metadata(table):
    """
    Input tabel must have column 'measurement_ids'.  The first meas id in the list in each row is used to pull metadata
    and add it to the table.
    """
    meas_ids = table.measurement_ids.apply(lambda row: row[0])
    table["meta_meas_id"] = meas_ids

    query = (
        models.Measurement.query.join(models.Device)
        .join(models.Cell)
        .filter(models.Measurement.id.in_(meas_ids))
        .with_entities(models.Measurement.id, models.Cell.meta)
    )

    metadata = pd.DataFrame(
        [
            {
                "meta_meas_id": meas_id,
                **{
                    key: val
                    for key, val in meta.items()
                    if key
                    in [
                        "UC_number",
                        "device_id",
                        "R_series_um",
                        "LRUC_R_UC_um",
                        "LRUC_repeats",
                        "LRUC_L_R_UC_nH",
                        "detector_width",
                        "Layout function",
                        "device_group_id",
                        "R_series_repeats",
                        "LRUC_R_UC_repeats",
                        "detector_length_sq",
                        "current_carry_width",
                        "length_sq",
                        "LRUC_R_UC_contact_overlap",
                    ]
                },
            }
            for meas_id, meta in query.all()
        ]
    )

    return table.set_index("meta_meas_id").combine_first(metadata.set_index("meta_meas_id")).reset_index().drop(columns="meta_meas_id")


def add_test_metadata(table):
    for prefix in ["pcr", "atten"]:
        if f"{prefix}_measurement_id" in table.columns:
            query = models.Measurement.query.filter(models.Measurement.id.in_(table[f"{prefix}_measurement_id"])).with_entities(
                models.Measurement.id,
                models.Measurement.test_meta["test_conditions"]["TestMethod"]["scope_trigger_level_V"],
                models.Measurement.test_meta["test_station_metadata"]["temperature_sample_k"],
            )

            metadata = pd.DataFrame(
                [
                    {
                        f"{prefix}_measurement_id": meas_id,
                        f"{prefix}_scope_trigger_level_V": trigger,
                        f"{prefix}_temp_K": temp,
                    }
                    for meas_id, trigger, temp in query.all()
                ]
            )

            table = table.set_index(f"{prefix}_measurement_id").combine_first(metadata.set_index(f"{prefix}_measurement_id")).reset_index()

    return table
