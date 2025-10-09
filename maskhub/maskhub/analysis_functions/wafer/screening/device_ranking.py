def apply_device_ranking(device_infos, df_processed, df_rank, device_ranking_mask):
    for device_info in device_infos:
        if device_info.get("sort_direction") is None:
            continue

        device_names = _normalize_device_names(device_info["name"])

        for device_name in device_names:
            df_key = _construct_df_key(device_info, device_name)
            rank_col_name = f"ranking_{df_key}"
            is_ascending = device_info["sort_direction"] == "minimize"

            ranked_series = _compute_ranked_series(
                df_processed, df_key, device_ranking_mask, is_ascending
            )

            _insert_ranking_column(df_rank, df_key, rank_col_name, ranked_series)


def _normalize_device_names(name_field):
    """Ensure device names are returned as a list."""
    return [name_field] if isinstance(name_field, str) else name_field


def _construct_df_key(device_info, device_name):
    """Construct the key used to index df_processed and df_rank."""
    if device_info["analysis_type"] == "circuit":
        if "parameter_select" in device_info:
            suffix = device_info["parameter_select"]["circuit_key"]
        else:
            suffix = device_info["value"]
    else:
        suffix = device_info["value"]
    return f"{device_name}_{suffix}"


def _compute_ranked_series(df, df_key, mask, ascending):
    """Apply mask and compute ranked series."""
    masked_values = df[df_key].where(mask)
    return masked_values.rank(ascending=ascending, method="min", na_option="keep")


def _insert_ranking_column(df_rank, df_key, rank_col_name, ranked_series):
    """Insert ranked series into df_rank next to its corresponding column."""
    insert_position = df_rank.columns.get_loc(df_key) + 1
    df_rank.insert(loc=insert_position, column=rank_col_name, value=ranked_series)
