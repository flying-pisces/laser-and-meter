import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse

import io
import re
import pandas as pd
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub import models
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
from maskhub.entities.testsite.utils import wafermap_to_coordinates
from sqlalchemy import or_
import math
import textwrap
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import cKDTree
import numpy as np
from matplotlib.colors import Normalize
import requests


# ########################## overall ranking functions #######################

def parse_id_expression(id_expr: str, max_len: int) -> list[int]:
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

        if (
            not (0 <= start < max_len)
            or not (0 <= end <= max_len)
            or start >= end
        ):
            raise ValueError(
                f"Invalid range: {id_expr}. Must be within 0 and "
                f"{max_len - 1}."
            )
        return list(range(start, end))

    id = int(id_expr)
    if not (0 <= id < max_len):
        raise ValueError(
            f"Invalid ID: {id}. Must be between 0 and {max_len - 1}."
        )
    return [id]


def extract_columns_by_id(
    wafer_df: pd.DataFrame,
    device_infos: list[dict],
    id_expr: str
) -> pd.DataFrame | pd.Series:
    """
    Extract specific columns from a DataFrame based on device information
    and an ID expression.
    """
    ids = parse_id_expression(id_expr, len(device_infos))
    df_keys = [
        f"{device_infos[i]['name']}_{device_infos[i]['value']}"
        for i in ids
    ]
    try:
        return wafer_df[df_keys[0]] if len(df_keys) == 1 else wafer_df[df_keys]
    except KeyError as e:
        missing_keys = [key for key in df_keys if key not in wafer_df.columns]
        raise ValueError(
            f"KeyError encountered: {e}. Missing columns for ID(s) "
            f"'{id_expr}': {missing_keys}. Available columns are: "
            f"{list(wafer_df.columns)}."
        )


def apply_function_str(
    function_str: str,
    wafer_df: pd.DataFrame,
    device_infos: list[dict]
) -> pd.Series:
    """
    Replace `a[id]` or `a[start:end]` in the function string with calls to
    `extract_columns_by_id` that return a Series or DataFrame.
    """
    def replace_with_function_call(match):
        id_expr = match.group(1)
        return (
            f"extract_columns_by_id(wafer_df, device_infos, '{id_expr}')"
        )

    result = re.sub(
        r'a\[(\d*:\d*|\d+)\]',
        replace_with_function_call,
        function_str
    )

    # Create a dictionary to serve as the execution namespace
    namespace = {
        'np': np,
        'pd': pd,
        'extract_columns_by_id': extract_columns_by_id,
        'wafer_df': wafer_df,
        'device_infos': device_infos
    }

    # Execute the code string within the namespace dictionary
    exec(result, namespace)

    return namespace['fom']

# ############################################################################


def _get_wafer_analyses(wafer_id: int,
                        run_ids: list[int],
                        names: list[str],
                        analyses: list,
                        value: str,
                        parameters=False):
    if analyses[0] == 'circuit_loss':
        analysis_meta = (
            models.Wafer.query
            .join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .join(models.Analysis, models.Analysis.die_id == models.Die.id)
            .filter(models.Analysis.function_name.in_(analyses))
            .filter(models.Run.id.in_(run_ids))
            .filter(models.Analysis.is_bad.is_(False))
            # change to true when we have flag mark functionality
            .filter(models.Analysis.is_por.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .filter(models.Wafer.id == wafer_id)
            .with_entities(
                models.Run.id,
                models.Die.x,
                models.Die.y,
                models.Analysis.output['circuit_name'],
                models.DeviceGroup.name,
                models.Analysis.output[value],
                *(models.Analysis.output[parameter] for parameter in parameters) if parameters is not None else ()
            )
        )
    else:
        analysis_meta = (
            models.Wafer.query
            .join(models.Die)
            .join(models.Measurement)
            .join(models.Run)
            .join(models.Device)
            .join(models.Cell)
            .join(models.device_device_group_association)
            .join(models.DeviceGroup)
            .join(models.measurement_analysis_association)
            .join(models.Analysis, models.measurement_analysis_association.c.analysis_id == models.Analysis.id)
            .filter(models.Analysis.function_name.in_(analyses))
            .filter(models.Run.id.in_(run_ids))
            .filter(models.Analysis.is_bad.is_(False))
            # change to true when we have flag mark functionality
            .filter(models.Analysis.is_por.is_(False))
            .filter(models.Analysis.is_latest.is_(True))
            .filter(or_(models.Cell.name.in_(names),
                        models.DeviceGroup.name.in_(names)))
            .filter(models.Wafer.id == wafer_id)
            .with_entities(
                models.Run.id,
                models.Die.x,
                models.Die.y,
                models.Cell.name,
                models.DeviceGroup.name,
                models.Analysis.output[value],
                *(models.Analysis.output[parameter] for parameter in parameters) if parameters is not None else ()
            )
        )
    return analysis_meta.all()


def _wafer_analysis_aggregation(wafer_id, run_ids, device_info,
                                parameter_keys=None):
    if not isinstance(device_info['name'], list):
        names = [device_info['name']]
    else:
        names = device_info['name']
    analysis_meta = _get_wafer_analyses(wafer_id=wafer_id,
                                        run_ids=run_ids,
                                        names=names,
                                        analyses=[device_info['analysis']],
                                        value=device_info['value'],
                                        parameters=parameter_keys)
    if not analysis_meta:
        raise LookupError("Could not find any analysis matching the criteria.")
    query_df = pd.DataFrame(analysis_meta,
                            columns=["run_id", "die_x", "die_y",
                                     "device_name", "device_group_name",
                                     device_info['value']] + (parameter_keys if parameter_keys is not None else [])
                            )
    return query_df


def _load_csv_as_dataframe(device_info):
    file_id = device_info['file_id']
    url = f"https://maskhub.psiquantum.com/api/v2/attachments/{file_id}/file"
    response = requests.get(url)
    if response.status_code == 200:
        content = response.content
        df = pd.read_csv(io.BytesIO(content))
        # print(f"CSV file {file_name} loaded successfully into DataFrame")
        return df
    else:
        # print(f"Failed to download CSV file {file_id}. HTTP Status Code: {response.status_code}")
        return None


def _get_wafer_testsite_dies(wafer_id: int) -> list:
    wafer_mask = (
        models.Mask.query.join(models.Cell)
        .join(models.Device)
        .join(models.Measurement)
        .join(models.Die)
        .join(models.Wafer)
        .filter(models.Wafer.id == wafer_id)
        .distinct()
        .first()
    )
    if wafer_mask is None:
        return None
    else:
        testsite = wafer_mask.testsite
        return wafermap_to_coordinates(testsite)


def _get_measurement_analysis_details(
    wafer_id: int,
    names: list[str],
    analysis_function_name: str,
    run_ids: list[int]
):
    device_level_measurements = (
        models.Die.query
        .join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Cell.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    die_level_measurements = (
        models.Die.query
        .join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.DeviceGroup.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    device_level_analyses = (
        models.Die.query
        .join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .join(models.measurement_analysis_association,
              models.measurement_analysis_association.c.measurement_id == models.Measurement.id)
        .join(models.Analysis, models.measurement_analysis_association.c.analysis_id == models.Analysis.id)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.Cell.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    die_level_analyses = (
        models.Die.query
        .join(models.Wafer)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Run)
        .join(models.Analysis, models.Die.id == models.Analysis.die_id)
        .filter(models.Wafer.id == wafer_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Run.id.in_(run_ids))
        .filter(models.DeviceGroup.name.in_(names))
        .with_entities(models.Die.x, models.Die.y)
        .distinct()
        .all()
    )

    measurement_dies = set(device_level_measurements + die_level_measurements)
    analyses_dies = set(device_level_analyses + die_level_analyses)

    all_dies = _get_wafer_testsite_dies(wafer_id)
    all_dies_df = pd.DataFrame(all_dies, columns=["x", "y"])
    if not measurement_dies:
        measurement_dies_df = pd.DataFrame(
            columns=["x", "y", "has_measurement"])
    else:
        measurement_dies_df = pd.DataFrame(measurement_dies)
        measurement_dies_df["has_measurement"] = True

    if not analyses_dies:
        analyses_dies_df = pd.DataFrame(columns=["x", "y", "has_analysis"])
    else:
        analyses_dies_df = pd.DataFrame(analyses_dies)
        analyses_dies_df["has_analysis"] = True

    measurement_with_all_df = all_dies_df.merge(
        measurement_dies_df, how="outer")
    measurement_with_all_df["has_measurement"] = measurement_with_all_df.has_measurement.fillna(
        False)
    df_has_data = measurement_with_all_df.merge(analyses_dies_df, how="outer")
    df_has_data["has_analysis"] = df_has_data.has_analysis.fillna(False)

    if analysis_function_name == 'circuit_loss':  # temp fix for circuit loss function
        df_has_data["has_measurement"] = True
        df_has_data["has_analysis"] = True
    return df_has_data


def _format_cell(x):
    if isinstance(x, float):
        return f"{x:.2f}"
    elif isinstance(x, np.ndarray) and x.size == 1:
        return f"{x[0]:.2f}"
    return str(x)


def _plot_dataframe(df, filters, wafer_id=None):
    fig, ax = plt.subplots(figsize=(25, 15), dpi=300)
    # ax.axis('tight')
    ax.axis('off')

    # Apply formatting to the DataFrame
    formatted_df = df.map(_format_cell)
    the_table = ax.table(cellText=formatted_df.values,
                         colLabels=formatted_df.columns, loc='center', cellLoc='center')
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


def _display_number(num, order):
    # if pd.notna(num):
    #     return 'x'
    if isinstance(num, (int, np.int32, np.int64)):
        return num
    elif isinstance(num, (float, np.float32, np.float64)) and abs(order) < 3:
        return f"{num:.2f}"
    elif isinstance(num, (float, np.float32, np.float64)) and abs(order) >= 3:
        return f"{num / 10 ** order:.2f}"
    else:
        return ''


def _plot_wafer_map(
    df_wafer,
    key,
    xkey='die_x',
    ykey='die_y',
    size=1,
    measurement_unit='',
    title='',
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
    wafer_id=None
):

    if cmap is None:
        cmap = 'Wistia'
    custom_cmap = plt.get_cmap(cmap)

    def c_norm(x):
        if pd.notna(x):
            return custom_cmap(norm(x))
        else:
            return 'r'

    fig, ax = plt.subplots(figsize=figsize)
    el = Ellipse((0, 0), 5 * 2, 5 * 2, fill=False,
                 color=[0.1] * 3 + [0.5], ls='--')
    ax.add_patch(el)

    is_ranking_overall = (key == 'ranking_overall')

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
                median_order) < 3 else 'x10^' + str(median_order)
        else:
            mn = mx = median = std = std_all = np.nan
            norm = None
            label_str = None
            median_order = 0
    else:
        # Single device wafer map
        def get_stats_mask():
            if filters is None:
                return pd.Series([True]*len(df_wafer), index=df_wafer.index)
            if isinstance(filters, dict) and ('A' in filters or 'B' in filters):
                # Multiple filters
                filter_A = filters.get('A', pd.Series(
                    [False]*len(df_wafer), index=df_wafer.index))
                return filter_A if filter_A.any() else pd.Series([True]*len(df_wafer), index=df_wafer.index)
            else:
                # Single filter scenario
                if isinstance(filters, list) and len(filters) > 0:
                    f = filters[0]
                    return f if f.any() else pd.Series([True]*len(df_wafer), index=df_wafer.index)
                else:
                    f = filters
                    if f is not None and f.any():
                        return f
                    else:
                        return pd.Series([True]*len(df_wafer), index=df_wafer.index)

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
            label_str = None if abs(
                median_order) < 3 else 'x10^' + str(median_order)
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
        die_bin = row.get('bin', 'C')
        fail_label = supp_info[idx] if supp_info is not None else ''
        val = row[key]

        if is_ranking_overall:
            # Overall Ranking Map
            # Bin A: colormap + green box
            # Bin B: colormap + purple box
            # Bin C: red fill, show failed keys, no colormap
            if die_bin == 'C':
                # Red fill, show failed keys
                rec = plt.Rectangle((die_x - 0.5, die_y - 0.5),
                                    size, size, fc='red', edgecolor='black')
                ax.add_patch(rec)
                ax.annotate(fail_label, (die_x - 0.4, die_y - 0.1),
                            fontsize=value_font, color='black')
            else:
                # Use colormap
                fc = c_norm(val) if pd.notna(val) else 'r'
                rec = plt.Rectangle((die_x - 0.5, die_y - 0.5),
                                    size, size, fc=fc, edgecolor='black')
                ax.add_patch(rec)
                # Add box
                if die_bin == 'A':
                    rec_box = plt.Rectangle((die_x - 0.5 + box_shift, die_y - 0.5 + box_shift), box_size, box_size,
                                            facecolor='none', edgecolor='green', linewidth=3)
                    ax.add_patch(rec_box)
                elif die_bin == 'B':
                    rec_box = plt.Rectangle((die_x - 0.5 + box_shift, die_y - 0.5 + box_shift), box_size, box_size,
                                            facecolor='none', edgecolor='purple', linewidth=3)
                    ax.add_patch(rec_box)
                # Show ranking as number
                if pd.notna(val):
                    ax.annotate(_display_number(val, median_order), (die_x - 0.4, die_y - 0.1),
                                fontsize=value_font, color='black')
                elif fail_label:
                    ax.annotate(fail_label, (die_x - 0.4, die_y - 0.1),
                                fontsize=value_font, color='black')

        else:
            # Single Device Wafer Map
            # Multiple filters: bin A=green box, bin C=red box, bin B=no box
            # Single filter: pass= no box, fail=red box
            # Always show value with colormap
            fc = c_norm(val) if pd.notna(val) else 'r'
            rec = plt.Rectangle((die_x - 0.5, die_y - 0.5),
                                size, size, fc=fc, edgecolor='black')
            ax.add_patch(rec)

            if isinstance(filters, dict) and ('A' in filters or 'B' in filters):
                # Multiple filters scenario
                if die_bin == 'A':
                    # green box
                    rec_box = plt.Rectangle((die_x - 0.5 + box_shift, die_y - 0.5 + box_shift), box_size, box_size,
                                            facecolor='none', edgecolor='green', linewidth=3)
                    ax.add_patch(rec_box)
                elif die_bin == 'C':
                    # red box
                    rec_box = plt.Rectangle((die_x - 0.5 + box_shift, die_y - 0.5 + box_shift), box_size, box_size,
                                            facecolor='none', edgecolor='red', linewidth=3)
                    ax.add_patch(rec_box)
                # bin B: no special box
            else:
                # Single filter
                if filters is not None:
                    if isinstance(filters, list):
                        single_filter = filters[0] if filters else None
                    else:
                        single_filter = filters
                    passed = single_filter[idx] if single_filter is not None else True
                else:
                    passed = True

                if not passed:
                    rec_box = plt.Rectangle((die_x - 0.5, die_y - 0.5), size, size,
                                            facecolor='none', edgecolor='red', linewidth=3)
                    ax.add_patch(rec_box)

            # Annotate value or failed label
            if pd.notna(val):
                ax.annotate(_display_number(val, median_order), (die_x - 0.4, die_y - 0.1),
                            fontsize=value_font)
            elif fail_label:
                ax.annotate(fail_label, (die_x - 0.4, die_y - 0.1),
                            fontsize=value_font, color='black')

    if df_has_data is not None:
        for idx, row in df_has_data.iterrows():
            if not row['has_measurement']:
                ax.annotate('MM', (row['x'] - 0.4, row['y'] - 0.1),
                            fontsize=value_font+2, color='black')
            elif not row['has_analysis']:
                ax.annotate('MA', (row['x'] - 0.4, row['y'] - 0.1),
                            fontsize=value_font+2, color='black')

    if annotate_map is not None:
        newline_count = annotate_map.count('\n')
        if newline_count < 4:
            ax.annotate(annotate_map, (-0.5, 4.7), ha='center',
                        va='center', fontsize=value_font)
        else:
            parts = annotate_map.split('\n')
            first_part = '\n'.join(parts[:4])
            second_part = '\n'.join(parts[4:])
            ax.annotate(first_part, (-0.5, 4.7), ha='center',
                        va='center', fontsize=value_font)
            ax.annotate(second_part, (0.5, -4.7), ha='center',
                        va='center', fontsize=value_font)

    # Show colorbar if not overall ranking with C bin only
    if norm is not None:
        scatter = plt.scatter(df_wafer[xkey] - 0.5, df_wafer[ykey] - 0.5,
                              c=df_wafer[key], cmap=custom_cmap, norm=norm, s=1, edgecolor=[0.1] * 4)
        cbar = plt.colorbar(scatter, ax=ax, orientation='vertical')
        cbar.set_label(label_str)
        scatter.set_clim(_display_number(mn, median_order),
                         _display_number(mx, median_order))
        cbar.mappable.set_clim(_display_number(mn, median_order),
                               _display_number(mx, median_order))

    if grid:
        plt.grid()

    if is_ranking_overall:
        title_str = (title + '\nOverall Ranking')
    else:
        if not np.isnan(median):
            stats_str = (f'\n median={round(median, rounding)}, std(filtered)={round(std, rounding)},' +
                         f'std(all)={round(std_all, rounding)}')
        else:
            stats_str = ''

        if filters is not None:
            if isinstance(filters, dict) and ('A' in filters or 'B' in filters):
                title_str = (title + f'\nname:{key} {measurement_unit}' +
                             (stats_str if show_statistics and not np.isnan(median) else ''))
            else:
                filter_str = ''
                if filter_condition is not None:
                    if isinstance(filter_condition, list):
                        filter_str = '\nfilter:' + ','.join(filter_condition)
                    else:
                        filter_str = '\nfilter:' + str(filter_condition)
                title_str = (title + f'\nname:{key} {measurement_unit}' + filter_str +
                             (stats_str if show_statistics and not np.isnan(median) else ''))
        else:
            title_str = (title + f'\n{key} {measurement_unit}' +
                         (stats_str if show_statistics and not np.isnan(median) else ''))

    plt.axis('equal')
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


def _wafer_position_scaled(
    row,
    device_x,
    device_y,
    die_length_x,
    die_length_y,
):
    x = row['die_x'] - 0.5 + float(device_x) / die_length_x
    y = row['die_y'] - 0.5 + float(device_y) / die_length_y
    return x, y


def _interpolate_or_extrapolate(points, values, x, y):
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


def _get_screening_report_contents(ranking_df: pd.DataFrame, filters: dict) -> io.BytesIO:
    styled_df = ranking_df.style.apply(
        lambda x: _highlight_ranked_cells(x, filters), axis=None)
    content_bytes = io.BytesIO()
    styled_df.to_excel(content_bytes, engine='openpyxl')
    return content_bytes


def _highlight_ranked_cells(ranking_df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    color = "background-color: red"
    # Create an empty styling DataFrame with the same shape as ranking_df
    expanding_df = pd.DataFrame("", index=ranking_df.index, columns=ranking_df.columns)

    for key, mask in filters.items():
        # Only proceed if the key is actually a column in ranking_df
        if key in ranking_df.columns:
            # Ensure mask is a Series aligned with ranking_df
            if not isinstance(mask, pd.Series):
                mask = pd.Series(mask, index=ranking_df.index)

            # Map True/False to style strings
            expanding_df[key] = mask.map({True: "", False: color})

    return expanding_df


def circuit_screening(
    wafer_id: int,
    run_ids: list[int] = [40351, 40836, 40830, 41937, 40418],
    subdie_name: str = "HSPS",
    overall_fom: str | None = None,
    device_infos=None,
):
    """
    The main routine. Takes electrical and optical measurement data from the
    wafer, and sort the performance of each die based on the circuit to build.
    Provide the ranking of the die with respect to the circuit and individual
    devices.

    Args:
        wafer_id : wafer ID for die screening.
        run_ids : run IDs corresponding to the wafer.
        device_infos : list contains dictionary of devices' information
            for screening.
        subdie_name: name of the subdie under screening.

    Returns:
        The screening results for specific circuits on the wafer.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                # dataframe after applying post-processing function and
                filtering 'df': pandas.dataframe,
            }

        :code:`meta`: ::

            {
                # raw analysis data of all devices in circuit without
                postprocessing 'df_combined': pandas.dataframe,
            }

    Owner:
        Zhetao Jia (zjia@psiquantum.com)
    """

    if device_infos is None:
        device_infos = [
            {
                "is_device_name": True,
                "name": "WG_CBAND_RING_DB_DIG2_TCRYO",
                "analysis": "ring_bs",
                "value": "w0_THz",
                "function": "round(299_792_458/x/1e3-1560.61, 3)",
                "filter": "x < -0.5 and x > -3",
                "sort_direction": "maximize",
                "analysis_type": "default",
                "interp_info": {'test': [21496.171, 28349.516],
                                'circuit': [5751, 26956],
                                'die_length_x': 25_790,
                                'die_length_y': 32_790},
                "priority": 1,
            },
            {
                "is_device_name": True,
                "name": ["HRD_RING_APOG"],
                "analysis": "EO_resonance_shift",
                "value": "P_pi",
                "function": None,
                "filter": None,
                "sort_direction": "minimize",
                "analysis_type": "default",
                "parameter_select": {'optical_in': 1, 'optical_out': 4},
            },
        ]
    dfs = []
    dfs_optical_electrical = []
    dfs_multidevices = {}
    dfs_EO = []
    dfs_has_data = {}

    for device_info in device_infos:
        if 'run_ids' in device_info:
            run_ids_f = device_info['run_ids']
        else:
            run_ids_f = run_ids
        if device_info['analysis_type'] == 'default' and 'parameter_select' not in device_info:
            df = _wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            name_str = 'device_name' if device_info['is_device_name'] else 'device_group_name'
            df_simple = df[["die_x", "die_y", name_str, device_info['value']]]
            df_simple = df_simple.drop_duplicates(
                subset=[col for col in df_simple.columns if col != device_info['value']], keep='last')
            df_die = df_simple.pivot(
                index=['die_x', 'die_y'], columns=name_str, values=device_info['value'])
            df_die.columns = ['%s_%s' % (col, device_info['value'])
                              for col in df_die.columns]
            column_name = df_die.columns[0]
            dfs_optical_electrical.append(df_simple)
            dfs.append(df_die)

        elif device_info['analysis_type'] == 'default' and 'parameter_select' in device_info:
            parameter_keys = list(device_info['parameter_select'].keys())
            df = _wafer_analysis_aggregation(
                wafer_id, run_ids_f, device_info, parameter_keys=parameter_keys)
            name_str = 'device_name' if device_info['is_device_name'] else 'device_group_name'
            df_simple = df[
                ['die_x', 'die_y', name_str, device_info['value']] + parameter_keys]

            df_reshaped = (df_simple.apply(
                lambda x: pd.Series(
                    zip(*[x[device_info['value']]] + [x[param] for param in parameter_keys])), axis=1)
                .stack().reset_index(level=1, drop=True).apply(pd.Series))
            df_reshaped.columns = [device_info['value']] + parameter_keys
            df_reshaped = df_reshaped.join(
                df.drop([device_info['value']] + parameter_keys, axis=1), how='left')

            # Applying the filter to keep only rows where all key-value pairs match
            for key, value in device_info['parameter_select'].items():
                if type(value) is float:
                    df_reshaped = df_reshaped[np.isclose(df_reshaped[key].astype(float), value)]
                else:
                    df_reshaped = df_reshaped[df_reshaped[key] == value]

            df_IO = df_reshaped.drop(columns=parameter_keys)
            if not device_info['is_device_name']:  # remove duplicated device names
                df_IO = df_IO.drop(columns="device_name")
            df_IO = df_IO.drop_duplicates(subset=[col for col in df_IO.columns if col != device_info['value']
                                          and col != 'device_group_name' and col != 'run_id'], keep='last')
            # TODO: add a flag when having multiple measurements
            df_params = df_IO.pivot(index=['die_x', 'die_y'], columns=name_str, values=[
                                    device_info['value']])

            df_params.columns = [
                f'{col[1]}_{col[0]}' for col in df_params.columns
            ]
            column_name = df_params.columns[0]
            df_params = df_params.reindex(sorted(df_params.columns), axis=1)
            df_params = df_params.sort_index(axis=1)
            dfs_EO.append(df_simple)
            dfs.append(df_params)

        elif device_info['analysis_type'] == 'multi-devices' and 'parameter_select' not in device_info:
            df = _wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            df_simple = df[["die_x", "die_y", "device_name",
                            "device_group_name", device_info['value']]]
            # df_devicegroup = {name: df_simple[df_simple["device_group_name"] == name] for name in device_info['name']}
            device_names = [device_info['name']] if type(
                device_info['name']) is not list else device_info['name']
            df_devicegroup = {
                name: df_simple[df_simple["device_group_name"] == name] for name in device_names}
            df = df.groupby(['die_x', 'die_y', 'device_group_name']).agg(
                mean=(device_info['value'], 'mean'),
                std=(device_info['value'], 'std'),
            ).reset_index()
            df_reshaped = df.pivot(
                index=['die_x', 'die_y'], columns='device_group_name', values=['mean', 'std'])
            df_reshaped.columns = [
                f'{col[1]}_{col[0]}_{device_info["value"]}'
                for col in df_reshaped.columns
            ]
            df_reshaped = df_reshaped.reindex(
                sorted(df_reshaped.columns), axis=1)
            df_reshaped = df_reshaped.sort_index(axis=1)

            for name, df in df_devicegroup.items():
                df = df.drop_duplicates(subset=df.columns.difference([device_info['value']]))
                df_multi = df.pivot(
                    index=['die_x', 'die_y'], columns='device_name', values=device_info['value'])
                df_multi.columns = ['%s_%s' % (
                    col, device_info['value']) for col in df_multi.columns]
                dfs_multidevices[name + '_' + device_info['value']] = df_multi
            column_name = df_multi.columns[0]
            dfs.append(df_reshaped)

        elif device_info['analysis_type'] == 'multi-devices' and 'parameter_select' in device_info:
            parameter_keys = list(device_info['parameter_select'].keys())
            df = _wafer_analysis_aggregation(
                wafer_id, run_ids_f, device_info, parameter_keys=parameter_keys)
            df_simple = df[["die_x", "die_y", "device_name", "device_group_name", device_info['value']]
                           + parameter_keys]
            device_names = [device_info['name']] if type(
                device_info['name']) is not list else device_info['name']

            df_reshaped_temp = (df_simple.apply(
                lambda x: pd.Series(
                    zip(*[x[device_info['value']]] + [x[param] for param in parameter_keys])), axis=1)
                .stack().reset_index(level=1, drop=True).apply(pd.Series))
            df_reshaped_temp.columns = [device_info['value']] + parameter_keys
            df_reshaped_temp = df_reshaped_temp.join(
                df.drop([device_info['value']] + parameter_keys, axis=1), how='left')

            # Applying the filter to keep only rows where all key-value pairs match
            for key, value in device_info['parameter_select'].items():
                df_reshaped_temp = df_reshaped_temp[df_reshaped_temp[key].astype(
                    float) == float(value)]
            df_devicegroup = {
                name: df_simple[df_simple["device_group_name"] == name] for name in device_names}
            df = df_reshaped_temp.groupby(['die_x', 'die_y', 'device_group_name']).agg(
                mean=(device_info['value'], 'mean'),
                std=(device_info['value'], 'std'),
            ).reset_index()
            df_reshaped = df.pivot(
                index=['die_x', 'die_y'], columns='device_group_name', values=['mean', 'std'])
            df_reshaped.columns = [
                f'{col[1]}_{col[0]}_{device_info["value"]}'
                for col in df_reshaped.columns
            ]
            df_reshaped = df_reshaped.reindex(
                sorted(df_reshaped.columns), axis=1)
            df_reshaped = df_reshaped.sort_index(axis=1)

            columns_to_explode = list(
                device_info['parameter_select'].keys()) + [device_info['value']]
            for name, df in df_devicegroup.items():
                df_exploded = df.explode(columns_to_explode, ignore_index=True)
                df_exploded.reset_index(drop=True, inplace=True)
                for param, value in device_info['parameter_select'].items():
                    if isinstance(value, list):
                        df_filtered = df_exploded.loc[df_exploded[param].isin(
                            value)]
                    else:
                        df_filtered = df_exploded.loc[df_exploded[param] == value]
                df_multi = df_filtered.pivot_table(index=['die_x', 'die_y'],
                                                   columns='device_name',
                                                   values=device_info['value'],
                                                   aggfunc='first')

                df_multi.columns = [
                    f"{col}_{device_info['value']}" for col in df_multi.columns]
                dfs_multidevices[name + '_' + device_info['value']] = df_multi
            column_name = df_multi.columns[0]
            dfs.append(df_reshaped)

        elif device_info['analysis_type'] == 'circuit':
            df = _wafer_analysis_aggregation(wafer_id, run_ids_f, device_info)
            df_simple = df[["die_x", "die_y", "device_name", device_info['value']]]
            df_simple = df_simple[df_simple['device_name'] == device_info['name'][0]]

            if 'parameter_select' in device_info:
                df_simple[device_info['value']] = df_simple[device_info['value']].apply(
                    lambda x: x[device_info['parameter_select']['circuit_key']]
                )
                df_simple = df_simple.drop_duplicates(
                    subset=[col for col in df_simple.columns if col != device_info['value']],
                    keep='last'
                )
                df_die = df_simple.pivot(
                    index=['die_x', 'die_y'],
                    columns='device_name',
                    values=device_info['value']
                )
                df_die.columns = ['%s_%s' % (device_info['name'][0], device_info['parameter_select']['circuit_key'])]
            else:
                # Without parameter_select, simply keep the value and rename the column to the device name
                df_simple = df_simple.drop_duplicates(
                    subset=[col for col in df_simple.columns if col != device_info['value']],
                    keep='last'
                )
                df_die = df_simple.pivot(
                    index=['die_x', 'die_y'],
                    columns='device_name',
                    values=device_info['value']
                )
                df_die.columns = ['%s_%s' % (device_info['name'][0], device_info['value'])]
            dfs.append(df_die)

        elif device_info['analysis_type'] == 'imported':
            df = _load_csv_as_dataframe(device_info)
            name_str = device_info['name'] + '_' + device_info['value']
            df_simple = df[["die_x", "die_y", name_str]]
            df_imported = df_simple.set_index(['die_x', 'die_y'])
            dfs.append(df_imported)

        device_name_list = [device_info['name']] if type(
            device_info['name']) is not list else device_info['name']
        if device_info['analysis_type'] != 'imported' and device_info['analysis_type'] != 'circuit':
            dfs_has_data[column_name] = _get_measurement_analysis_details(
                wafer_id=wafer_id,
                run_ids=run_ids_f,
                names=device_name_list,
                analysis_function_name=device_info['analysis'],
            )
    df_combined = dfs[0].join(dfs[1:], how='outer')
    df_combined = df_combined.round(4)
    df_processed = df_combined.copy()
    df_processed.reset_index(inplace=True)
    # Rename the columns
    df_processed.columns = ['die_x', 'die_y'] + df_processed.columns[2:].tolist()
    # Sort by 'die_x' and then by 'die_y'
    df_processed.sort_values(by=['die_x', 'die_y'], inplace=True)
    df_processed.reset_index(drop=True, inplace=True)

    for device_info in device_infos:
        if 'interp_info' in device_info:
            interp_info = device_info['interp_info']
            df_key = device_info['name'] + '_' + device_info['value']
            test_values = df_processed[df_key].to_numpy()
            df_processed[df_key + '_wo_interp'] = df_processed[df_key]

            def test_position_in_wafer(row):
                return _wafer_position_scaled(row,
                                              die_length_x=interp_info['die_length_x'],
                                              die_length_y=interp_info['die_length_y'],
                                              device_x=interp_info['test'][0],
                                              device_y=interp_info['test'][1])

            test_coordinates = df_processed.apply(
                test_position_in_wafer, axis=1, result_type='expand').to_numpy()

            def circuit_position_in_wafer(row):
                return _wafer_position_scaled(row,
                                              die_length_x=interp_info['die_length_x'],
                                              die_length_y=interp_info['die_length_y'],
                                              device_x=interp_info['circuit'][0],
                                              device_y=interp_info['circuit'][1])

            circuit_coordinates = df_processed.apply(
                circuit_position_in_wafer, axis=1, result_type='expand').to_numpy()
            df_processed[df_key] = [_interpolate_or_extrapolate(points=test_coordinates,
                                                                values=test_values,
                                                                x=circuit_x, y=circuit_y)
                                    for circuit_x, circuit_y in circuit_coordinates]

    mask_filters = pd.Series(
        [True] * len(df_processed), index=df_processed.index)
    mask_filters_A = None
    mask_filters_B = None

    filters_str = {}
    mask_filters_dict = {}

    for device_info in device_infos:
        device_names = [device_info['name']] if not isinstance(
            device_info['name'], list) else device_info['name']
        for device_name in device_names:
            if device_info['analysis_type'] == 'multi-devices':
                df_key = device_name + '_mean_' + device_info['value']
            else:
                df_key = device_name + '_' + device_info['value']
            # Apply postprocessing functions
            if device_info.get('function') is not None:
                def post_func(x):
                    return eval(device_info['function'])

                df_processed[df_key] = df_processed[df_key].apply(post_func)

            # Process filters
            device_filter = device_info.get('filter')
            if device_filter is not None:
                if isinstance(device_filter, list):
                    # device_filter is a list of [filter_A_function, filter_B_function]
                    if len(device_filter) != 2:
                        raise ValueError(
                            "Filter list must contain exactly two elements.")
                    filter_A_function, filter_B_function = device_filter
                    # Process filter_A_function
                    std_filter = re.match(r'(\d+)sigma', filter_A_function)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_A_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:
                        def filter_A_func(x):
                            return eval(filter_A_function)

                    mask_A = df_processed[df_key].apply(filter_A_func)
                    if mask_filters_A is None:
                        mask_filters_A = mask_A
                    else:
                        mask_filters_A &= mask_A
                    # Process filter_B_function
                    std_filter = re.match(r'(\d+)sigma', filter_B_function)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_B_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:
                        def filter_B_func(x):
                            return eval(filter_B_function)
                    mask_B = df_processed[df_key].apply(filter_B_func)
                    if mask_filters_B is None:
                        mask_filters_B = mask_B
                    else:
                        mask_filters_B &= mask_B
                    # Store individual masks
                    mask_filters_dict[df_key + '_A'] = mask_A
                    mask_filters_dict[df_key + '_B'] = mask_B
                    filters_str[df_key + '_A'] = filter_A_function
                    filters_str[df_key + '_B'] = filter_B_function
                elif isinstance(device_filter, str):
                    # device_filter is a single filter function
                    std_filter = re.match(r'(\d+)sigma', device_filter)
                    if std_filter:
                        sigma_val = int(std_filter.group(1))
                        mean = df_processed[df_key].mean()
                        std = df_processed[df_key].std()

                        def filter_func(x):
                            return abs(x - mean) <= sigma_val * std
                    else:
                        def filter_func(x):
                            return eval(device_filter)
                    if device_info['analysis_type'] == 'multi-devices':
                        if 'pass_missing_dies' in device_info and device_info['pass_missing_dies']:
                            multidevice_mask = dfs_multidevices[device_name + '_' + device_info['value']].apply(
                                lambda row: all(filter_func(column_value) | pd.isna(column_value) for column_value in row), axis=1)
                        else:
                            multidevice_mask = dfs_multidevices[device_name + '_' + device_info['value']].apply(
                                lambda row: all(filter_func(column_value) for column_value in row), axis=1)
                        mask = df_processed.apply(
                            lambda row: multidevice_mask.get((row['die_x'], row['die_y']), False), axis=1
                        )
                    else:
                        mask = df_processed[df_key].apply(filter_func)
                    mask_filters &= mask
                    # Store individual masks
                    mask_filters_dict[df_key] = mask
                    filters_str[df_key] = device_filter
                else:
                    raise ValueError(
                        "device_info['filter'] must be a string or a list with two elements.")

    # Handle cases where mask_filters_A or mask_filters_B are None
    if mask_filters_A is None:
        mask_filters_A = pd.Series(
            [True] * len(df_processed), index=df_processed.index)
    if mask_filters_B is None:
        mask_filters_B = pd.Series(
            [True] * len(df_processed), index=df_processed.index)

    # Binning
    mask_bin_A = mask_filters & mask_filters_A
    mask_bin_B = mask_filters & mask_filters_B & (~mask_filters_A)
    mask_bin_C = ~ (mask_bin_A | mask_bin_B)

    df_processed['bin'] = ''
    df_processed.loc[mask_bin_A, 'bin'] = 'A'
    df_processed.loc[mask_bin_B, 'bin'] = 'B'
    df_processed.loc[mask_bin_C, 'bin'] = 'C'

    # Assign bin priorities
    bin_priority_map = {'A': 1, 'B': 2, 'C': 3}
    df_processed['bin_priority'] = df_processed['bin'].map(bin_priority_map)

    df_rank = df_processed.copy()

    # Device-based rankings (only for dies that pass the filters, i.e., in bin 'A' or 'B')
    for device_info in device_infos:
        if device_info['sort_direction'] is not None:
            device_names = [device_info['name']] if isinstance(
                device_info['name'], str) else device_info['name']
            for device_name in device_names:
                if device_info['analysis_type'] == 'circuit':
                    if 'parameter_select' in device_info:
                        df_key = device_name + '_' + \
                            device_info['parameter_select']['circuit_key']
                    else:
                        df_key = device_name + '_' + device_info['value']
                else:
                    df_key = device_name + '_' + device_info['value']
                is_ascending = device_info['sort_direction'] == 'minimize'
                rank_col_name = f"ranking_{df_key}"

                # Only rank dies that satisfy either filter_B or filter (i.e., in bin 'A' or 'B')
                mask = mask_bin_A | mask_bin_B
                temp_series = df_processed[df_key].where(mask)
                ranked_series = temp_series.rank(
                    ascending=is_ascending, method='min', na_option='keep')

                # Insert the ranking column into df_rank
                original_col_pos = df_rank.columns.get_loc(df_key)
                df_rank.insert(loc=original_col_pos + 1,
                               column=rank_col_name, value=ranked_series)

    # Find ranking_key and ranking_direction for overall ranking
    ranking_key = None
    ranking_direction = True
    for device_info in device_infos:
        if 'priority' in device_info and device_info['priority'] == 1:
            device_names = [device_info['name']] if isinstance(
                device_info['name'], str) else device_info['name']
            for device_name in device_names:
                if device_info['analysis_type'] == 'circuit' and 'parameter_select' in device_info:
                    ranking_key = device_name + '_' + \
                        device_info['parameter_select']['circuit_key']
                else:
                    ranking_key = device_name + '_' + device_info['value']
                ranking_direction = device_info['sort_direction'] == 'minimize'
            break

    # ######################## overall ranking ##############################

    fom_name = None
    # Overall ranking including bin information
    if ranking_key is not None and overall_fom is None:
        df_processed['unique_id'] = df_processed.index
        df_sorted = df_processed.sort_values(
            by=['bin_priority', ranking_key],
            ascending=[True, ranking_direction]
        ).reset_index(drop=True)
        df_sorted['ranking_overall'] = df_sorted.index + 1
        df_rank = df_rank.merge(
            df_sorted[['unique_id', 'ranking_overall']],
            left_on=df_rank.index,
            right_on='unique_id',
            how='left'
        )
        df_rank.drop(columns=['unique_id'], inplace=True)
    elif overall_fom:
        fom_series = apply_function_str(
            overall_fom["function"],
            df_rank,
            device_infos
        )

        rank_binA = fom_series[df_rank['bin_priority'] == 1].rank(method='dense')
        rank_binB = fom_series[df_rank['bin_priority'] == 2].rank(method='dense')
        ranked_series = pd.Series(np.nan, index=df_rank.index)  # default to NaN
        ranked_series.loc[df_rank['bin_priority'] == 1] = rank_binA
        if not rank_binA.empty:
            offset = rank_binA.max()
        else:
            offset = 0
        ranked_series.loc[df_rank['bin_priority'] == 2] = rank_binB + offset
        ranked_series = ranked_series.astype('Int64')

        fom_name = (
            overall_fom["name"] if "name" in overall_fom else "overall_fom"
        )
        df_rank[fom_name] = fom_series
        df_rank["ranking_overall"] = ranked_series
    else:
        print(
            "No device with priority==1 or no overall_fom setting found for "
            "overall ranking."
        )
    # ########################################################################

    # Identifying dies that failed the filters
    failed_keys = [''] * len(df_processed)
    filter_keys = []
    filters_dict = {}

    # Assign filter keys (e.g., 'a', 'b', 'c') to each filter in mask_filters_dict
    i_key = 0
    for (filter_name, mask_filter) in mask_filters_dict.items():
        if not (filter_name.endswith('_A')):
            filter_key = chr(ord('a') + i_key)
            filter_keys.append(filter_key)
            filters_dict[filter_key] = (filter_name, mask_filter)
            i_key += 1

    # For each die, check which filters it failed
    for i_die in range(len(df_processed)):
        failed_filter_keys = ''
        for filter_key, (filter_name, mask_filter) in filters_dict.items():
            if not mask_filter[i_die]:
                failed_filter_keys += filter_key
        failed_keys[i_die] = failed_filter_keys

    # Generate device map for plotting
    device_map = ''
    for filter_key, (filter_name, _) in filters_dict.items():
        device_map += f"{filter_key}: {filter_name}\n"
    device_map = device_map.strip()
    supp_info = failed_keys if any(failed_keys) else None

    # Plot wafer maps
    wafer_plots = {}

    # Plot overall ranking wafer map
    fig_ranking_overall = _plot_wafer_map(
        df_rank,
        key='ranking_overall',
        supp_info=supp_info,
        filename='ranking_overall',
        title=f"Wafer: {wafer_id}, Subdie: {subdie_name}",
        show_statistics=False,
        annotate_map=device_map,
        wafer_id=wafer_id
    )
    wafer_plots['ranking_overall'] = fig_ranking_overall

    if fom_name:
        fig_overall_fom = _plot_wafer_map(
            df_rank,
            key=fom_name,
            supp_info=supp_info,
            filename=fom_name,
            title=f"wafer:{wafer_id}, subdie:{subdie_name}",
            show_statistics=False,
            annotate_map=device_map,
            wafer_id=wafer_id
        )
        wafer_plots[fom_name] = fig_overall_fom

    # Plot data frame
    fig_dataframe = _plot_dataframe(
        df_rank, filters=mask_filters_dict, wafer_id=wafer_id
    )
    wafer_plots['summary'] = fig_dataframe

    # Plot individual device keys
    for device_info in device_infos:
        device_names = [device_info['name']] if isinstance(
            device_info['name'], str) else device_info['name']
        for device_name in device_names:
            if device_info['analysis_type'] == 'circuit' and 'parameter_select' in device_info:
                df_key = device_name + '_' + \
                    device_info['parameter_select']['circuit_key']
            elif device_info['analysis_type'] == 'multi-devices':
                df_key = device_name + '_mean_' + device_info['value']
            else:
                df_key = device_name + '_' + device_info['value']

            multiple_filters = {}
            single_filter = None

            if df_key + '_A' in mask_filters_dict or df_key + '_B' in mask_filters_dict:
                # Multiple filters scenario
                if df_key + '_A' in mask_filters_dict:
                    multiple_filters['A'] = mask_filters_dict[df_key + '_A']
                if df_key + '_B' in mask_filters_dict:
                    multiple_filters['B'] = mask_filters_dict[df_key + '_B']
                filters_for_plot = multiple_filters
                filter_condition_for_plot = []
                if df_key + '_A' in filters_str:
                    filter_condition_for_plot.append(
                        filters_str[df_key + '_A'])
                if df_key + '_B' in filters_str:
                    filter_condition_for_plot.append(
                        filters_str[df_key + '_B'])
            else:
                # Single filter scenario
                if df_key in mask_filters_dict:
                    single_filter = mask_filters_dict[df_key]
                    filters_for_plot = [single_filter]
                else:
                    filters_for_plot = None
                filter_condition_for_plot = [filters_str.get(df_key, '')]

            fig_device = _plot_wafer_map(
                df_rank,
                key=df_key,
                filename=df_key,
                filters=filters_for_plot,
                title=f"wafer: {wafer_id}",
                filter_condition=filter_condition_for_plot,
                df_has_data=dfs_has_data[df_key] if df_key in dfs_has_data.keys(
                ) else None,
                wafer_id=wafer_id
            )
            wafer_plots[df_key] = fig_device

    # add all results in multi-device group
    for device_group, df in dfs_multidevices.items():
        df.reset_index(inplace=True)
        df_rank = pd.merge(df_rank, df, on=['die_x', 'die_y'], how='outer')

    return AnalysisFunctionOutput(
        output={
            "df": df_rank.replace(np.nan, None).to_dict(orient='list'),
            "subdie_name": subdie_name
        },
        meta={
            "df_combined": df_combined.replace(np.nan, None)
            .to_dict(orient='list')
        },
        summary_plot=matplotlib_fig_to_png(fig_ranking_overall),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(wafer_plots),
        wafer_id=wafer_id,
        report_contents=_get_screening_report_contents(
            df_rank,
            mask_filters_dict
        )
    )
