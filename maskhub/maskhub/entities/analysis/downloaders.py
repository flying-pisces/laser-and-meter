import io
import pandas as pd
from datetime import date
from flask import send_file
from numpy import nan
from maskhub import models
from maskhub.analysis_functions.measurement import analyze_Tc
from sqlalchemy import bindparam, text
from typing import List, Optional
import zipfile
import ast
import json
import numpy as np
from collections.abc import Mapping, Sequence

# ------------------------
# helpers
# ------------------------


def _is_listlike(x):
    return isinstance(x, (list, tuple, np.ndarray, pd.Series))


def _len_safe(x):
    try:
        return len(x)
    except Exception:
        return None


def _normalize_df_cell(obj):
    """
    Turn a df cell into a list of row dicts.
    - dict of lists -> zip into rows by index (broadcast scalars).
    - list of dicts -> records.
    - DataFrame -> records.
    - dict of scalars -> single row.
    """
    if obj is None or (isinstance(obj, float) and pd.isna(obj)):
        return [{}]

    if isinstance(obj, pd.DataFrame):
        recs = obj.to_dict("records")
        return recs if recs else [{}]

    if isinstance(obj, Mapping):
        d = dict(obj)
        listlike_keys = [k for k, v in d.items() if _is_listlike(v)]
        if not listlike_keys:
            return [d]
        L = max((_len_safe(d[k]) or 0) for k in listlike_keys) or 1
        rows = []
        for i in range(L):
            r = {}
            for k, v in d.items():
                if _is_listlike(v):
                    r[k] = v[i] if (_len_safe(v) or 0) > i else np.nan
                else:
                    r[k] = v
            rows.append(r)
        return rows

    if isinstance(obj, Sequence) and not isinstance(obj, (str, bytes)):
        if len(obj) == 0:
            return [{}]
        if all(isinstance(x, Mapping) for x in obj):
            return [dict(x) for x in obj]
        return [{"value": list(obj)}]

    return [{"value": obj}]


def _norm_name(s: str) -> str:
    return s.lower().replace(" ", "_")


def _find_counts_col(row: pd.Series) -> str | None:
    # Accept either "Counts By Photon Number" or "counts_by_photon_number"
    wanted = "counts_by_photon_number"
    norm_map = {_norm_name(c): c for c in row.index}
    return norm_map.get(wanted, None)


def _expand_detector_row(
    row: pd.Series,
    df_cols: set[str] | None,
    keep_original_list_cols: bool = False,
    expand_counts_itself: bool = True,
    add_counts_N: bool = True,
) -> pd.Series:
    """
    Expand only columns that came from `df` (df_cols).
    """
    out = row.copy()

    # figure N from counts (counts can be anywhere; we use it only for N)
    counts_col = _find_counts_col(out)
    counts = out[counts_col] if (counts_col and counts_col in out.index) else None
    if not _is_listlike(counts):
        return out
    N = _len_safe(counts)
    if not isinstance(N, int) or N <= 0:
        return out

    # which columns are eligible to expand? only those from df_cols
    df_cols = set(df_cols or [])
    # we never try to expand this metadata column
    df_cols.discard("_df_cols")

    new_vals = {}
    cols_to_drop = []

    for col, val in out.items():
        if col == "analysis_function_name":
            continue
        if df_cols and col not in df_cols:
            continue  # skip columns that did not come from df

        if _is_listlike(val):
            L = _len_safe(val)
            if L == N:
                # for counts itself, only expand if allowed
                if col == counts_col and not expand_counts_itself:
                    continue
                for i in range(N):
                    new_vals[f"{col}_{i}ph"] = val[i]
                if not keep_original_list_cols:
                    cols_to_drop.append(col)

            elif L == N - 1:
                for i in range(N - 1):
                    new_vals[f"{col}_{i}{i + 1}"] = val[i]
                if not keep_original_list_cols:
                    cols_to_drop.append(col)
            # else: leave as-is

    # apply
    for k, v in new_vals.items():
        out[k] = v
    if not keep_original_list_cols:
        for c in cols_to_drop:
            if c in out.index:
                out = out.drop(labels=[c])

    if add_counts_N:
        out[f"{counts_col}_N"] = N

    return out


# ---------- main ----------
def expand_df_base_two_stage_detector(
    df_base: pd.DataFrame,
    df_col: str = "df",
    keep_original_list_cols: bool = False,
    expand_counts_itself: bool = True,
    add_counts_N: bool = True,
    drop_df_cols_tag: bool = True,
) -> pd.DataFrame:
    """
    Stage A: Duplicate each base row by normalizing `df`. Also tag which keys came from `df` via `_df_cols`.
    Stage B: For rows where analysis_function_name == 'detector_timetraces', expand ONLY those df-derived columns.
             (Counts column is used to get N; if it is df-derived and `expand_counts_itself` is True, it is expanded too.)
    """
    base_cols = [c for c in df_base.columns if c != df_col]

    # Stage A
    recs = []
    for _, base_row in df_base.iterrows():
        inner_rows = _normalize_df_cell(base_row.get(df_col))
        for inner in inner_rows:
            merged = {c: base_row[c] for c in base_cols}
            if isinstance(inner, Mapping):
                merged.update(inner)
                merged["_df_cols"] = sorted(list(inner.keys()))
            else:
                merged["value"] = inner
                merged["_df_cols"] = ["value"]
            recs.append(merged)

    if not recs:
        return pd.DataFrame(columns=base_cols)

    out = pd.DataFrame.from_records(recs)

    # Stage B: detector-only expansion, restricted to df columns
    is_det = (
        (out.get("analysis_function_name") == "detector_timetraces")
        if "analysis_function_name" in out.columns
        else pd.Series(False, index=out.index)
    )

    if is_det.any():
        expanded = []
        for idx, row in out.iterrows():
            if is_det.loc[idx]:
                df_cols = set(row.get("_df_cols", []))
                expanded.append(
                    _expand_detector_row(
                        row,
                        df_cols=df_cols,
                        keep_original_list_cols=keep_original_list_cols,
                        expand_counts_itself=expand_counts_itself,
                        add_counts_N=add_counts_N,
                    )
                )
            else:
                expanded.append(row)
        out = pd.DataFrame(expanded)

    if drop_df_cols_tag and "_df_cols" in out.columns:
        out = out.drop(columns=["_df_cols"])

    # order: base first
    ordered = [c for c in base_cols if c in out.columns]
    others = [c for c in out.columns if c not in ordered]
    return out[ordered + others]


def normalize_to_dict(val):
    """Ensure val is returned as a dict if possible."""
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        s = val.strip()
        try:
            # Try safe Python literal eval first (handles "{'x': 1}")
            return ast.literal_eval(s)
        except (ValueError, SyntaxError):
            pass
        try:
            # Try JSON load (handles '{"x": 1}')
            return json.loads(s)
        except json.JSONDecodeError:
            pass
    return {}  # fallback if nothing works


def flatten_data_to_dict(df: pd.DataFrame, cols_to_flatten: list[str]) -> pd.DataFrame:
    # add "cell_input_parameters" as a default
    # breakpoint()
    cols_to_flatten += ["cell_input_parameters"]

    flattened_data = []

    for _, row in df.iterrows():
        flat_dict = row.to_dict()

        for flatten_key in cols_to_flatten:
            nested_dict = normalize_to_dict(row.get(flatten_key, {}))

            if isinstance(nested_dict, dict):
                for key, value in nested_dict.items():
                    if isinstance(value, list):
                        if len(value) == 1:
                            if isinstance(value[0], dict):
                                flat_dict[key] = value[0] if value[0] else nan
                            else:
                                flat_dict[key] = str(value[0])
                        else:
                            flat_dict[key] = str(value)
                    else:
                        flat_dict[key] = value

        if row.get("analysis_function_name") == analyze_Tc.__name__:
            analysis_output = row.get("analysis_output", {})
            if isinstance(analysis_output, dict):
                for key1, val1 in analysis_output.items():
                    if isinstance(val1, dict) and "ramp_status" in val1.keys():
                        index = val1["ramp_status"].index("cooldown")
                        for key2, val2 in val1.items():
                            column_name = f"{key1}_{key2}"
                            flat_dict[column_name] = val2[index]
                    else:
                        flat_dict[key1] = val1

        flattened_data.append(flat_dict)

    return flattened_data


def flatten_data(df: pd.DataFrame, cols_to_flatten: list[str]) -> pd.DataFrame:
    flattened_dicts = flatten_data_to_dict(df, cols_to_flatten)
    flattened_df = pd.DataFrame(flattened_dicts)

    if "die" not in flattened_df and {"die_x", "die_y"}.issubset(flattened_df.columns):
        flattened_df["die"] = list(zip(flattened_df["die_x"], flattened_df["die_y"]))

    return flattened_df


def expand_rsq_da2_analysis_meta(df):
    """
    Expands the 'analysis_meta' column in the DataFrame by extracting relevant fields and creating additional rows.
    Args:
        df (pd.DataFrame): DataFrame containing the 'analysis_meta' column with the dictionary structure.

    Returns:
        pd.DataFrame: Expanded DataFrame with additional rows and columns.
    """
    expanded_rows = []
    for _, row in df.iterrows():
        meta = row["analysis_meta"]
        if "df_da2_wel" in meta:
            df_da2_wel = meta["df_da2_wel"]
            count_values = df_da2_wel["Count"]
            w_el_um_values = df_da2_wel["w_el_um"]
            w_el_err_um_values = df_da2_wel["w_el_err_um"]
            width_detector_values = df_da2_wel["width_detector_um"]
            r_sq_values = df_da2_wel["r_sq_for_width_Ohm"]
            r_sq_err_values = df_da2_wel["r_sq_err_for_width_Ohm"]
            for i in range(len(count_values)):
                expanded_rows.append(
                    {
                        **row.to_dict(),  # Copy original row data
                        "Count": count_values[i],
                        "w_el_um": w_el_um_values[i],
                        "w_el_err_um": w_el_err_um_values[i],
                        "width_detector_um": width_detector_values[i],
                        "r_sq_for_width_Ohm": r_sq_values[i],
                        "r_sq_err_for_width_Ohm": r_sq_err_values[i],
                    }
                )
    # Create a new DataFrame with the expanded rows
    expanded_df = pd.DataFrame(expanded_rows)
    return expanded_df


def mark_latest_measurements(
    df: pd.DataFrame,
    latest_only: bool = True,
    id_cols=("wafer_name", "die", "device_name"),
    measurement_col: str = "measurement_id",
    flag_col: str = "is_latest_measurement",
) -> pd.DataFrame:
    """
    For each unique (wafer_id, die_id, device_id) group, mark rows where
    measurement_id is the largest within the group as True in `is_latest_measurement`.
    Optionally return only those latest rows.

    - Ties at the max are all marked True.
    - Rows with NaN in measurement_id will be marked False.
    - Uses dropna=False so groups with NaNs in id columns are handled consistently.

    Parameters
    ----------
    df : pd.DataFrame
    latest_only : bool
        If True, returns only rows where `is_latest_measurement` is True.
    id_cols : tuple[str, ...]
        Columns that define a device instance.
    measurement_col : str
        Column holding the measurement index/id (must be comparable).
    flag_col : str
        Name of the boolean flag column to create.

    Returns
    -------
    pd.DataFrame
        Copy of `df` with a new boolean column `flag_col`. If latest_only is True,
        only the flagged rows are returned.
    """
    result = df.copy()

    # Max per device group; dropna=False ensures NaN keys are grouped (pandas >=1.1)
    max_per_group = result.groupby(list(id_cols), dropna=False)[measurement_col].transform("max")

    result[flag_col] = result[measurement_col].eq(max_per_group)

    if latest_only:
        result = result[result[flag_col]].copy()

    return result


# ------------------------
# main downloader functions
# ------------------------


def _get_da1(mask_ids: List[int], validation_lot_ids: List[int], run_ids: List[int], measurement_ids: List[int], function_names: List[str]):
    base = """
    SELECT DISTINCT
            mask.name AS mask_name,
            validation_lot.name AS validation_lot_name,
            validation_lot.id AS validation_lot_id,
            wafer.name AS wafer_name,
            wafer.meta AS wafer_meta,
            die.x AS die_x,
            die.y AS die_y,
            device_group.name AS device_group_name,
            cell.name AS device_name,
            cell.meta AS cell_meta,
            cell.meta->>'input_parameters' AS cell_input_parameters,
            test_station.name AS test_station_name,
            (measurement.test_meta->'test_run'->>'temperature_k')::FLOAT AS measurement_temperature_K,
            (measurement.test_meta->'test_station_metadata'->>'temperature_user1_k')::FLOAT AS measurement_temperature_user1_K,
            run.id AS run_id,
            measurement.id AS measurement_id,
            measurement.type AS measurement_type,
            measurement.is_bad AS measurement_is_bad,
            measurement.meta AS measurement_meta,
            analysis.id AS analysis_id,
            analysis.timestamp AS analysis_timestamp,
            analysis.is_bad AS analysis_is_bad,
            analysis.meta AS analysis_meta,
            analysis.output AS analysis_output,
            analysis.function_name AS analysis_function_name,
            analysis.parameters AS analysis_parameters,
            analysis.is_latest AS analysis_is_latest,
            measurement.test_meta AS measurement_test_meta
    FROM analysis
    JOIN measurement ON measurement.id = analysis.measurement_id
    JOIN die ON die.id = measurement.die_id
    JOIN wafer ON wafer.id = die.wafer_id
    JOIN device ON measurement.device_id = device.id
    JOIN cell ON device.cell_id = cell.id
    JOIN mask ON cell.mask_id = mask.id
    LEFT JOIN validation_lot ON validation_lot.name = wafer.validation_lot_name
    JOIN device_device_group_association ddga ON ddga.device_id = device.id
    JOIN device_group ON device_group.id = ddga.device_group_id
    JOIN run ON run.id = measurement.run_id
    LEFT JOIN test_station ON test_station.id = measurement.teststation_id
    WHERE analysis.is_latest = TRUE
      AND analysis.function_name IN :function_names
      AND analysis.measurement_id IS NOT NULL
    """

    if measurement_ids:
        pred = "AND measurement.id IN :measurement_ids"
        params = {"measurement_ids": measurement_ids, "function_names": function_names}
        field_name = "measurement_ids"
    elif run_ids:
        pred = "AND run.id IN :run_ids"
        params = {"run_ids": run_ids, "function_names": function_names}
        field_name = "run_ids"
    elif validation_lot_ids:
        pred = "AND validation_lot.id IN :validation_lot_ids"
        params = {"validation_lot_ids": validation_lot_ids, "function_names": function_names}
        field_name = "validation_lot_ids"
    else:  # mask_ids
        pred = "AND mask.id IN :mask_ids"
        params = {"mask_ids": mask_ids, "function_names": function_names}
        field_name = "mask_ids"

    sql = text(base + "\n" + pred).bindparams(
        bindparam(field_name, expanding=True),
        bindparam("function_names", expanding=True),
    )
    with models.db.engine.connect() as conn:
        return pd.read_sql(sql, conn, params=params)


def _get_da2_for_mask_id(mask_ids: List[int], function_names: List[str]) -> pd.DataFrame:
    sql_query = text("""
        SELECT DISTINCT
            analysis.id AS analysis_id,
            analysis.timestamp AS analysis_timestamp,
            analysis.is_bad AS analysis_is_bad,
            analysis.meta AS analysis_meta,
            analysis.output AS analysis_output,
            analysis.function_name AS analysis_function_name,
            analysis.parameters AS analysis_parameters,
            analysis.is_latest AS analysis_is_latest,
            analysis.dataset_id AS dataset_id,
            die.x AS die_x,
            die.y AS die_y,
            wafer.name AS wafer_name,
            wafer.meta AS wafer_meta
        FROM analysis
        INNER JOIN die
            ON die.id = analysis.die_id
        INNER JOIN wafer
            ON wafer.id = die.wafer_id
        INNER JOIN data_set
            ON data_set.id = (analysis.parameters->>'dataset_id')::INT
        INNER JOIN study
            ON study.id = data_set.study_id
        INNER JOIN mask
            ON mask.id = study.mask_id
        WHERE mask.id IN :mask_ids
          AND analysis.is_latest = TRUE
          AND analysis.function_name IN :function_names
    """).bindparams(
        bindparam("mask_ids", expanding=True),
        bindparam("function_names", expanding=True),
    )

    with models.db.engine.connect() as conn:
        df = pd.read_sql(
            sql_query,
            conn,
            params={"mask_ids": tuple(mask_ids), "function_names": tuple(function_names)},
        )

    return df


def maaf_downloader(
    mask_ids: Optional[List[int]] = None,
    validation_lot_ids: Optional[List[int]] = None,
    function_names: List[str] = None,
    cols_to_flatten: Optional[List[str]] = None,
    run_ids: Optional[List[int]] = None,
    measurement_ids: Optional[List[int]] = None,
    return_latest_measurement: bool = True,
    expand_df: bool = False,
):
    """
    If run_ids is provided and non-empty, fetch by runs.
    Otherwise, fetch by mask_ids.
    Exactly one of run_ids or mask_ids should be provided.
    """
    df_da1 = _get_da1(
        mask_ids=mask_ids,
        validation_lot_ids=validation_lot_ids,
        run_ids=run_ids,
        measurement_ids=measurement_ids,
        function_names=function_names,
    )

    df_da1["die"] = list(zip(df_da1["die_x"], df_da1["die_y"]))

    df_da1 = mark_latest_measurements(df_da1, latest_only=return_latest_measurement)

    df_da1 = flatten_data(df_da1, cols_to_flatten)

    if expand_df:
        df_da1 = expand_df_base_two_stage_detector(df_da1)

    output = io.StringIO()
    df_da1.to_csv(output, index=False)
    output.seek(0)
    buffer = io.BytesIO(output.getvalue().encode("utf-8"))

    today_str = date.today().strftime("%Y_%m_%d")
    filename = f"maaf_downloaded_{today_str}.csv"

    return send_file(buffer, as_attachment=True, download_name=filename, mimetype="text/csv")


def maaf_da2_downloader(
    mask_ids: List[int],
    function_names: List[str],
    cols_to_flatten: List[str],
):
    """
    Fetch DA2 analyses (default iv_rsq_da2), add die tuples, flatten,
    and return a ZIP containing flattened.csv and (if applicable) expanded.csv.
    """

    df_da2 = _get_da2_for_mask_id(mask_ids, function_names)
    df_da2["die"] = list(zip(df_da2["die_x"], df_da2["die_y"]))

    flattened_df = flatten_data(df_da2, cols_to_flatten)

    # Optionally compute expanded_df when relevant
    expanded_df = None
    if "iv_rsq_da2" in function_names:
        expanded_df = expand_rsq_da2_analysis_meta(flattened_df)

    if expanded_df is None:
        output = io.StringIO()
        flattened_df.to_csv(output, index=False)
        output.seek(0)
        buffer = io.BytesIO(output.getvalue().encode("utf-8"))

        today_str = date.today().strftime("%Y_%m_%d")
        filename = f"maaf_da2_downloaded_{today_str}.csv"

        return send_file(buffer, as_attachment=True, download_name=filename, mimetype="text/csv")
    else:
        # Build ZIP in-memory
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            flat_csv = flattened_df.to_csv(index=False).encode("utf-8")
            zf.writestr("da2_foms.csv", flat_csv)
            if expanded_df is not None:
                exp_csv = expanded_df.to_csv(index=False).encode("utf-8")
                zf.writestr("electric_widths.csv", exp_csv)

        zip_buf.seek(0)

        today_str = date.today().strftime("%Y_%m_%d")
        filename = f"maaf_da2_{today_str}.zip"

        return send_file(
            zip_buf,
            as_attachment=True,
            download_name=filename,
            mimetype="application/zip",
        )
