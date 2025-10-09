from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub import models
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from matplotlib.gridspec import GridSpecFromSubplotSpec
from matplotlib.ticker import EngFormatter


def _get_da1_analyses(
    die_id: int, dataset_id: int, function_name: str = "", run_ids: list = [], device_group_names: list = []
) -> list[models.Analysis]:
    query = (
        models.Analysis.query.join(
            models.measurement_analysis_association, models.Analysis.id == models.measurement_analysis_association.c.analysis_id
        )
        .join(models.Measurement, models.measurement_analysis_association.c.measurement_id == models.Measurement.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(models.device_device_group_association, models.Device.id == models.device_device_group_association.c.device_id)
        .join(models.DeviceGroup, models.device_device_group_association.c.device_group_id == models.DeviceGroup.id)
        .join(models.measurement_dataset_association, models.Measurement.id == models.measurement_dataset_association.c.measurement_id)
        .join(models.DataSet, models.measurement_dataset_association.c.data_set_id == models.DataSet.id)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .filter(models.Die.id == die_id)
        .filter(models.DataSet.id == dataset_id)
    )

    if not run_ids == []:
        query = query.join(models.Run, models.Measurement.run_id == models.Run.id).filter(models.Run.id.in_(run_ids))

    if function_name:
        query = query.filter(models.Analysis.function_name == function_name)

    if device_group_names:
        query = query.filter(models.DeviceGroup.name.in_(device_group_names))

    return query.all()


def get_da1_analysis_details(analyses: list[models.Analysis], cell_meta_keys: list[str], run_ids: list[int]) -> pd.DataFrame:
    analysis_ids = [analysis.id for analysis in analyses]

    query = (
        models.Analysis.query.join(
            models.measurement_analysis_association, models.Analysis.id == models.measurement_analysis_association.c.analysis_id
        )
        .join(models.Measurement, models.measurement_analysis_association.c.measurement_id == models.Measurement.id)
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(models.device_device_group_association, models.Device.id == models.device_device_group_association.c.device_id)
        .join(models.DeviceGroup, models.device_device_group_association.c.device_group_id == models.DeviceGroup.id)
        .join(models.Cell, models.Device.cell_id == models.Cell.id)
        .join(models.Mask, models.Cell.mask_id == models.Mask.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .join(models.Lot, models.Wafer.lot_id == models.Lot.id)
        .filter(models.Analysis.id.in_(analysis_ids))
    )

    data_model_columns = [
        models.Mask.id.label("mask_id"),
        models.Measurement.id.label("measurement_id"),
        models.Measurement.type.label("measurement_type_name"),
        models.Die.id.label("die_id"),
        models.Die.x.label("die_x"),
        models.Die.y.label("die_y"),
        models.Wafer.name.label("wafer_id"),
        models.Lot.name.label("lot_id"),
        models.Cell.name.label("device_id"),
        models.DeviceGroup.name.label("device_group_id"),
    ]

    if not run_ids == []:
        query = query.join(models.Run, models.Measurement.run_id == models.Run.id).filter(models.Run.id.in_(run_ids))
        data_model_columns = data_model_columns + [models.Run.id.label("run_id")]

    temperature_meta = [models.Measurement.test_meta["test_run"]["temperature_k"].label("temperature_k")]

    timestamp_meta = [models.Measurement.test_meta["test_run"]["run_timestamp"].label("run_timestamp")]

    device_metadata = []
    for key in cell_meta_keys:
        device_metadata.append(models.Cell.meta[key].label(key))

    query_columns = data_model_columns + temperature_meta + device_metadata + timestamp_meta

    query = query.with_entities(*query_columns).all()

    return pd.DataFrame(query)


def merge_dataframes_on_columns(dataframes, join_columns):
    # Start with the first DataFrame in the list
    non_empty_dataframes = [d for d in dataframes if not d.empty]
    if not non_empty_dataframes:
        return pd.DataFrame()

    merged_df = dataframes[0]
    # print(merged_df.columns)
    # Iterate over the remaining DataFrames and merge them with the accumulated DataFrame
    for df in dataframes[1:]:
        merged_df = pd.merge(merged_df, df, on=join_columns, how="outer")  # or 'inner' if you only want common values

    # Reorder the columns to have join_columns first
    # Get the columns that are not in join_columns
    other_columns = [col for col in merged_df.columns if col not in join_columns]

    # Reorder columns: join_columns first, then other columns
    merged_df = merged_df[join_columns + other_columns]

    return merged_df


def keep_latest_measurement(df):
    """
    For each unique group of 'wafer_id', 'die', 'device_group_id', 'temperature_k', and 'device_id',
    print the 'measurement_id' for each group and keep only the row with the latest 'run_timestamp'.

    Parameters:
    - df (pd.DataFrame): The input dataframe containing the data.

    Returns:
    - pd.DataFrame: A dataframe with only the latest 'run_timestamp' row for each unique group.
    """

    # Define the grouping columns
    group_by_columns = ["wafer_id", "die", "device_group_id", "temperature_k", "device_id"]

    # Group by the columns and process each group
    # for name, group in df.groupby(group_by_columns):
    # print(f"\nGroup: {dict(zip(group_by_columns, name))}")
    # print("Measurement IDs for this group:")
    # print(group[['measurement_id', 'run_timestamp']].drop_duplicates())

    # Get the measurement with the latest timestamp
    # latest_row = group.loc[group["run_timestamp"].idxmax()]

    # print(f"\nKeeping the latest measurement for this group (Measurement ID: {latest_row['measurement_id']}):")
    # print(latest_row[['measurement_id', 'run_timestamp']])
    # print("="*50)  # Just a separator for clarity

    # Now keep only the latest measurement for each group
    df_latest = df.loc[df.groupby(group_by_columns)["run_timestamp"].idxmax()]

    return df_latest


def get_da1_data(die_id, dataset_id, function_name, cell_meta_keys, keep_only_latest_meas, run_ids, device_group_names=None):
    """
    Fetches DA1 data for a given die, removing any list-valued columns.

    Parameters
    ----------
    die_id : any
        Identifier for the die.
    dataset_id : int
        Dataset identifier.
    function_name : str
        Name of the DA1 analysis function to call.
    cell_meta_keys : list
        List of metadata keys for DA1 analysis details.
    keep_only_latest_meas : bool
        If True, keep only the latest measurement per device.
    run_ids : list
        List of run IDs to filter on.
    device_group_names : list, optional
        List of device-group names to include.

    Returns
    -------
    da1_data_df : pandas.DataFrame
        The merged DA1 data (with list-valued columns dropped).
    analyses : list
        Raw analysis objects returned by `_get_da1_analyses`.
    """
    if device_group_names is None:
        device_group_names = []

    # 1) fetch all analyses
    analyses = _get_da1_analyses(die_id, dataset_id, function_name, run_ids, device_group_names)

    df_list = []
    for analysis in analyses:
        # 2) copy output and drop any key whose value is a list
        output = {k: v for k, v in analysis.output.items() if not isinstance(v, list)}

        # 3) turn the filtered output into a single‐row DataFrame
        df_analysis = pd.DataFrame(output, index=[0])
        df_analysis["measurement_id"] = analysis.measurement_id
        df_list.append(df_analysis)

    # 4) drop empty or all-NA DataFrames/columns
    filtered_df_list = [df.dropna(axis=1, how="all") for df in df_list if not df.empty and df.dropna(how="all").shape[1] > 0]

    if not filtered_df_list:
        raise ValueError(f"Empty DataFrame for die_id: {die_id}")

    # 5) concatenate into one DataFrame
    da1_output_df = pd.concat(filtered_df_list, axis=0, ignore_index=True)

    # 6) fetch and prepare the analysis-details DataFrame
    da1_analysis_details_df = get_da1_analysis_details(analyses, cell_meta_keys, run_ids)
    if not da1_analysis_details_df.empty:
        da1_analysis_details_df["die"] = list(zip(da1_analysis_details_df["die_x"], da1_analysis_details_df["die_y"]))

    # 7) merge outputs with details, filter if requested
    if da1_output_df.empty:
        raise ValueError("No DA1 output to merge")

    da1_data_df = da1_output_df.merge(da1_analysis_details_df, on="measurement_id", how="left")

    if keep_only_latest_meas:
        da1_data_df = keep_latest_measurement(da1_data_df)
    else:
        # explicitly keep all if not filtering
        pass

    return da1_data_df, analyses


def calculate_deviation(df1, df2, group_by_full, column_names):
    """
    Calculate the deviation for multiple columns in df1 relative to the median values in df2.

    Parameters:
    - df1: The first dataframe (e.g., da1_df)
    - df2: The second dataframe with median values (e.g., combined_output)
    - group_by_full: The list of columns to group by.
    - column_names: List of column names to calculate deviation for (e.g., ['resistance_sc_ohm', 'another_column']).

    Returns:
    - df_merged: Dataframe with deviation percentages added for each specified column.
    """

    # 1. Keep df1 as it is, and select only the necessary columns from df2 for each column_name
    median_columns = [f"median_{col}" for col in column_names]
    df2_subset = df2[group_by_full + median_columns]  # Select group_by_full and the relevant median columns

    # 2. Merge df1 with the necessary columns from df2
    df_merged = pd.merge(df1, df2_subset, on=group_by_full, how="left")

    # 3. Calculate deviation for each column in column_names
    for col in column_names:
        median_col = f"median_{col}"  # Corresponding median column name
        deviation_col = f"deviation_pct_{col}"  # New column name for deviation
        # Deviation: (column_value - median_column_value) / median_column_value * 100
        df_merged[deviation_col] = ((df_merged[col] - df_merged[median_col]) / df_merged[median_col]) * 100

    return df_merged


def find_outliers_and_return_ids_cryo(df, outlier_column_name, group_by, subplot_grouping_column=None, outlier_tolerance=0.1):
    """
    Identifies outliers based on a column, grouping by `group_by`, and optionally includes
    the `subplot_grouping_column` value in the output.

    Parameters:
    - df (pd.DataFrame): Input DataFrame.
    - outlier_column_name (str): Column to check for outliers.
    - group_by (list): List of columns to group by.
    - subplot_grouping_column (str or None): Name of the subplot grouping column, or None if not used.

    Returns:
    - outlier_ids (list): List of measurement IDs for outliers.
    - outlier_device_ids (list): List of device IDs for outliers.
    - outlier_values (list): List of outlier values.
    - outlier_details_df (pd.DataFrame): DataFrame with outlier details.
    """
    # Ensure subplot_grouping_column is either a string or None
    if isinstance(subplot_grouping_column, list) and not subplot_grouping_column:
        subplot_grouping_column = None

    outlier_ids = []
    outlier_device_ids = []
    outlier_values = []
    outlier_details_list = []

    # Group by the specified columns
    groups = df.groupby(group_by)

    for group_name, group_data in groups:
        y_data = group_data[outlier_column_name]

        # Calculate the median of the group
        median_val = y_data.median()

        # Define the bounds for outliers
        lower_bound = median_val * (1 - outlier_tolerance)  # 10% below the median
        upper_bound = median_val * (1 + outlier_tolerance)  # 10% above the median

        # Identify outliers
        outliers = group_data[(y_data < lower_bound) | (y_data > upper_bound)]

        # Get the measurement IDs and values of the outliers
        outlier_ids.extend(outliers["measurement_id"].tolist())
        outlier_device_ids.extend(outliers["device_id"].tolist())
        outlier_values.extend(outliers[outlier_column_name].tolist())

        # Collect details for the output DataFrame
        for _, row in outliers.iterrows():
            deviation_pct = ((row[outlier_column_name] - median_val) / median_val) * 100
            outlier_details = {
                "wafer_id": row.get("wafer_id"),
                "die": row.get("die"),
                "device_group_id": row.get("device_group_id"),
                "temperature_k": row.get("temperature_k"),
                "device_id": row["device_id"],
                "measurement_id": row["measurement_id"],
                f"median_val_{outlier_column_name}": median_val,
                f"outlier_val_{outlier_column_name}": row[outlier_column_name],
                f"deviation_pct_{outlier_column_name}": deviation_pct,
            }

            # Add the subplot grouping column value if provided
            if subplot_grouping_column is not None:
                outlier_details[subplot_grouping_column] = row.get(subplot_grouping_column)

            # Add all elements from group_by to the outlier details
            for group_col in group_by:
                outlier_details[group_col] = row.get(group_col)

            outlier_details_list.append(outlier_details)

    # Create columns for the output DataFrame
    columns_for_df = (
        ["device_id", "measurement_id"]
        + (group_by + [subplot_grouping_column] if subplot_grouping_column else group_by)
        + [f"median_val_{outlier_column_name}", f"outlier_val_{outlier_column_name}", f"deviation_pct_{outlier_column_name}"]
    )

    # Convert the outlier details list to a DataFrame
    outlier_details_df = pd.DataFrame(outlier_details_list, columns=columns_for_df)

    return outlier_ids, outlier_device_ids, outlier_values, outlier_details_df


def plot_scatter_group(
    df,
    y_axis_column_name,
    outlier_column_name,
    ax,
    title_string,
    label_x,
    label_y,
    subplot_grouping_column=None,
    group_by=None,
    axis_label_fontsize=15,
    tick_label_fontsize=10,
    use_eng_formatter_x=False,
    use_eng_formatter_y=False,
    use_log_scale_yaxis=False,
    outlier_function=None,
    outlier_tolerance=0.1,
):
    """
    Generalized function to handle empty subgrouping and grouping cases.
    """
    # Default to empty list if None is passed
    if subplot_grouping_column is None:
        subplot_grouping_column = []

    if group_by is None:
        group_by = []

    # Get the unique values for subplot grouping column or treat as one group
    if subplot_grouping_column:
        if subplot_grouping_column not in df.columns:
            raise ValueError(f"The column '{subplot_grouping_column}' does not exist in the DataFrame.")
        unique_groups = df[subplot_grouping_column].unique()
        unique_groups.sort()  # Sort for better visualization
    else:
        unique_groups = [None]  # Treat all data as one group

    num_groups = len(unique_groups)
    subgrid = GridSpecFromSubplotSpec(num_groups, 1, subplot_spec=ax.get_subplotspec(), hspace=0.3)
    iaxs = [ax.figure.add_subplot(subgrid[i]) for i in range(num_groups)]

    # Initialize list to collect all outlier measurement IDs, device IDS and dataframes
    all_outlier_measurement_ids = []
    all_outlier_device_ids = []
    all_outlier_details_df = []

    # Iterate over each unique group to create a scatter plot for each one
    for i, group in enumerate(unique_groups):
        if subplot_grouping_column:
            df_filtered = df[df[subplot_grouping_column] == group]
        else:
            df_filtered = df  # No filtering needed if there's no subplot grouping

        default_keys_list = ["wafer_id", "die", "device_group_id", "temperature_k"]
        group_by_combined = group_by + default_keys_list

        # Group by additional criteria and apply list on the specified column
        groups = df_filtered.groupby(group_by_combined)[y_axis_column_name].apply(list)

        # Filter groups to eliminate empty lists and all NaN data
        filtered_groups = {k: v for k, v in groups.items() if len(v) > 0 and not pd.isna(v).all()}

        box_positions = range(1, len(filtered_groups) + 1)

        # Find outliers and mark them
        # Dynamically call the specified outlier function
        if outlier_function:
            outlier_measurement_ids, outlier_device_ids, outlier_values, outlier_details_df = outlier_function(
                df_filtered, outlier_column_name, group_by_combined, subplot_grouping_column, outlier_tolerance
            )
            all_outlier_measurement_ids.extend(outlier_measurement_ids)
            all_outlier_device_ids.extend(outlier_device_ids)
            all_outlier_details_df.append(outlier_details_df)
        else:
            raise ValueError("No outlier function provided. Please specify a valid outlier function.")

        # Scatter plot without jitter and mark outliers in red
        legend_entries = []
        legend_labels = []

        for position, (group_key, group_data) in zip(box_positions, filtered_groups.items()):
            y_values = np.array(group_data)  # Convert to numpy array if not already
            # x_values = [position] * len(y_values)

            # Append the current group value (subplot_grouping_column value) to the group_key
            extended_group_key = (group,) + group_key if subplot_grouping_column else group_key

            # Create a condition that checks if all columns match their respective values in the group_key
            condition = True
            for col, key in zip(
                [subplot_grouping_column] + group_by_combined if subplot_grouping_column else group_by_combined, extended_group_key
            ):
                condition &= df[col] == key

            # Filter the DataFrame based on this condition
            group_df = df[condition]

            # Convert the 'measurement_id' column of the filtered DataFrame to a list
            group_measurement_ids = group_df["measurement_id"].tolist()

            # Identify and mark outliers by checking their measurement IDs

            is_outlier = np.array([measurement_id in outlier_measurement_ids for measurement_id in group_measurement_ids])
            normal_values = y_values[~is_outlier]
            outlier_points = y_values[is_outlier]

            # Plot normal values in black
            iaxs[i].scatter([position] * len(normal_values), normal_values, color="black", alpha=0.7)

            # Plot outliers in red
            iaxs[i].scatter([position] * len(outlier_points), outlier_points, color="red")

            # Create a custom legend entry with the measurement IDs as the label
            outlier_ids_label = "\n".join(
                [f"{measurement_id}" for measurement_id in group_measurement_ids if measurement_id in outlier_measurement_ids]
            )
            if outlier_ids_label:
                legend_entries.append(plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="red", markersize=10))
                legend_labels.append(f"Outliers:\n{outlier_ids_label}")

        if legend_entries:
            iaxs[i].legend(legend_entries, legend_labels, loc="best", fontsize=8)

        # Define the default keys to be removed
        default_keys_set = {"wafer_id", "die", "device_group_id", "temperature_k"}
        formatted_keys = [
            "("
            + ", ".join(
                f"{float(item):.2f}" if isinstance(item, (float, int)) else str(item)
                for col, item in zip(group_by_combined, key)
                if col not in default_keys_set
            )
            + ")"
            if isinstance(key, tuple)
            else f"{float(key):.2f}"
            if isinstance(key, (float, int))
            else str(key)
            for key in filtered_groups.keys()
        ]

        if use_log_scale_yaxis:
            iaxs[i].set_yscale("log")

        iaxs[i].set_xticks(box_positions)
        iaxs[i].set_xticklabels(formatted_keys, rotation=45, ha="right")
        iaxs[i].set_xlabel(label_x, fontsize=axis_label_fontsize)
        iaxs[i].set_ylabel(label_y, fontsize=axis_label_fontsize)
        iaxs[i].tick_params(axis="both", labelsize=tick_label_fontsize)
        iaxs[i].set_title(
            f"{title_string} ({subplot_grouping_column}: {group})" if subplot_grouping_column else title_string,
            fontsize=axis_label_fontsize,
        )
        iaxs[i].grid()

        # Optionally apply engineering formatter to the x-axis
        if use_eng_formatter_x:
            iaxs[i].xaxis.set_major_formatter(EngFormatter())

        # Optionally apply engineering formatter to the y-axis
        if use_eng_formatter_y:
            iaxs[i].yaxis.set_major_formatter(EngFormatter())

    ax.axis("off")
    plt.tight_layout()
    plt.close()
    final_outlier_details_df = pd.concat(all_outlier_details_df, ignore_index=True)
    return ax, all_outlier_measurement_ids, all_outlier_device_ids, final_outlier_details_df


def generate_box_plot_and_summary_stat(
    df,
    y_axis_column_name,
    ax,
    title_string,
    label_x,
    label_y,
    outlier_measurement_ids,
    unit,
    group_by=None,
    subplot_grouping_column=None,
    annotation_fontsize=10,
    axis_label_fontsize=15,
    tick_label_fontsize=10,
    use_eng_formatter_x=False,
    use_eng_formatter_y=False,
    calculate_yield=False,
    remove_outliers=False,
):
    """
    Generate box plots and summary statistics as subplots, grouped by the specified column.

    Parameters:
    - df (pd.DataFrame): The dataframe to plot.
    - y_axis_column_name (str): Column name for the y-axis data.
    - ax (Axes): The main axis (used for creating subplots).
    - title_string (str): The base title for plots.
    - label_x (str): Label for x-axis.
    - label_y (str): Label for y-axis.
    - outlier_measurement_ids (list): Measurement IDs to filter out.
    - unit (str): Unit label for annotation.
    - subplot_grouping_column (str): Column name used for creating subplots.
    - group_by (list): Additional columns to group data by.
    - annotation_fontsize (int): Font size for annotations.
    - axis_label_fontsize (int): Font size for axis labels.
    - tick_label_fontsize (int): Font size for tick labels.
    - use_eng_formatter_x (bool): Whether to use engineering formatter for x-axis.
    - use_eng_formatter_y (bool): Whether to use engineering formatter for y-axis.


    Returns:
    - Axes or summary DataFrame after plotting.
    """
    # Handle outliers if needed

    if remove_outliers:
        df = df[~df["measurement_id"].isin(outlier_measurement_ids)]

    # Default handling for `subplot_grouping_column` and `group_by`
    if subplot_grouping_column is None:
        subplot_grouping_column = []
    if group_by is None:
        group_by = []

    # Handle cases with empty subplot_grouping_column
    if subplot_grouping_column:
        unique_groups = df[subplot_grouping_column].unique()
        unique_groups.sort()  # Sort for better visualization
    else:
        unique_groups = [None]  # Treat all data as one group

    num_groups = len(unique_groups)
    subgrid = GridSpecFromSubplotSpec(num_groups, 1, subplot_spec=ax.get_subplotspec(), hspace=0.3)
    iaxs = [ax.figure.add_subplot(subgrid[i]) for i in range(num_groups)]

    summary_list = []

    # Iterate over each unique group to create a box plot for each one
    for i, group in enumerate(unique_groups):
        if subplot_grouping_column:
            df_filtered = df[df[subplot_grouping_column] == group]
        else:
            df_filtered = df  # No filtering needed if there's no subplot grouping

        default_keys_list = ["wafer_id", "die", "device_group_id", "temperature_k"]
        group_by_combined = group_by + default_keys_list

        # Handle outliers if needed

        if remove_outliers:
            df_filtered = df_filtered[~df_filtered["measurement_id"].isin(outlier_measurement_ids)]

        # Group the data by criteria and apply list on the specified column
        groups = df_filtered.groupby(group_by_combined)[y_axis_column_name].apply(list)

        # Filter groups to eliminate empty lists and all NaN data

        filtered_groups = {k: v for k, v in groups.items() if len(v) > 0 and not pd.isna(v).all()}

        # if nothing left, skip this subplot entirely
        if not filtered_groups:
            continue

        box_positions = range(1, len(filtered_groups) + 1)

        # Make the box plot
        iaxs[i].boxplot(filtered_groups.values(), positions=box_positions)

        # Annotation calculations
        if len(filtered_groups) > 0:
            max_values = [np.nanmax(data) for data in filtered_groups.values() if len(data) > 0]
            range_values = [np.ptp(np.array(data)[~np.isnan(data)]) for data in filtered_groups.values() if len(data) > 0]

            # If there is valid data, calculate y-axis limits
            if max_values:
                y_max = max(max_values)
                range_max = 2.5 * max(range_values) if range_values else 0
                y_std = y_max + 0.1 * range_max
                y_top = y_max + 0.9 * range_max
                delta_y = y_top - y_std

        else:
            # y_min = 0
            y_max = 1
            y_std = y_max
            y_top = y_max
            delta_y = y_top - y_std

        # print("y_top", y_top)

        # Calculate summary statistics
        for position, data in zip(box_positions, filtered_groups.items()):
            group_key, y_values = data
            N = len(y_values)
            mean_val = np.nanmean(y_values)
            median_val = np.nanmedian(y_values)
            std_val = np.nanstd(y_values)
            std_pct = (std_val / median_val) * 100 if median_val != 0 else np.nan
            range_val = np.ptp(y_values)
            range_pct = (range_val / median_val) * 100 if median_val != 0 else np.nan

            # Prepare summary data
            summary_data = {
                f"N_meas_{y_axis_column_name}": N,
                f"mean_{y_axis_column_name}": mean_val,
                f"median_{y_axis_column_name}": median_val,
                f"std_pct_{y_axis_column_name}": std_pct,
                f"range_pct_{y_axis_column_name}": range_pct,
            }
            # Append the current group value (subplot_grouping_column value) to the group_key

            if isinstance(subplot_grouping_column, str) and subplot_grouping_column:
                extended_group_key = (group,) + group_key  # Ensure the 'group' from the outer loop is included in the group_key
                # Create a condition that checks if all columns match their respective values in the group_key
                condition = True
                for col, key in zip([subplot_grouping_column] + group_by_combined, extended_group_key):
                    condition &= df[col] == key
            else:
                extended_group_key = group_key  # Ensure the 'group' from the outer loop is included in the group_key
                # Create a condition that checks if all columns match their respective values in the group_key
                condition = True
                for col, key in zip(group_by_combined, extended_group_key):
                    condition &= df[col] == key

            # Filter the DataFrame based on this condition
            group_df = df[condition]

            # Convert the 'measurement_id' column of the filtered DataFrame to a list
            group_measurement_ids = group_df["measurement_id"].tolist()

            # Identify outliers by checking if their measurement ID is in the outlier list
            # print(extended_group_key)

            is_outlier = [measurement_id in outlier_measurement_ids for measurement_id in group_measurement_ids]
            # Extract the actual measurement IDs that are outliers
            outlier_ids = [measurement_id for measurement_id, outlier in zip(group_measurement_ids, is_outlier) if outlier]

            # Print out the outlier measurement IDs
            # print("Outlier Measurement IDs:", outlier_ids)
            # print("is_outlier:", is_outlier)

            # Print all y_values with their corresponding measurement IDs BEFORE splitting
            # all_data = list(zip(group_measurement_ids, y_values))
            # print("All Measurement IDs & Values (Before Splitting):", all_data)

            # Split values & their corresponding measurement IDs into normal and outliers
            normal_data = [(mid, y) for y, mid in zip(y_values, group_measurement_ids) if mid not in outlier_ids]
            outlier_data = [(mid, y) for y, mid in zip(y_values, group_measurement_ids) if mid in outlier_ids]

            # Unzip the normal data into separate lists for measurement IDs and values
            normal_ids, normal_values = zip(*normal_data) if normal_data else ([], [])
            outlier_ids_selected, outlier_values = zip(*outlier_data) if outlier_data else ([], [])

            # # Print to verify
            # print("Normal Measurement IDs & Values:", list(zip(normal_ids, normal_values)))
            # print("Outlier Measurement IDs & Values:", list(zip(outlier_ids_selected, outlier_values)))

            # Scatter plot of normal data points in black
            x_normal = np.random.normal(position, 0.01, size=len(normal_values))
            iaxs[i].scatter(x_normal, normal_values, color="black", alpha=0.5)

            # Scatter plot of outlier data points in red

            x_outliers = np.random.normal(position, 0.01, size=len(outlier_values))
            iaxs[i].scatter(x_outliers, outlier_values, color="red", alpha=0.7)

            if calculate_yield:
                # Initialize an empty list to store group outliers
                group_outliers = []

                # Iterate through each outlier measurement ID
                for outlier in outlier_measurement_ids:
                    # Check if the outlier is present in the list of measurement IDs for the current group
                    if outlier in group_measurement_ids:
                        # If it is, add it to the group_outliers list
                        group_outliers.append(outlier)

                N_outliers = len(group_outliers)
                yield_pct = ((N - N_outliers) / N) * 100 if N != 0 else 0
                # Add yield percentage to summary_data only if calculate_yield is True
                summary_data[f"N_outliers_{y_axis_column_name}"] = N_outliers
                summary_data[f"yield_pct_{y_axis_column_name}"] = yield_pct

            # Annotate with stats

            if y_top is not None:
                iaxs[i].annotate(
                    f"N_meas: {N}",
                    xy=(position, y_std + 0.6 * delta_y),
                    ha="center",
                    va="center",
                    color="green",
                    fontsize=annotation_fontsize,
                )
                if calculate_yield:
                    iaxs[i].annotate(
                        f"N_outlier: {N_outliers}",
                        xy=(position, y_std + 0.5 * delta_y),
                        ha="center",
                        va="center",
                        color="red",
                        fontsize=annotation_fontsize,
                    )
                if y_axis_column_name == "i_latch_main_pos_A" or y_axis_column_name == "i_hs_thresh_pos_A":
                    median_val /= 1e-6
                iaxs[i].annotate(
                    f"Median: {median_val:.2f} {unit}",
                    xy=(position, y_std + 0.4 * delta_y),
                    ha="center",
                    va="center",
                    color="magenta",
                    fontsize=annotation_fontsize,
                )
                if y_axis_column_name == "i_latch_main_pos_A" or y_axis_column_name == "i_hs_thresh_pos_A":
                    mean_val /= 1e-6
                iaxs[i].annotate(
                    f"Mean: {mean_val:.2f} {unit}",
                    xy=(position, y_std + 0.3 * delta_y),
                    ha="center",
                    va="center",
                    color="magenta",
                    fontsize=annotation_fontsize,
                )
                iaxs[i].annotate(
                    f"Std_Median%: {std_pct:.2f}%",
                    xy=(position, y_std + 0.2 * delta_y),
                    ha="center",
                    va="center",
                    color="blue",
                    fontsize=0.8 * annotation_fontsize,
                )
                iaxs[i].annotate(
                    f"Range_Median%: {range_pct:.2f}%",
                    xy=(position, y_std + 0.1 * delta_y),
                    ha="center",
                    va="center",
                    color="blue",
                    fontsize=0.8 * annotation_fontsize,
                )
                if calculate_yield:
                    iaxs[i].annotate(
                        f"Yield%: {yield_pct:.2f}%",
                        xy=(position, y_std),
                        ha="center",
                        va="center",
                        color="purple",
                        fontsize=annotation_fontsize,
                    )

            # Add group keys to the summary data
            for col, key in zip(
                [subplot_grouping_column] + group_by_combined if subplot_grouping_column else group_by_combined,
                (group,) + group_key if subplot_grouping_column else group_key,
            ):
                summary_data[col] = key

            summary_list.append(summary_data)

        # Define the default keys to be removed
        default_keys_set = {"wafer_id", "die", "device_group_id", "temperature_k"}
        formatted_keys = [
            "("
            + ", ".join(
                f"{float(item):.2f}" if isinstance(item, (float, int)) else str(item)
                for col, item in zip(group_by_combined, key)
                if col not in default_keys_set
            )
            + ")"
            if isinstance(key, tuple)
            else f"{float(key):.2f}"
            if isinstance(key, (float, int))
            else str(key)
            for key in filtered_groups.keys()
        ]

        # Customize and annotate the plots as needed
        iaxs[i].set_xticks(box_positions)
        iaxs[i].set_xticklabels(formatted_keys, rotation=45, ha="right")
        iaxs[i].set_xlabel(label_x, fontsize=axis_label_fontsize)
        iaxs[i].set_ylabel(label_y, fontsize=axis_label_fontsize)
        iaxs[i].tick_params(axis="both", labelsize=tick_label_fontsize)
        iaxs[i].set_title(
            f"{title_string} ({subplot_grouping_column}: {group})" if subplot_grouping_column else title_string,
            fontsize=axis_label_fontsize,
        )
        iaxs[i].set_ylim(top=y_top)

        # Optionally apply engineering formatter
        if use_eng_formatter_x:
            iaxs[i].xaxis.set_major_formatter(EngFormatter())
        if use_eng_formatter_y:
            iaxs[i].yaxis.set_major_formatter(EngFormatter())

        iaxs[i].grid()

    ax.axis("off")
    plt.tight_layout()
    plt.close()

    # Convert the summary list to a DataFrame
    summary_df = pd.DataFrame(summary_list)

    return ax, summary_df


def snspd_iv_da2(
    die_id,
    wafer_name="4235102-19-F6",
    dataset_id=374,
    run_ids=[],
    function_name_da1="snspd_iv",
    cell_meta_keys=["current_carry_width", "nwLength_sq", "L_nH"],
    group_by=["nwLength_sq"],
    subplot_grouping_column="current_carry_width",
    fig_width_factor=1.9,
    fig_height_factor=9,
    plot_quality_fig_size=(40, 10),
    fig_width_factor_sup=1.9,
    fig_height_factor_sup=6.5,
    r_squared_cutoff=0.99,
    remove_outliers=True,
    outlier_tolerance=0.1,
    device_group_names=[],
    keep_only_latest_meas=False,
):
    """
    Analyzes PN junction resistance data by generating plots and statistical summaries.

    Parameters:
        die_id (int): Identifier for the die.
        wafer_name (str): Name of the wafer.
        dataset_id (int): Identifier for the dataset.
        function_name_da1 (str): Name of the DA1 function to query data. Defaults to 'pnrd_iv'.
        cell_meta_keys (list of str): Metadata keys to include in the analysis.
        group_by (list of str): Columns to group data by for plots.
        subplot_grouping_column (str): Column to use for subplot grouping.
        fig_width_factor (float): Width scaling factor for the main figure.
        fig_height_factor (float): Height scaling factor for the main figure.
        plot_quality_fig_size (tuple of int): Size of the fit quality plot.
        fig_width_factor_sup (float): Width scaling factor for supplementary figures.
        fig_height_factor_sup (float): Height scaling factor for supplementary figures.
        r_squared_cutoff (float): R-squared cutoff for fit quality assessment.
        remove_outliers (bool): Whether to remove outliers from plots and calculations.
        outlier_tolerance (float): Tolerance for outlier detection.

    Returns:
        AnalysisFunctionOutput: Contains the analysis results, metadata, and generated plots.
    """

    da1_df, analyses = get_da1_data(
        die_id, dataset_id, function_name_da1, cell_meta_keys, keep_only_latest_meas, run_ids, device_group_names
    )
    # return da1_df

    # Check if da1_df is empty
    if da1_df.empty:
        print(f"Error: No data found for die_id={die_id}, dataset_id={dataset_id}. Exiting.")
        return None  # Exit the function early

    # Default `subplot_grouping_column` and `group_by` to empty lists if they are None
    subplot_grouping_column = [] if subplot_grouping_column is None else subplot_grouping_column
    group_by = [] if group_by is None else group_by

    # Combine the columns to check
    # If subplot_grouping_column is not empty, ensure it's treated as a list before combining
    if isinstance(subplot_grouping_column, str):
        required_columns = group_by + [subplot_grouping_column]
    else:
        required_columns = group_by + subplot_grouping_column

    # Check if all required columns exist in da1_df
    missing_columns = [col for col in required_columns if col not in da1_df.columns]

    if missing_columns:
        raise ValueError(f"Missing required columns in da1_df: {', '.join(missing_columns)}")

    # Check if any of the required columns contain None values
    columns_with_nones = [col for col in required_columns if da1_df[col].isnull().any()]

    if columns_with_nones:
        raise ValueError(f"Columns with None values in da1_df: {', '.join(columns_with_nones)}")

    # Get unique temperatures
    unique_temps = da1_df["temperature_k"].unique()
    all_temp_dfs = []
    all_temp_outlier_dfs = []

    # Create the main figure with dynamic rows based on the number of unique temperatures
    main_fig, axes = plt.subplots(
        nrows=len(unique_temps) * 2,  # 2 rows per temperature
        ncols=2,
        figsize=(fig_width_factor * 12, fig_height_factor * 8 * len(unique_temps)),
    )

    # Create the supplementary figure

    if len(unique_temps) > 1:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=len(unique_temps),
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8 * len(unique_temps)),
        )

    else:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8),
        )
        sup_axes_1 = [sup_axes_1]  # Ensure it's a list for consistency in indexing

    # Scatter Plots

    for i, temp in enumerate(unique_temps):
        temp_df = da1_df[da1_df["temperature_k"] == temp]

        if temp_df.empty:
            continue

        die_tuple = temp_df["die"].iloc[0]

        # Switching current plots

        axes[i * 2][0], outlier_measurement_ids_Isw, outlier_device_ids_Isw, outlier_details_df_Isw = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="i_latch_main_pos_A",
            outlier_column_name="i_latch_main_pos_A",
            ax=axes[i * 2][0],
            title_string=f"Switching Current Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="i_latch_main_pos_A",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=True,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        axes[i * 2][1], df_Isw = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_Isw,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="i_latch_main_pos_A",
            ax=axes[i * 2][1],
            title_string=f"Switching Current Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="i_latch_main_pos_A",
            use_eng_formatter_y=True,
            unit="uA",
            calculate_yield=False,
            remove_outliers=remove_outliers,
        )

        # Hotspot current plots

        axes[i * 2 + 1][0], outlier_measurement_ids_Ihsp, outlier_device_ids_Ihsp, outlier_details_df_Ihsp = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="i_hs_thresh_pos_A",
            outlier_column_name="i_hs_thresh_pos_A",
            ax=axes[i * 2 + 1][0],
            title_string=f"Hotspot Current Variability\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="i_hs_thresh_pos_A",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=True,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        axes[i * 2 + 1][1], df_Ihsp = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_Ihsp,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="i_hs_thresh_pos_A",
            ax=axes[i * 2 + 1][1],
            title_string=f"Hotspot Current Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="i_hs_thresh_pos_A",
            use_eng_formatter_y=True,
            unit="uA",
            calculate_yield=False,
            remove_outliers=remove_outliers,
        )

        # Supplementary Plot 1 : resistance_sc_ohm

        sup_axes_1[i][0], outlier_measurement_ids_res_sc, outlier_device_ids_res_sc, outlier_details_df_res_sc = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="r_line_pos_Ohm",
            outlier_column_name="r_line_pos_Ohm",
            ax=sup_axes_1[i][0],
            title_string=f"Resistance_sc_ohm Variability\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="r_line_pos_Ohm",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=False,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )
        sup_axes_1[i][1], df_res_sc = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_res_sc,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="r_line_pos_Ohm",
            ax=sup_axes_1[i][1],
            title_string=f"Resistance_sc_ohm Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="r_line_pos_Ohm",
            use_eng_formatter_y=False,
            unit="Ohms",
            calculate_yield=True,
            remove_outliers=remove_outliers,
        )

        # Collect all dataframes for the current temperature
        df_list = [df_Isw, df_Ihsp, df_res_sc]

        df_outlier_list = [
            outlier_details_df_Isw,
            outlier_details_df_Ihsp,
            outlier_details_df_res_sc,
        ]

        default_keys_list = ["wafer_id", "die", "device_group_id", "temperature_k"]

        if isinstance(subplot_grouping_column, str):
            group_by_full = default_keys_list + [subplot_grouping_column] + group_by

        else:
            group_by_full = default_keys_list + subplot_grouping_column + group_by

        group_by_outliers = group_by_full + ["device_id", "measurement_id"]

        temp_output = merge_dataframes_on_columns(df_list, group_by_full)
        temp_output_outlier = merge_dataframes_on_columns(df_outlier_list, group_by_outliers)
        all_temp_dfs.append(temp_output)
        all_temp_outlier_dfs.append(temp_output_outlier)

    # Concatenate all dataframes for each temperature into a single dataframe
    combined_output = pd.concat(all_temp_dfs, ignore_index=True)
    if "nwLength_sq" in combined_output.columns and "current_carry_width" in combined_output.columns:
        combined_output["length_um"] = combined_output["nwLength_sq"] * combined_output["current_carry_width"]

    combined_output_outlier = pd.concat(all_temp_outlier_dfs, ignore_index=True)
    column_names = ["i_latch_main_pos_A", "i_hs_thresh_pos_A", "r_line_pos_Ohm"]
    da1_df_with_deviation = calculate_deviation(da1_df, combined_output, group_by_full, column_names)

    sup_fig_dict = {
        "sup_plot_1": sup_fig_1,
    }
    supplementary_plots = matplotlib_fig_dict_to_png_dict(sup_fig_dict)

    return AnalysisFunctionOutput(
        output=combined_output.to_dict(orient="list"),
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids of outlier current_switch_A": outlier_measurement_ids_Isw,
            "device_ids of outlier current_switch_A": outlier_device_ids_Isw,
            "measurement_ids of outlier current_hotspot_A": outlier_measurement_ids_Ihsp,
            "device_ids of outlier current_hotspot_A": outlier_device_ids_Ihsp,
            "measurement_ids of outlier R_sc": outlier_measurement_ids_res_sc,
            "device_ids of outlier R_sc": outlier_device_ids_res_sc,
            "outlier_details_df": combined_output_outlier.to_dict(orient="list"),
            "da1_details": da1_df_with_deviation.to_dict(orient="list"),
        },
        summary_plot=matplotlib_fig_to_png(main_fig),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
