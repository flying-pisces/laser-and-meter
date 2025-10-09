import re
import pandas as pd
import numpy as np


def apply_overall_ranking(overall_fom, df_processed, df_rank, device_infos):
    ranking_key, ranking_direction = _get_ranking_key_and_direction(device_infos)

    fom_name = None

    if ranking_key is not None and overall_fom is None:
        df_rank = _apply_basic_overall_ranking(df_processed, df_rank, ranking_key, ranking_direction)
    elif overall_fom:
        fom_name, df_rank = _apply_fom_based_ranking(overall_fom, df_rank, device_infos)
    else:
        print("No device with priority==1 or no overall_fom setting found for overall ranking.")

    return fom_name, df_rank


def _get_ranking_key_and_direction(device_infos):
    """Extract ranking key and sort direction from the device with priority == 1."""
    for device_info in device_infos:
        if device_info.get("priority") == 1:
            device_names = [device_info["name"]] if isinstance(device_info["name"], str) else device_info["name"]
            for device_name in device_names:
                if device_info["analysis_type"] == "circuit" and "parameter_select" in device_info:
                    key = f"{device_name}_{device_info['parameter_select']['circuit_key']}"
                else:
                    key = f"{device_name}_{device_info['value']}"
                direction = device_info["sort_direction"] == "minimize"
                return key, direction
    return None, True


def _apply_basic_overall_ranking(df_processed, df_rank, ranking_key, ranking_direction):
    """Apply ranking based on bin priority and a primary ranking key."""
    df_processed["unique_id"] = df_processed.index
    df_sorted = df_processed.sort_values(by=["bin_priority", ranking_key], ascending=[True, ranking_direction]).reset_index(drop=True)
    df_sorted["ranking_overall"] = df_sorted.index + 1
    df_rank = df_rank.merge(df_sorted[["unique_id", "ranking_overall"]], left_on=df_rank.index, right_on="unique_id", how="left")
    df_rank.drop(columns=["unique_id"], inplace=True)
    return df_rank


def _apply_fom_based_ranking(overall_fom, df_rank, device_infos):
    """Apply ranking based on a user-defined overall Figure of Merit (FoM)."""
    fom_series = _apply_function_str(overall_fom["function"], df_rank, device_infos)

    rank_binA = fom_series[df_rank["bin_priority"] == 1].rank(method="dense")
    rank_binB = fom_series[df_rank["bin_priority"] == 2].rank(method="dense")

    ranked_series = pd.Series(np.nan, index=df_rank.index)
    ranked_series.loc[df_rank["bin_priority"] == 1] = rank_binA

    offset = rank_binA.max() if not rank_binA.empty else 0
    ranked_series.loc[df_rank["bin_priority"] == 2] = rank_binB + offset
    ranked_series = ranked_series.astype("Int64")

    fom_name = overall_fom.get("name", "overall_fom")
    df_rank[fom_name] = fom_series
    df_rank["ranking_overall"] = ranked_series

    return fom_name, df_rank


def _parse_id_expression(id_expr: str, max_len: int) -> list[int]:
    """
    Parse the ID expression and return a list of IDs.

    Args:
        id_expr : The ID expression (e.g., "0:2", "3", "0:").
        max_len : Maximum length for the range, typically len(device_infos).

    Returns:
        list: A list of IDs parsed from the expression.

    Raises:
        ValueError: If the expression is invalid or out of bounds.
    """
    if ":" in id_expr:
        parts = id_expr.split(":")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if len(parts) > 1 and parts[1] else max_len

        if not (0 <= start < max_len) or not (0 <= end <= max_len) or start >= end:
            raise ValueError(f"Invalid range: {id_expr}. Must be within 0 and {max_len - 1}.")
        return list(range(start, end))

    id = int(id_expr)
    if not (0 <= id < max_len):
        raise ValueError(f"Invalid ID: {id}. Must be between 0 and {max_len - 1}.")
    return [id]


def _extract_columns_by_id(wafer_df: pd.DataFrame, device_infos: list[dict], id_expr: str) -> pd.DataFrame | pd.Series:
    """
    Extract specific columns from a DataFrame based on device information
    and an ID expression.
    """
    ids = _parse_id_expression(id_expr, len(device_infos))
    df_keys = [f"{device_infos[i]['name']}_{device_infos[i]['value']}" for i in ids]
    try:
        return wafer_df[df_keys[0]] if len(df_keys) == 1 else wafer_df[df_keys]
    except KeyError as e:
        missing_keys = [key for key in df_keys if key not in wafer_df.columns]
        raise ValueError(
            f"KeyError encountered: {e}. Missing columns for ID(s) "
            f"'{id_expr}': {missing_keys}. Available columns are: "
            f"{list(wafer_df.columns)}."
        )


def _apply_function_str(function_str: str, wafer_df: pd.DataFrame, device_infos: list[dict]) -> pd.Series:
    """
    Replace `a[id]` or `a[start:end]` in the function string with calls to
    `extract_columns_by_id` that return a Series or DataFrame.
    """

    def replace_with_function_call(match):
        id_expr = match.group(1)
        return f"extract_columns_by_id(wafer_df, device_infos, '{id_expr}')"

    result = re.sub(r"a\[(\d*:\d*|\d+)\]", replace_with_function_call, function_str)

    # Create a dictionary to serve as the execution namespace
    namespace = {"np": np, "pd": pd, "extract_columns_by_id": _extract_columns_by_id, "wafer_df": wafer_df, "device_infos": device_infos}

    # Execute the code string within the namespace dictionary
    exec(result, namespace)

    return namespace["fom"]
