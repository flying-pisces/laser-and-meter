"""TBC"""

import math
import textwrap

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd

from matplotlib.patches import Ellipse
from matplotlib.colors import Normalize


def _display_number(num, order):
    # if pd.notna(num):
    #     return 'x'
    if isinstance(num, (int, np.int32, np.int64)):
        return num
    elif isinstance(num, (float, np.float32, np.float64)) and abs(order) < 3:
        return f"{num:.2f}"
    elif isinstance(num, (float, np.float32, np.float64)) and abs(order) >= 3:
        return f"{num / 10**order:.2f}"
    else:
        return ""


def plot_wafer_map(
    df_wafer,
    key,
    xkey="die_x",
    ykey="die_y",
    size=1,
    measurement_unit="",
    title="",
    rounding=2,
    filename=None,
    figsize=(8, 7),
    grid=False,
    value_font=10,
    supp_info=None,
    filters=None,
    annotate_map=None,
    cmap=None,
    show_statistics=True,
    filter_condition=None,
    df_has_data=None,
    wafer_id=None,
):
    """TBC"""
    if cmap is None:
        cmap = "Wistia"
    custom_cmap = plt.get_cmap(cmap)

    def c_norm(x):
        if pd.notna(x):
            return custom_cmap(norm(x))
        else:
            return "r"

    fig, ax = plt.subplots(figsize=figsize)
    el = Ellipse((0, 0), 5 * 2, 5 * 2, fill=False,
                 color=[0.1] * 3 + [0.5], ls="--")
    ax.add_patch(el)

    is_ranking_overall = key == "ranking_overall"

    # Determine statistics and norm for colormap
    if is_ranking_overall:
        # Use ranking_overall column for colormap
        valid_values = df_wafer[key].dropna()
        if len(valid_values) > 0:
            mn, mx = valid_values.min(), valid_values.max()
            median = valid_values.median()
            std = valid_values.std()
            std_all = std
            median_order = math.floor(math.log10(
                abs(median) + np.finfo(float).tiny))
            norm = Normalize(vmin=mn, vmax=mx)
            label_str = None if abs(
                median_order) < 3 else "x10^" + str(median_order)
        else:
            mn = mx = median = std = std_all = np.nan
            norm = None
            label_str = None
            median_order = 0
    else:
        # Single device wafer map
        def get_stats_mask():
            """TBC"""
            if filters is None:
                return pd.Series([True] * len(df_wafer), index=df_wafer.index)
            if (
                isinstance(filters, dict)
                and ("A" in filters or "B" in filters)
            ):
                # Multiple filters
                filter_A = filters.get(
                    "A",
                    pd.Series([False] * len(df_wafer), index=df_wafer.index)
                )
                return (
                    filter_A if filter_A.any()
                    else pd.Series(
                        [True] * len(df_wafer),
                        index=df_wafer.index
                    )
                )
            else:
                # Single filter scenario
                if isinstance(filters, list) and len(filters) > 0:
                    f = filters[0]
                    return (
                        f if f.any()
                        else pd.Series(
                            [True] * len(df_wafer),
                            index=df_wafer.index
                        )
                    )
                else:
                    f = filters
                    if f is not None and f.any():
                        return f
                    else:
                        return pd.Series(
                            [True] * len(df_wafer),
                            index=df_wafer.index
                        )

        stats_mask = get_stats_mask()
        valid_values = df_wafer[key][stats_mask].dropna()
        if len(valid_values) > 0:
            mn, mx = valid_values.min(), valid_values.max()
            median = valid_values.median()
            std = valid_values.std()
            std_all = df_wafer[key].std()
            median_order = math.floor(math.log10(
                abs(median) + np.finfo(float).tiny))
            norm = Normalize(vmin=mn, vmax=mx)
            label_str = (
                None if abs(median_order) < 3
                else "x10^" + str(median_order)
            )
        else:
            mn = mx = median = std = std_all = np.nan
            norm = None
            label_str = None
            median_order = 0

    box_size = size * 0.9
    box_shift = 0.05
    for idx, row in df_wafer.iterrows():
        die_x = row[xkey]
        die_y = row[ykey]
        die_bin = row.get("bin", "C")
        fail_label = supp_info[idx] if supp_info is not None else ""
        val = row[key]

        if is_ranking_overall:
            # Overall Ranking Map
            # Bin A: colormap + green box
            # Bin B: colormap + purple box
            # Bin C: red fill, show failed keys, no colormap
            if die_bin == "C":
                # Red fill, show failed keys
                rec = plt.Rectangle(
                    (die_x - 0.5, die_y - 0.5),
                    size,
                    size,
                    fc="red",
                    edgecolor="black"
                )
                ax.add_patch(rec)
                ax.annotate(
                    fail_label,
                    (die_x - 0.4, die_y - 0.1),
                    fontsize=value_font,
                    color="black"
                )
            else:
                # Use colormap
                fc = c_norm(val) if pd.notna(val) else "r"
                rec = plt.Rectangle((die_x - 0.5, die_y - 0.5),
                                    size, size, fc=fc, edgecolor="black")
                ax.add_patch(rec)
                # Add box
                if die_bin == "A":
                    rec_box = plt.Rectangle(
                        (die_x - 0.5 + box_shift, die_y - 0.5 + box_shift),
                        box_size,
                        box_size,
                        facecolor="none",
                        edgecolor="green",
                        linewidth=3,
                    )
                    ax.add_patch(rec_box)
                elif die_bin == "B":
                    rec_box = plt.Rectangle(
                        (die_x - 0.5 + box_shift, die_y - 0.5 + box_shift),
                        box_size,
                        box_size,
                        facecolor="none",
                        edgecolor="purple",
                        linewidth=3,
                    )
                    ax.add_patch(rec_box)
                # Show ranking as number
                if pd.notna(val):
                    ax.annotate(
                        _display_number(val, median_order),
                        (die_x - 0.4, die_y - 0.1),
                        fontsize=value_font,
                        color="black"
                    )
                elif fail_label:
                    ax.annotate(
                        fail_label,
                        (die_x - 0.4, die_y - 0.1),
                        fontsize=value_font,
                        color="black"
                    )

        else:
            # Single Device Wafer Map
            # Multiple filters: bin A=green box, bin C=red box, bin B=no box
            # Single filter: pass= no box, fail=red box
            # Always show value with colormap
            fc = c_norm(val) if pd.notna(val) else "r"
            rec = plt.Rectangle((die_x - 0.5, die_y - 0.5),
                                size, size, fc=fc, edgecolor="black")
            ax.add_patch(rec)

            if (
                isinstance(filters, dict)
                and ("A" in filters or "B" in filters)
            ):
                # Multiple filters scenario
                if die_bin == "A":
                    # green box
                    rec_box = plt.Rectangle(
                        (die_x - 0.5 + box_shift, die_y - 0.5 + box_shift),
                        box_size,
                        box_size,
                        facecolor="none",
                        edgecolor="green",
                        linewidth=3,
                    )
                    ax.add_patch(rec_box)
                elif die_bin == "C":
                    # red box
                    rec_box = plt.Rectangle(
                        (die_x - 0.5 + box_shift, die_y - 0.5 + box_shift),
                        box_size,
                        box_size,
                        facecolor="none",
                        edgecolor="red",
                        linewidth=3,
                    )
                    ax.add_patch(rec_box)
                # bin B: no special box
            else:
                # Single filter
                if filters is not None:
                    if isinstance(filters, list):
                        single_filter = filters[0] if filters else None
                    else:
                        single_filter = filters
                    passed = (
                        single_filter[idx] if single_filter is not None
                        else True
                    )
                else:
                    passed = True

                if not passed:
                    rec_box = plt.Rectangle(
                        (die_x - 0.5, die_y - 0.5),
                        size,
                        size,
                        facecolor="none",
                        edgecolor="red",
                        linewidth=3
                    )
                    ax.add_patch(rec_box)

            # Annotate value or failed label
            if pd.notna(val):
                ax.annotate(
                    _display_number(val, median_order),
                    (die_x - 0.4, die_y - 0.1),
                    fontsize=value_font
                )
            elif fail_label:
                ax.annotate(
                    fail_label,
                    (die_x - 0.4, die_y - 0.1),
                    fontsize=value_font,
                    color="black"
                )

    if df_has_data is not None:
        for idx, row in df_has_data.iterrows():
            if not row["has_measurement"]:
                ax.annotate(
                    "MM",
                    (row["x"] - 0.4, row["y"] - 0.1),
                    fontsize=value_font + 2,
                    color="black"
                )
            elif not row["has_analysis"]:
                ax.annotate(
                    "MA",
                    (row["x"] - 0.4, row["y"] - 0.1),
                    fontsize=value_font + 2,
                    color="black"
                )

    if annotate_map is not None:
        newline_count = annotate_map.count("\n")
        if newline_count < 4:
            ax.annotate(
                annotate_map,
                (-0.5, 4.7),
                ha="center",
                va="center",
                fontsize=value_font
            )
        else:
            parts = annotate_map.split("\n")
            first_part = "\n".join(parts[:4])
            second_part = "\n".join(parts[4:])
            ax.annotate(
                first_part,
                (-0.5, 4.7),
                ha="center",
                va="center",
                fontsize=value_font
            )
            ax.annotate(
                second_part,
                (0.5, -4.7),
                ha="center",
                va="center",
                fontsize=value_font
            )

    # Show colorbar if not overall ranking with C bin only
    if norm is not None:
        scatter = plt.scatter(
            df_wafer[xkey] - 0.5,
            df_wafer[ykey] - 0.5,
            c=df_wafer[key],
            cmap=custom_cmap,
            norm=norm,
            s=1,
            edgecolor=[0.1] * 4
        )
        cbar = plt.colorbar(scatter, ax=ax, orientation="vertical")
        cbar.set_label(label_str)
        scatter.set_clim(
            _display_number(mn, median_order),
            _display_number(mx, median_order)
        )
        cbar.mappable.set_clim(
            _display_number(mn, median_order),
            _display_number(mx, median_order)
        )

    if grid:
        plt.grid()

    if is_ranking_overall:
        title_str = title + "\nOverall Ranking"
    else:
        if not np.isnan(median):
            stats_str = (
                f"\n median={round(median, rounding)}, "
                f"std(filtered)={round(std, rounding)},"
                f"std(all)={round(std_all, rounding)}"
            )
        else:
            stats_str = ""

        if filters is not None:
            if (
                isinstance(filters, dict)
                and ("A" in filters or "B" in filters)
            ):
                title_str = (
                    title
                    + f"\nname:{key} {measurement_unit}"
                    + (
                        stats_str if show_statistics and
                        not np.isnan(median) else ""
                    )
                )
            else:
                filter_str = ""
                if filter_condition is not None:
                    if isinstance(filter_condition, list):
                        filter_str = "\nfilter:" + ",".join(filter_condition)
                    else:
                        filter_str = "\nfilter:" + str(filter_condition)
                title_str = (
                    title
                    + f"\nname:{key} {measurement_unit}"
                    + filter_str
                    + (
                        stats_str if show_statistics and not np.isnan(median)
                        else ""
                    )
                )
        else:
            title_str = title + f"\n{key} {measurement_unit}" + \
                (stats_str if show_statistics and not np.isnan(median) else "")

    plt.axis("equal")
    plt.title(title_str)
    plt.xlabel(xkey)
    plt.ylabel(ykey)

    # ################## Only use for debugging
    # import os
    # if filename:
    #     folder_path = f"wafer_id_{wafer_id}"
    #     if not os.path.exists(folder_path):
    #         os.makedirs(folder_path)
    #     file_path = os.path.join(folder_path, filename + ".png")
    #     plt.savefig(file_path, dpi=300)
    #############################################

    plt.close()
    return fig


def _format_cell(x):
    if isinstance(x, float):
        return f"{x:.2f}"
    elif isinstance(x, np.ndarray) and x.size == 1:
        return f"{x[0]:.2f}"
    return str(x)


def plot_dataframe(df, filters, wafer_id=None):
    """TBC"""

    fig, ax = plt.subplots(figsize=(25, 15), dpi=300)
    # ax.axis('tight')
    ax.axis('off')

    # Apply formatting to the DataFrame
    formatted_df = df.map(_format_cell)
    the_table = ax.table(
        cellText=formatted_df.values,
        colLabels=formatted_df.columns,
        loc='center',
        cellLoc='center'
    )
    the_table.auto_set_font_size(False)
    the_table.set_fontsize(13)

    # Adjust the height and wrap text for the first row
    for col in range(len(formatted_df.columns)):
        the_table[0, col].set_height(0.03)
        the_table[0, col].get_text().set_text(
            '\n'.join(textwrap.wrap(formatted_df.columns[col], 20)))
        # Optional: Adjust font size for the first row if needed
        the_table[0, col].set_fontsize(10)

    # Convert df index to list of tuples for easy lookup
    df_index_as_list = list(formatted_df.index)

    for col_name, mask in filters.items():
        for index, value in mask.items():
            if not value:
                # Find position of the row index and column name, if present
                if index in df_index_as_list and col_name in df.columns:
                    # Adjust row position for header
                    row_pos = df_index_as_list.index(index) + 1
                    col_pos = df.columns.get_loc(col_name)
                    the_table._cells[(row_pos, col_pos)].set_facecolor('red')

    # ################# for debugging
    # import os
    # folder_path = f"wafer_id_{wafer_id}"
    # filename = "styled_dataframe.png"
    # if not os.path.exists(folder_path):
    #     os.makedirs(folder_path)
    # file_path = os.path.join(folder_path, filename)
    # plt.savefig(file_path)
    # #####################################

    plt.close()
    return fig


def plot_device_keys(
    device_infos,
    mask_filters_dict,
    filters_str,
    df_rank,
    wafer_id,
    dfs_has_data,
    wafer_plots
):
    """TBC"""

    # Plot individual device keys
    for device_info in device_infos:
        device_names = (
            [device_info["name"]] if isinstance(device_info["name"], str)
            else device_info["name"]
        )
        for device_name in device_names:
            if (
                device_info["analysis_type"] == "circuit"
                and "parameter_select" in device_info
            ):
                df_key = device_name + "_" + \
                    device_info["parameter_select"]["circuit_key"]
            elif device_info["analysis_type"] == "multi-devices":
                df_key = device_name + "_mean_" + device_info["value"]
            else:
                df_key = device_name + "_" + device_info["value"]

            multiple_filters = {}
            single_filter = None

            if (
                df_key
                + "_A" in mask_filters_dict or df_key
                + "_B" in mask_filters_dict
            ):
                # Multiple filters scenario
                if df_key + "_A" in mask_filters_dict:
                    multiple_filters["A"] = mask_filters_dict[df_key + "_A"]
                if df_key + "_B" in mask_filters_dict:
                    multiple_filters["B"] = mask_filters_dict[df_key + "_B"]
                filters_for_plot = multiple_filters
                filter_condition_for_plot = []
                if df_key + "_A" in filters_str:
                    filter_condition_for_plot.append(
                        filters_str[df_key + "_A"]
                    )
                if df_key + "_B" in filters_str:
                    filter_condition_for_plot.append(
                        filters_str[df_key + "_B"]
                    )
            else:
                # Single filter scenario
                if df_key in mask_filters_dict:
                    single_filter = mask_filters_dict[df_key]
                    filters_for_plot = [single_filter]
                else:
                    filters_for_plot = None
                filter_condition_for_plot = [filters_str.get(df_key, "")]

            fig_device = plot_wafer_map(
                df_rank,
                key=df_key,
                filename=df_key,
                filters=filters_for_plot,
                title=f"wafer: {wafer_id}",
                filter_condition=filter_condition_for_plot,
                df_has_data=(
                    dfs_has_data[df_key]
                    if df_key in dfs_has_data.keys() else None
                ),
                wafer_id=wafer_id,
            )
            wafer_plots[df_key] = fig_device
