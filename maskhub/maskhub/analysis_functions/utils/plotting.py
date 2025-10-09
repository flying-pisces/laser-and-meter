import math
from io import BytesIO

import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import panel as pn
from matplotlib.backends.backend_agg import FigureCanvasAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.gridspec import GridSpecFromSubplotSpec
from matplotlib.ticker import EngFormatter, FuncFormatter
from scipy.stats import linregress


def matplotlib_fig_to_png(fig: Figure, layout_engine="tight"):
    canvas = FigureCanvas(fig)
    if layout_engine is not None:
        fig.set_layout_engine(layout_engine)
    buf = BytesIO()
    canvas.print_png(buf)
    buf.seek(0)
    return buf


def matplotlib_fig_dict_to_png_dict(fig_dict: dict[str, Figure], layout_engine="tight"):
    return {
        label: matplotlib_fig_to_png(fig, layout_engine=layout_engine)
        for label, fig in fig_dict.items()
    }


def panel_to_png(pane_or_layout, **save_kwargs):
    """Render any Panel Viewable (Plot, Layout, Dashboard) to PNG bytes."""
    buf = BytesIO()
    # Panel will detect the “.png” suffix and route through save_png under the hood
    pn.io.save.save(pane_or_layout, filename=buf, as_png=True, **save_kwargs)
    buf.seek(0)
    return buf


def plot_mean_and_std_aggregation(data: np.ndarray, title: str) -> Figure:
    """Plot the mean and standard deviation for any data."""
    fig = plt.figure()
    mean, std = data.mean(), data.std()
    plt.hist(data, color="gray")
    plt.axvline(mean, color="red", linewidth=2)
    plt.axvline(mean + std, linestyle="dashed", color="green")
    plt.axvline(mean - std, linestyle="dashed", color="green")
    plt.axvspan(mean - std, mean + std, alpha=0.4, color="green")
    plt.axvline(mean + 2 * std, linestyle="dashed", color="blue")
    plt.axvline(mean - 2 * std, linestyle="dashed", color="blue")
    plt.axvspan(mean - 2 * std, mean - std, alpha=0.2, color="blue")
    plt.axvspan(mean + std, mean + 2 * std, alpha=0.2, color="blue")
    plt.title(title)
    plt.close()
    return fig


def get_fit_quality_iv(
    ax,
    df,
    r_squared_cutoff,
    title_string,
    x_col="device_id",
    y_axis_column_name="resistance_sc_ohm_rsquared",
    label_x="device_id",
    label_y="resistance_sc_ohm_rsquared",
    label_fontsize=40,
    tick_fontsize=15,
):
    # Extract the data
    x = df[x_col]
    y = df[y_axis_column_name].round(2)

    # Apply the tolerance criteria
    above_cutoff = y > r_squared_cutoff
    below_cutoff = y <= r_squared_cutoff

    # Plot data points that are above tolerance in green
    ax.scatter(
        x[above_cutoff],
        y[above_cutoff],
        color="green",
        label=r"Above $R^2 = {:.2f}$".format(r_squared_cutoff),
    )

    # Plot data points that are below tolerance in red
    ax.scatter(
        x[below_cutoff],
        y[below_cutoff],
        color="red",
        label=r"Below $R^2 = {:.2f}$".format(r_squared_cutoff),
    )

    # Set the labels
    ax.set_xlabel(label_x, fontsize=label_fontsize)
    ax.set_ylabel(label_y, fontsize=label_fontsize)

    # Rotate the x tick labels by 90 degrees
    ax.tick_params(axis="x", rotation=90, labelsize=tick_fontsize)
    ax.tick_params(axis="y", labelsize=2 * tick_fontsize)

    # Add a legend to distinguish between the two criteria
    ax.legend()
    ax.grid()

    # Add a title
    ax.set_title(title_string, fontsize=label_fontsize)

    # Get the measurement IDs and corresponding device IDs below tolerance
    measurement_ids_below_cutoff = df["measurement_id"][below_cutoff].tolist()
    # device_ids_below_cutoff = x[below_cutoff].tolist()

    # Return the updated axis and the list of measurement IDs below the cutoff
    return ax, measurement_ids_below_cutoff


def find_outliers_and_return_ids_RT(
    df,
    outlier_column_name,
    group_by,
    subplot_grouping_column=None,
    outlier_tolerance=10,  # Default tolerance value
):
    """
    Identifies outliers based on a column, grouping by `group_by`, and optionally includes
    the `subplot_grouping_column` value in the output. Outliers are defined as values that
    exceed the specified `outlier_tolerance`.

    Parameters:
    - df (pd.DataFrame): Input DataFrame.
    - outlier_column_name (str): Column to check for outliers.
    - group_by (list): List of columns to group by.
    - subplot_grouping_column (str or None): Name of the subplot grouping column, or None if not used.
    - outlier_tolerance (float): Tolerance value above which a point is considered an outlier.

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

        # Define the threshold for outliers
        threshold = outlier_tolerance

        # Identify outliers
        outliers = group_data[y_data > threshold]

        # Get the measurement IDs and values of the outliers
        outlier_ids.extend(outliers["measurement_id"].tolist())
        outlier_device_ids.extend(outliers["device_id"].tolist())
        outlier_values.extend(outliers[outlier_column_name].tolist())

        # Collect details for the output DataFrame
        for _, row in outliers.iterrows():
            deviation_from_threshold = row[outlier_column_name] - threshold
            outlier_details = {
                "wafer_id": row.get("wafer_id"),
                "die": row.get("die"),
                "device_group_id": row.get("device_group_id"),
                "temperature_k": row.get("temperature_k"),
                "device_id": row["device_id"],
                "measurement_id": row["measurement_id"],
                f"threshold_val_{outlier_column_name}": threshold,
                f"outlier_val_{outlier_column_name}": row[outlier_column_name],
                f"deviation_from_threshold_{outlier_column_name}": deviation_from_threshold,
            }

            # Add the subplot grouping column value if provided
            if subplot_grouping_column is not None:
                outlier_details[subplot_grouping_column] = row.get(
                    subplot_grouping_column
                )

            # Add all elements from group_by to the outlier details
            for group_col in group_by:
                outlier_details[group_col] = row.get(group_col)

            outlier_details_list.append(outlier_details)

    # Create columns for the output DataFrame
    columns_for_df = (
        ["device_id", "measurement_id"]
        + (
            group_by + [subplot_grouping_column]
            if subplot_grouping_column
            else group_by
        )
        + [
            f"threshold_val_{outlier_column_name}",
            f"outlier_val_{outlier_column_name}",
            f"deviation_from_threshold_{outlier_column_name}",
        ]
    )

    # Convert the outlier details list to a DataFrame
    outlier_details_df = pd.DataFrame(outlier_details_list, columns=columns_for_df)

    return outlier_ids, outlier_device_ids, outlier_values, outlier_details_df


def find_outliers_and_return_ids_cryo(
    df,
    outlier_column_name,
    group_by,
    subplot_grouping_column=None,
    outlier_tolerance=0.1,
):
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
                outlier_details[subplot_grouping_column] = row.get(
                    subplot_grouping_column
                )

            # Add all elements from group_by to the outlier details
            for group_col in group_by:
                outlier_details[group_col] = row.get(group_col)

            outlier_details_list.append(outlier_details)

    # Create columns for the output DataFrame
    columns_for_df = (
        ["device_id", "measurement_id"]
        + (
            group_by + [subplot_grouping_column]
            if subplot_grouping_column
            else group_by
        )
        + [
            f"median_val_{outlier_column_name}",
            f"outlier_val_{outlier_column_name}",
            f"deviation_pct_{outlier_column_name}",
        ]
    )

    # Convert the outlier details list to a DataFrame
    outlier_details_df = pd.DataFrame(outlier_details_list, columns=columns_for_df)

    return outlier_ids, outlier_device_ids, outlier_values, outlier_details_df


def format_eng_value(value):
    """
    Format a value using engineering notation with two decimal places.
    """
    if value is None or pd.isna(value):
        return "NaN"

    eng_formatter = EngFormatter()
    formatted = eng_formatter.format_eng(value)

    # Split the formatted string into numeric and suffix parts (e.g., "4.63453M")
    num, *suffix = formatted.split()  # `suffix` is optional (e.g., 'M')

    try:
        # Truncate the number to two decimal places and append the suffix
        return f"{float(num):.2f}{' '.join(suffix)}"
    except ValueError:
        return formatted  # Fallback to the default formatted string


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
            raise ValueError(
                f"The column '{subplot_grouping_column}' does not exist in the DataFrame."
            )
        unique_groups = df[subplot_grouping_column].unique()
        unique_groups.sort()  # Sort for better visualization
    else:
        unique_groups = [None]  # Treat all data as one group

    num_groups = len(unique_groups)
    subgrid = GridSpecFromSubplotSpec(
        num_groups, 1, subplot_spec=ax.get_subplotspec(), hspace=0.3
    )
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
        filtered_groups = {
            k: v for k, v in groups.items() if len(v) > 0 and not pd.isna(v).all()
        }

        box_positions = range(1, len(filtered_groups) + 1)

        # Find outliers and mark them
        # Dynamically call the specified outlier function
        if outlier_function:
            (
                outlier_measurement_ids,
                outlier_device_ids,
                outlier_values,
                outlier_details_df,
            ) = outlier_function(
                df_filtered,
                outlier_column_name,
                group_by_combined,
                subplot_grouping_column,
                outlier_tolerance,
            )
            all_outlier_measurement_ids.extend(outlier_measurement_ids)
            all_outlier_device_ids.extend(outlier_device_ids)
            all_outlier_details_df.append(outlier_details_df)
        else:
            raise ValueError(
                "No outlier function provided. Please specify a valid outlier function."
            )

        # Scatter plot without jitter and mark outliers in red
        legend_entries = []
        legend_labels = []

        for position, (group_key, group_data) in zip(
            box_positions, filtered_groups.items()
        ):
            y_values = np.array(group_data)  # Convert to numpy array if not already
            # x_values = [position] * len(y_values)

            # Append the current group value (subplot_grouping_column value) to the group_key
            extended_group_key = (
                (group,) + group_key if subplot_grouping_column else group_key
            )

            # Create a condition that checks if all columns match their respective values in the group_key
            condition = True
            for col, key in zip(
                [subplot_grouping_column] + group_by_combined
                if subplot_grouping_column
                else group_by_combined,
                extended_group_key,
            ):
                condition &= df[col] == key

            # Filter the DataFrame based on this condition
            group_df = df[condition]

            # Convert the 'measurement_id' column of the filtered DataFrame to a list
            group_measurement_ids = group_df["measurement_id"].tolist()

            # Identify and mark outliers by checking their measurement IDs

            is_outlier = np.array(
                [
                    measurement_id in outlier_measurement_ids
                    for measurement_id in group_measurement_ids
                ]
            )
            normal_values = y_values[~is_outlier]
            outlier_points = y_values[is_outlier]

            # Plot normal values in black
            iaxs[i].scatter(
                [position] * len(normal_values), normal_values, color="black", alpha=0.7
            )

            # Plot outliers in red
            iaxs[i].scatter(
                [position] * len(outlier_points), outlier_points, color="red"
            )

            # Create a custom legend entry with the measurement IDs as the label
            outlier_ids_label = "\n".join(
                [
                    f"{measurement_id}"
                    for measurement_id in group_measurement_ids
                    if measurement_id in outlier_measurement_ids
                ]
            )
            if outlier_ids_label:
                legend_entries.append(
                    plt.Line2D(
                        [0],
                        [0],
                        marker="o",
                        color="w",
                        markerfacecolor="red",
                        markersize=10,
                    )
                )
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
            f"{title_string} ({subplot_grouping_column}: {group})"
            if subplot_grouping_column
            else title_string,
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
    return (
        ax,
        all_outlier_measurement_ids,
        all_outlier_device_ids,
        final_outlier_details_df,
    )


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
    subgrid = GridSpecFromSubplotSpec(
        num_groups, 1, subplot_spec=ax.get_subplotspec(), hspace=0.3
    )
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
            df_filtered = df_filtered[
                ~df_filtered["measurement_id"].isin(outlier_measurement_ids)
            ]

        # Group the data by criteria and apply list on the specified column
        groups = df_filtered.groupby(group_by_combined)[y_axis_column_name].apply(list)

        # Filter groups to eliminate empty lists and all NaN data
        filtered_groups = {
            k: v for k, v in groups.items() if len(v) > 0 and not pd.isna(v).all()
        }
        box_positions = range(1, len(filtered_groups) + 1)

        # Make the box plot
        iaxs[i].boxplot(filtered_groups.values(), positions=box_positions)

        # Annotation calculations
        if len(filtered_groups) > 0:
            max_values = [
                np.nanmax(data) for data in filtered_groups.values() if len(data) > 0
            ]
            range_values = [
                np.ptp(np.array(data)[~np.isnan(data)])
                for data in filtered_groups.values()
                if len(data) > 0
            ]

            # If there is valid data, calculate y-axis limits
            if max_values:
                y_max = max(max_values)
                range_max = 2.5 * max(range_values) if range_values else 0
                y_std = y_max + 0.1 * range_max
                y_top = y_max + 0.9 * range_max
                delta_y = y_top - y_std

        else:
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
                extended_group_key = (
                    (group,) + group_key
                )  # Ensure the 'group' from the outer loop is included in the group_key
                # Create a condition that checks if all columns match their respective values in the group_key
                condition = True
                for col, key in zip(
                    [subplot_grouping_column] + group_by_combined, extended_group_key
                ):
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
            is_outlier = [
                measurement_id in outlier_measurement_ids
                for measurement_id in group_measurement_ids
            ]

            # Split values into normal and outliers
            normal_values = [y for y, out in zip(y_values, is_outlier) if not out]
            outlier_values = [y for y, out in zip(y_values, is_outlier) if out]

            # Scatter plot of normal data points in black
            x_normal = np.random.normal(position, 0.01, size=len(normal_values))
            iaxs[i].scatter(x_normal, normal_values, color="black", alpha=0.5)

            # Scatter plot of outlier data points in red
            print()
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

            # Use engineering formatter for annotations if enabled
            mean_annotation = (
                format_eng_value(mean_val) if use_eng_formatter_y else f"{mean_val:.2f}"
            )
            median_annotation = (
                format_eng_value(mean_val)
                if use_eng_formatter_y
                else f"{median_val:.2f}"
            )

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
                if y_axis_column_name == "current_switch_A":
                    median_val /= 1e-6
                iaxs[i].annotate(
                    f"Median: {median_annotation} {unit}",
                    xy=(position, y_std + 0.4 * delta_y),
                    ha="center",
                    va="center",
                    color="magenta",
                    fontsize=annotation_fontsize,
                )
                if y_axis_column_name == "current_switch_A":
                    mean_val /= 1e-6
                iaxs[i].annotate(
                    f"Mean: {mean_annotation} {unit}",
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
                [subplot_grouping_column] + group_by_combined
                if subplot_grouping_column
                else group_by_combined,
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
            f"{title_string} ({subplot_grouping_column}: {group})"
            if subplot_grouping_column
            else title_string,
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


def plot_heatmap_with_custom_cmap(
    da1_df,
    ax,
    cmap_name="inferno",
    xlabel_fontsize=14,
    ylabel_fontsize=14,
    tick_label_fontsize=12,
    text_font_size=10,
    marker_size=1000,
):
    """
    Plots a heatmap of resistance values against 'align_electrical_mask_x' and 'align_electrical_mask_y',
    using square markers, dynamically adjusting the text color for better visibility, and allowing for a custom colormap.
    If resistance values exceed a specified threshold, it uses engineering notation to display them.

    Parameters:
        da1_df (pd.DataFrame): DataFrame containing 'align_electrical_mask_x', 'align_electrical_mask_y',
                               'resistance', and 'device_id' columns.
        cmap_name (str): Name of the colormap to use (e.g., 'plasma', 'inferno', 'cividis').
        xlabel_fontsize (int): Font size for the x-axis label.
        ylabel_fontsize (int): Font size for the y-axis label.
        tick_label_fontsize (int): Font size for tick labels.
        text_font_size (int): Font size for annotation text.
        marker_size (int): Size of square markers.
        fig_size (tuple): Size of the figure (width, height).
        resistance_threshold (float): Threshold for using engineering notation for resistance values.

    Returns:
        None: Displays the heatmap.
    """
    # Ensure the input DataFrame has the required columns
    required_columns = [
        "align_electrical_mask_x",
        "align_electrical_mask_y",
        "resistance",
        "device_id",
    ]
    if not all(col in da1_df.columns for col in required_columns):
        raise ValueError(
            f"The DataFrame must contain the following columns: {required_columns}"
        )

    # Create the plot
    cmap = plt.get_cmap(cmap_name)  # Use the specified colormap
    norm = mcolors.Normalize(
        vmin=da1_df["resistance"].min(), vmax=da1_df["resistance"].max()
    )

    # Iterate over rows to plot each square marker
    for _, row in da1_df.iterrows():
        resistance_color = cmap(norm(row["resistance"]))  # Get the color of the square
        # Determine text color based on brightness of the square color
        text_color = (
            "white" if mcolors.rgb_to_hsv(resistance_color[:3])[2] < 0.5 else "black"
        )

        # Plot square marker
        ax.scatter(
            row["align_electrical_mask_x"],
            row["align_electrical_mask_y"],
            c=[resistance_color],
            s=marker_size,  # Size of the square
            marker="s",  # Square marker
            edgecolor="black",
        )

        # Format resistance value
        resistance_threshold = 1000
        if row["resistance"] > resistance_threshold:
            resistance_text = format_eng_value(row["resistance"])
        else:
            resistance_text = f"{row['resistance']:.1f}"

        # Add text annotation on the square
        ax.text(
            row["align_electrical_mask_x"],
            row["align_electrical_mask_y"],
            f"{row['device_id']}\n{resistance_text}",
            fontsize=text_font_size,
            ha="center",
            va="center",
            color=text_color,
        )

    # Label the axes with customizable font sizes
    ax.set_xlabel("Align Electrical Mask X", fontsize=xlabel_fontsize)
    ax.set_ylabel("Align Electrical Mask Y", fontsize=ylabel_fontsize)
    ax.set_title("Heatmap of Resistance at Room Temp", fontsize=xlabel_fontsize + 2)

    # Customize tick label font sizes
    ax.tick_params(axis="both", labelsize=tick_label_fontsize)

    # Add colorbar explicitly associated with the Axes
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])  # Empty array to bypass matplotlib warnings

    # Check if resistance values exceed the threshold for engineering notation
    use_eng_format = da1_df["resistance"].max() > 1000
    if use_eng_format:
        # Use a custom engineering formatter
        cbar = ax.figure.colorbar(
            sm,
            ax=ax,
            aspect=50,
            format=FuncFormatter(
                lambda value, _: format_eng_value(value)
            ),  # Apply engineering notation
        )
    else:
        # Use default decimal formatting
        cbar = ax.figure.colorbar(
            sm,
            ax=ax,
            aspect=50,
            format="%.2f",  # Two decimal places
        )

    cbar.set_label("Resistance (Ohms)")

    # ax.figure.colorbar(sm, ax=ax, label="Resistance (Ohms)", aspect=50)

    # Show the plot
    plt.tight_layout()
    plt.close()

    return ax


def generate_formatted_group_title(group_dict, full_group_keys, max_line_length=50):
    """
    Generate a multi-line formatted title for a plot.

    Parameters:
        group_dict (dict): Dictionary with grouping keys and their values.
        full_group_keys (list): List of keys that should be included in the title.
        max_line_length (int): Maximum length of characters in a single line.

    Returns:
        str: A formatted title string.
    """
    # Filter the dictionary to include only keys in `full_group_keys`
    group_items = [f"{k}={v}" for k, v in group_dict.items() if k in full_group_keys]

    # Accumulate lines while ensuring no single line exceeds max_line_length
    lines = []
    current_line = ""
    for item in group_items:
        # Add the item to the current line if it fits within max_line_length
        if len(current_line) + len(item) + 2 <= max_line_length:
            current_line += (", " if current_line else "") + item
        else:
            # If it doesn't fit, add the current line to the list and start a new line
            lines.append(current_line)
            current_line = item

    # Add the final line
    if current_line:
        lines.append(current_line)

    # Join all lines with newline characters
    return "\n".join(lines)


def plot_and_fit_data_with_subplots(
    df,
    x_col,
    y_col,
    group_by=None,
    figsize=(15, 10),
    title_fontsize=12,
    label_fontsize=10,
    tick_fontsize=8,
):
    """
    Generates a single figure with subplots for each group (or a single plot if no grouping)
    showing scatter plots with linear fit. Also returns a DataFrame with slopes and intercepts
    for each group.

    Parameters:
        df (pd.DataFrame): Input DataFrame.
        x_col (str): Column name for the x-axis.
        y_col (str): Column name for the y-axis.
        group_by (list or None): List of column names to group by, or None to skip additional grouping.
        figsize (tuple): Size of the entire figure (width, height).
        title_fontsize (int): Font size for subplot titles.
        label_fontsize (int): Font size for x and y axis labels.
        tick_fontsize (int): Font size for tick labels.

    Returns:
        tuple:
            - The figure object containing all subplots.
            - A DataFrame containing the slope and intercept for each group (or entire DataFrame if no grouping).
    """
    # Default grouping keys
    default_group_keys = ["wafer_id", "die", "device_group_id", "temperature_k"]

    # Combine default keys with user-specified keys
    if group_by is None:
        full_group_keys = default_group_keys
    else:
        full_group_keys = default_group_keys + group_by

    # Check if all grouping keys exist in the DataFrame
    missing_columns = [col for col in full_group_keys if col not in df.columns]
    if missing_columns:
        raise ValueError(
            f"The following columns are missing in the DataFrame: {missing_columns}"
        )

    # Group the DataFrame by the full grouping keys
    grouped = df.groupby(full_group_keys)

    # Determine the number of groups and subplot layout
    num_groups = len(grouped)
    n_cols = math.ceil(math.sqrt(num_groups))  # Number of columns
    n_rows = math.ceil(num_groups / n_cols)  # Number of rows

    # Create the figure and axes
    fig, axes = plt.subplots(n_rows, n_cols, figsize=figsize, squeeze=False)

    # Flatten the axes array for easy iteration
    axes = axes.flatten()

    # List to store slope and intercept information
    fit_results = []

    # Iterate through each group and corresponding subplot
    for i, (group_name, group_data) in enumerate(grouped):
        ax = axes[i]

        # Extract x and y data
        x = group_data[x_col]
        y = group_data[y_col]

        # Perform linear regression
        slope, intercept, r_value, p_value, std_err = linregress(x, y)

        # Store the results
        group_dict = (
            {col: val for col, val in zip(full_group_keys, group_name)}
            if isinstance(group_name, tuple)
            else {full_group_keys[0]: group_name}
        )
        group_dict.update({"slope": slope, "intercept": intercept})
        fit_results.append(group_dict)

        # Plot scatter and linear fit
        ax.scatter(x, y, label=f"{y_col} vs {x_col}", alpha=0.7)
        ax.plot(
            x,
            slope * x + intercept,
            color="red",
            label=f"Fit: y = {slope:.2f}x + {intercept:.2f}",
        )
        ax.set_xlabel(x_col, fontsize=label_fontsize)
        ax.set_ylabel(y_col, fontsize=label_fontsize)
        ax.tick_params(axis="both", labelsize=tick_fontsize)

        # Add group details in the title
        title = generate_formatted_group_title(
            group_dict, full_group_keys, max_line_length=40
        )
        ax.set_title(title, fontsize=title_fontsize)

        ax.legend()
        ax.grid()

    # Hide unused subplots
    for j in range(len(grouped), len(axes)):
        axes[j].set_visible(False)

    # Adjust layout for better appearance
    plt.tight_layout()
    plt.close()

    # Convert fit results to DataFrame
    results_df = pd.DataFrame(fit_results)
    return fig, results_df
