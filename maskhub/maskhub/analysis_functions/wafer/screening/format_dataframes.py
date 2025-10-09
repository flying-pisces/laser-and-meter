"""TBC"""

import io

import pandas as pd
import numpy as np
import requests

from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree

from maskhub.analysis_functions.wafer.screening.queries import (
    get_measurement_analysis_details,
    wafer_analysis_aggregation
)


def _interpolate_or_extrapolate(points, values, x, y):
    """TBC"""

    interpolator = LinearNDInterpolator(points, values)
    interpolated_value = interpolator(x, y)
    if np.isnan(interpolated_value):
        # If interpolation fails, attempt extrapolation
        tree = cKDTree(points)
        # Find closest two points for a rudimentary 'gradient'
        dists, idxs = tree.query((x, y), k=2)
        if dists[0] == 0:
            # Direct hit, return the corresponding value
            return values[idxs[0]]

        p1, p2 = points[idxs]
        v1, v2 = values[idxs]

        vector = p2 - p1
        vector_to_x = np.array([x, y]) - p1
        # Project vector_to_x onto vector (to estimate a simple gradient)
        t = np.dot(vector_to_x, vector) / np.dot(vector, vector)

        extrapolated_value = v1 + t * (v2 - v1)
        return extrapolated_value.tolist()
    else:
        return interpolated_value.tolist()


def _load_csv_as_dataframe(device_info):
    """TBC"""
    file_id = device_info["file_id"]
    url = f"https://maskhub.psiquantum.com/api/v2/attachments/{file_id}/file"
    response = requests.get(url)
    if response.status_code == 200:
        content = response.content
        df = pd.read_csv(io.BytesIO(content))
        # print(f"CSV file {file_name} loaded successfully into DataFrame")
        return df
    else:
        # print(
        #     f"Failed to download CSV file {file_id}. "
        #     f"HTTP Status Code: {response.status_code}"
        # )
        return None


def _wafer_position_scaled(
    row,
    device_x,
    device_y,
    die_length_x,
    die_length_y,
):
    """TBC"""
    x = row["die_x"] - 0.5 + float(device_x) / die_length_x
    y = row["die_y"] - 0.5 + float(device_y) / die_length_y
    return x, y


def format_dataframes(
    wafer_id,
    device_infos,
    run_ids
) -> tuple[
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame
]:
    """TBC"""

    dfs = []
    dfs_multidevices = {}
    # lookup of column names to get_measurement_analysis_details
    # only used in plotting
    dfs_has_data = {}

    # -------------------------------------------------------------------------
    # Fetching basic dataframe
    # -------------------------------------------------------------------------
    for device_info in device_infos:

        if "run_ids" in device_info:
            run_ids_f = device_info["run_ids"]
        else:
            run_ids_f = run_ids
        # ---------------------------------------------------------------------
        # Case 1:
        # pull data from maskhub, analysis_type default is the simpliest case
        # where data we pull is from die or measurement function default means
        # measurement/die level data pulling a single value per each die
        # ---------------------------------------------------------------------
        if (
            device_info["analysis_type"] == "default"
            and "parameter_select" not in device_info
        ):
            df = wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            name_str = (
                "device_name" if device_info["is_device_name"]
                else "device_group_name"
            )
            df_simple = df[["die_x", "die_y", name_str, device_info["value"]]]
            # remove duplicated results from analysis
            df_simple = df_simple.drop_duplicates(
                subset=[
                    col for col in df_simple.columns
                    if col != device_info["value"]
                ],
                keep="last"
            )
            # change the name to device_name + value name
            df_die = df_simple.pivot(
                index=["die_x", "die_y"],
                columns=name_str,
                values=device_info["value"]
            )
            # device info is single number since this is measurement level/
            # die level
            df_die.columns = [
                "%s_%s" % (col, device_info["value"]) for col in df_die.columns
            ]
            column_name = df_die.columns[0]
            dfs.append(df_die)

        # ---------------------------------------------------------------------
        # Case 2:
        # parameter select is used to set 1 value out of a list for each die,
        # by providing key value to filter by
        # ---------------------------------------------------------------------
        elif (
            device_info["analysis_type"] == "default"
            and "parameter_select" in device_info
        ):
            parameter_keys = list(device_info["parameter_select"].keys())
            df = wafer_analysis_aggregation(
                wafer_id,
                run_ids_f,
                device_info,
                parameter_keys=parameter_keys
            )
            name_str = (
                "device_name" if device_info["is_device_name"]
                else "device_group_name"
            )
            df_simple = df[
                ["die_x", "die_y", name_str, device_info["value"]]
                + parameter_keys
            ]

            # reshaping the dataframe for col_xy and value and the
            # parameter_select keys
            df_reshaped = (
                df_simple.apply(
                    lambda x: pd.Series(zip(
                        *[x[device_info["value"]]]
                        + [x[param] for param in parameter_keys]
                    )),
                    axis=1
                )
                .stack()
                .reset_index(level=1, drop=True)
                .apply(pd.Series)
            )
            df_reshaped.columns = [device_info["value"]] + parameter_keys
            df_reshaped = df_reshaped.join(
                df.drop([device_info["value"]] + parameter_keys, axis=1),
                how="left"
            )

            # Applying the filter to keep only rows where all key-value pairs
            # match
            for key, value in device_info["parameter_select"].items():
                if type(value) is float:
                    df_reshaped = df_reshaped[np.isclose(
                        df_reshaped[key].astype(float), value)]
                else:
                    df_reshaped = df_reshaped[df_reshaped[key] == value]

            # get a single value for die_x die_y and value combination
            df_IO = df_reshaped.drop(columns=parameter_keys)
            # remove duplicated device names
            if not device_info["is_device_name"]:
                df_IO = df_IO.drop(columns="device_name")

            df_IO = df_IO.drop_duplicates(
                subset=[
                    col for col in df_IO.columns
                    if (
                        col != device_info["value"]
                        and col != "device_group_name"
                    )
                ],
                keep="last"
            )
            # TODO: add a flag when having multiple measurements
            df_params = df_IO.pivot(
                index=["die_x", "die_y"],
                columns=name_str,
                values=[device_info["value"]]
            )

            df_params.columns = [
                f"{col[1]}_{col[0]}" for col in df_params.columns
            ]
            column_name = df_params.columns[0]
            df_params = df_params.reindex(sorted(df_params.columns), axis=1)
            df_params = df_params.sort_index(axis=1)
            dfs.append(df_params)

        # ---------------------------------------------------------------------
        # Case 3:
        # multi-devices when data queried includes many different devices
        # ultimately want 1 col to add to the main dataframe
        # keep dictionary for results for each device
        # ---------------------------------------------------------------------
        elif (
            device_info["analysis_type"] == "multi-devices"
            and "parameter_select" not in device_info
        ):
            df = wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            df_simple = df[
                [
                    "die_x",
                    "die_y",
                    "device_name",
                    "device_group_name",
                    device_info["value"]
                ]
            ]
            device_names = (
                [device_info["name"]] if type(device_info["name"]) is not list
                else device_info["name"]
            )
            df_devicegroup = {
                name: df_simple[df_simple["device_group_name"] == name]
                for name in device_names
            }
            # combine all the data into 2 col mean and std, added to the main
            # dataframe
            df = (
                df.groupby(["die_x", "die_y", "device_group_name"])
                .agg(
                    mean=(device_info["value"], "mean"),
                    std=(device_info["value"], "std"),
                )
                .reset_index()
            )
            df_reshaped = df.pivot(
                index=["die_x", "die_y"],
                columns="device_group_name",
                values=["mean", "std"]
            )
            df_reshaped.columns = [
                f"{col[1]}_{col[0]}_{device_info['value']}"
                for col in df_reshaped.columns
            ]
            df_reshaped = df_reshaped.reindex(
                sorted(df_reshaped.columns),
                axis=1
            )
            df_reshaped = df_reshaped.sort_index(axis=1)

            # retains the multiples devices in a dictionary
            for name, df in df_devicegroup.items():
                df = df.drop_duplicates(
                    subset=df.columns.difference([device_info["value"]])
                )
                df_multi = df.pivot(
                    index=["die_x", "die_y"],
                    columns="device_name",
                    values=device_info["value"]
                )
                df_multi.columns = [
                    "%s_%s" % (col, device_info["value"])
                    for col in df_multi.columns
                ]
                dfs_multidevices[name + "_" + device_info["value"]] = df_multi
            column_name = df_multi.columns[0]
            dfs.append(df_reshaped)

        # ---------------------------------------------------------------------
        # Case 4:
        # explanation: @zhetao
        # ---------------------------------------------------------------------
        elif (
            device_info["analysis_type"] == "multi-devices"
            and "parameter_select" in device_info
        ):
            parameter_keys = list(device_info["parameter_select"].keys())
            df = wafer_analysis_aggregation(
                wafer_id,
                run_ids_f,
                device_info,
                parameter_keys=parameter_keys
            )
            df_simple = df[
                [
                    "die_x",
                    "die_y",
                    "device_name",
                    "device_group_name",
                    device_info["value"]
                ]
                + parameter_keys
            ]
            device_names = (
                [device_info["name"]] if type(device_info["name"]) is not list
                else device_info["name"]
            )

            df_reshaped_temp = (
                df_simple.apply(
                    lambda x: pd.Series(zip(
                        *[x[device_info["value"]]]
                        + [x[param] for param in parameter_keys]
                    )),
                    axis=1
                )
                .stack()
                .reset_index(level=1, drop=True)
                .apply(pd.Series)
            )
            df_reshaped_temp.columns = [device_info["value"]] + parameter_keys
            df_reshaped_temp = df_reshaped_temp.join(
                df.drop([device_info["value"]] + parameter_keys, axis=1),
                how="left"
            )

            # Applying the filter to keep only rows where all key-value pairs
            # match
            for key, value in device_info["parameter_select"].items():
                df_reshaped_temp = df_reshaped_temp[
                    df_reshaped_temp[key].astype(float) == float(value)
                ]
            df_devicegroup = {
                name: df_simple[df_simple["device_group_name"] == name]
                for name in device_names
            }
            df = (
                df_reshaped_temp.groupby(
                    ["die_x", "die_y", "device_group_name"]
                )
                .agg(
                    mean=(device_info["value"], "mean"),
                    std=(device_info["value"], "std"),
                )
                .reset_index()
            )
            df_reshaped = df.pivot(
                index=["die_x", "die_y"],
                columns="device_group_name",
                values=["mean", "std"]
            )
            df_reshaped.columns = [
                f"{col[1]}_{col[0]}_{device_info['value']}"
                for col in df_reshaped.columns
            ]
            df_reshaped = df_reshaped.reindex(
                sorted(df_reshaped.columns),
                axis=1
            )
            df_reshaped = df_reshaped.sort_index(axis=1)

            columns_to_explode = (
                list(device_info["parameter_select"].keys())
                + [device_info["value"]]
            )
            for name, df in df_devicegroup.items():
                df_exploded = df.explode(columns_to_explode, ignore_index=True)
                df_exploded.reset_index(drop=True, inplace=True)
                for param, value in device_info["parameter_select"].items():
                    if isinstance(value, list):
                        df_filtered = df_exploded.loc[
                            df_exploded[param].isin(value)
                        ]
                    else:
                        df_filtered = df_exploded.loc[
                            df_exploded[param] == value
                        ]
                df_multi = df_filtered.pivot_table(
                    index=["die_x", "die_y"],
                    columns="device_name",
                    values=device_info["value"],
                    aggfunc="first"
                )

                df_multi.columns = [
                    f"{col}_{device_info['value']}" for col in df_multi.columns
                ]
                dfs_multidevices[name + "_" + device_info["value"]] = df_multi

            column_name = df_multi.columns[0]
            dfs.append(df_reshaped)

        # ---------------------------------------------------------------------
        # Case 5:
        # circuit analysis is special contains a circuit key must define
        # parameter_select as circuit_key is using parameter select
        # ---------------------------------------------------------------------
        elif device_info["analysis_type"] == "circuit":
            df = wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            df_simple = df[
                [
                    "die_x",
                    "die_y",
                    "device_name",
                    device_info["value"]
                ]
            ]
            df_simple = df_simple[
                df_simple["device_name"] == device_info["name"][0]
            ]

            if "parameter_select" in device_info:
                df_simple[device_info["value"]] = (
                    df_simple[device_info["value"]].apply(
                        lambda x: x[
                            device_info["parameter_select"]["circuit_key"]
                        ]
                    )
                )
                df_simple = df_simple.drop_duplicates(
                    subset=[
                        col for col in df_simple.columns
                        if col != device_info["value"]
                    ],
                    keep="last"
                )
                df_die = df_simple.pivot(
                    index=["die_x", "die_y"],
                    columns="device_name",
                    values=device_info["value"]
                )
                df_die.columns = [
                    "%s_%s" % (
                        device_info["name"][0],
                        device_info["parameter_select"]["circuit_key"]
                    )
                ]
            else:
                # Without parameter_select, simply keep the value and rename
                # the column to the device name
                df_simple = df_simple.drop_duplicates(
                    subset=[
                        col for col in df_simple.columns
                        if col != device_info["value"]
                    ],
                    keep="last"
                )
                df_die = df_simple.pivot(
                    index=["die_x", "die_y"],
                    columns="device_name",
                    values=device_info["value"]
                )
                df_die.columns = [
                    "%s_%s" % (device_info["name"][0], device_info["value"])
                ]
            dfs.append(df_die)

        # ---------------------------------------------------------------------
        # Case 6:
        # allows for a direct upload of a dataframe in the case of data needs
        # to come from somewhere else
        # ---------------------------------------------------------------------
        elif device_info["analysis_type"] == "imported":
            df = _load_csv_as_dataframe(device_info)
            name_str = device_info["name"] + "_" + device_info["value"]
            df_simple = df[["die_x", "die_y", name_str]]
            df_imported = df_simple.set_index(["die_x", "die_y"])
            dfs.append(df_imported)

        device_name_list = (
            [device_info["name"]] if type(device_info["name"]) is not list
            else device_info["name"]
        )
        if (
            device_info["analysis_type"] != "imported"
            and device_info["analysis_type"] != "circuit"
        ):
            dfs_has_data[column_name] = get_measurement_analysis_details(
                wafer_id=wafer_id,
                run_ids=run_ids_f,
                names=device_name_list,
                analysis_function_name=device_info["analysis"],
            )
    # -------------------------------------------------------------------------
    # End of fetching for all devices
    # -------------------------------------------------------------------------

    df_combined = dfs[0].join(dfs[1:], how="outer")
    df_combined = df_combined.round(4)
    df_processed = df_combined.copy()
    df_processed.reset_index(inplace=True)
    # Rename the columns
    df_processed.columns = (
        ["die_x", "die_y"]
        + df_processed.columns[2:].tolist()
    )
    # Sort by 'die_x' and then by 'die_y'
    df_processed.sort_values(by=["die_x", "die_y"], inplace=True)
    df_processed.reset_index(drop=True, inplace=True)

    for device_info in device_infos:
        if "interp_info" in device_info:
            interp_info = device_info["interp_info"]
            df_key = device_info["name"] + "_" + device_info["value"]
            test_values = df_processed[df_key].to_numpy()
            df_processed[df_key + "_wo_interp"] = df_processed[df_key]

            def test_position_in_wafer(row):
                """TBC"""
                return _wafer_position_scaled(
                    row,
                    die_length_x=interp_info["die_length_x"],
                    die_length_y=interp_info["die_length_y"],
                    device_x=interp_info["test"][0],
                    device_y=interp_info["test"][1],
                )

            test_coordinates = df_processed.apply(
                test_position_in_wafer,
                axis=1,
                result_type="expand"
            ).to_numpy()

            def circuit_position_in_wafer(row):
                """TBC"""
                return _wafer_position_scaled(
                    row,
                    die_length_x=interp_info["die_length_x"],
                    die_length_y=interp_info["die_length_y"],
                    device_x=interp_info["circuit"][0],
                    device_y=interp_info["circuit"][1],
                )

            circuit_coordinates = df_processed.apply(
                circuit_position_in_wafer,
                axis=1,
                result_type="expand"
            ).to_numpy()
            df_processed[df_key] = [
                _interpolate_or_extrapolate(
                    points=test_coordinates,
                    values=test_values,
                    x=circuit_x,
                    y=circuit_y
                )
                for circuit_x, circuit_y in circuit_coordinates
            ]

    return dfs_multidevices, dfs_has_data, df_processed, df_combined


def get_screening_report_contents(
    ranking_df: pd.DataFrame,
    filters: dict
) -> io.BytesIO:
    """TBC"""
    styled_df = ranking_df.style.apply(
        lambda x: _highlight_ranked_cells(x, filters), axis=None)
    content_bytes = io.BytesIO()
    styled_df.to_excel(content_bytes, engine="openpyxl")
    return content_bytes


def _highlight_ranked_cells(
    ranking_df: pd.DataFrame,
    filters: dict
) -> pd.DataFrame:
    """TBC"""
    color = "background-color: red"
    # Create an empty styling DataFrame with the same shape as ranking_df
    expanding_df = pd.DataFrame(
        "", index=ranking_df.index, columns=ranking_df.columns)

    for key, mask in filters.items():
        # Only proceed if the key is actually a column in ranking_df
        if key in ranking_df.columns:
            # Ensure mask is a Series aligned with ranking_df
            if not isinstance(mask, pd.Series):
                mask = pd.Series(mask, index=ranking_df.index)

            # Map True/False to style strings
            expanding_df[key] = mask.map({True: "", False: color})

    return expanding_df
