import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
import ast
from maskhub.analysis_functions.die.utils import (
    _get_drilldown_heuristics,
    _get_yield_fig,
)

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)


def _get_cell_metadata(device_id: str, mask_id: int):
    """
    device dimension metadata

    Args:
        device_id:
        mask_id:

    Returns:
        cell metadata
    """
    cell = (
        models.Cell.query.join(models.Mask)
        .filter(models.Mask.id == mask_id)
        .filter(models.Cell.name == device_id)
        .one()
    )
    return cell.meta


def _get_analysis_dataframe(analysis):
    df = pd.DataFrame(analysis.output, index=[0])
    measurement = models.Measurement.query.get(analysis.measurement_id)
    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    test_meta = measurement.test_meta
    temperature_k = test_meta["test_run"]["temperature_k"]
    subdie = test_meta["test_run"]["subdie"]
    df["mask_id"] = mask_id
    df["subdie"] = subdie
    df["measurement_id"] = measurement.id
    df["measurement_type_name"] = measurement.type
    df["device_id"] = device_id
    df["temperature_k"] = temperature_k
    # Check if 'analysis_group_by' is in test_meta['test_run']
    cell_meta = _get_cell_metadata(device_id, mask_id)
    if "analysis_group_by" in cell_meta:
        params_dict = ast.literal_eval(
            cell_meta["analysis_group_by"].replace("nan", "None")
        )
    else:
        params_dict = ast.literal_eval(cell_meta["Parameters"].replace("nan", "None"))
    keys = list(params_dict.keys())
    # cell_meta = _get_cell_metadata(device_id, mask_id)
    # params_dict = ast.literal_eval(cell_meta["Parameters"])
    # keys = list(params_dict.keys())
    df_meta = pd.DataFrame(cell_meta, index=[0])
    df_meta["measurement_id"] = analysis.measurement_id
    keys = ["measurement_id", "device_group_id"] + keys
    valid_keys = [key for key in keys if key in df_meta.columns]
    df_meta = df_meta[valid_keys]

    return df, df_meta


def _get_da1_data(analyses):
    df_list = []
    df_meta_list = []

    for analysis in analyses:
        df, df_meta = _get_analysis_dataframe(analysis)
        df_list.append(df)
        df_meta_list.append(df_meta)
    df = pd.concat(df_list, axis=0)
    df_meta = pd.concat(df_meta_list, axis=0)
    df_merged = pd.merge(df, df_meta, on="measurement_id", how="inner")
    # Start with an empty group_by_list
    group_by_list = []

    # Add 'subdie' to group_by_list only if all values in 'subdie' are not null
    if df_merged["subdie"].notna().all():
        group_by_list.append("subdie")

    # Add the rest of the columns from df_meta, except 'measurement_id'
    group_by_list += [col for col in df_meta.columns if col != "measurement_id"]
    # group_by_list = ["subdie"] + list(df_meta.columns)

    return df_merged, group_by_list


def _get_da1_analyses(dataset_id, die_x, die_y, wafer_name, function_name):
    analyses = (
        models.Analysis.query.join(
            models.Measurement, models.Analysis.measurement_id == models.Measurement.id
        )
        .join(models.Device)
        .join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        )
        .join(
            models.DeviceGroup,
            models.DeviceGroup.id
            == models.device_device_group_association.c.device_group_id,
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .filter(models.Analysis.is_bad == False)  # noqa
        .filter(models.Analysis.is_latest == True)  # noqa
        .filter(models.Analysis.function_name == function_name)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .all()
    )
    return analyses


def _calculate_stats(col):
    col_mean = col.mean()
    col_std = col.std(ddof=0)
    col_std_r_mean_pct = (col_std / col_mean) * 100
    col_max_min_r_mean_pct = ((col.max() - col.min()) / col.mean()) * 100

    return col_mean, col_std, col_std_r_mean_pct, col_max_min_r_mean_pct


def _get_IVda2_stats(da1_IV_group):
    df_da2_foms_IV = pd.DataFrame()

    num_devices = da1_IV_group["device_id"].size
    df_da2_foms_IV["num_devices"] = [num_devices]

    col = da1_IV_group["resistance_sc_ohm"]
    (
        df_da2_foms_IV["resistance_sc_ohm_mean"],
        df_da2_foms_IV["resistance_sc_ohm_std"],
        df_da2_foms_IV["resistance_sc_ohm_std_r_mean_pct"],
        df_da2_foms_IV["resistance_sc_ohm_range_r_mean_pct"],
    ) = map(lambda x: [x], _calculate_stats(col))

    col = da1_IV_group["resistance_bounded_sc_ohm"]
    (
        df_da2_foms_IV["resistance_bounded_sc_ohm_mean"],
        df_da2_foms_IV["resistance_bounded_sc_ohm_std"],
        df_da2_foms_IV["resistance_bounded_sc_ohm_std_r_mean_pct"],
        df_da2_foms_IV["resistance_bounded_sc_ohm_range_r_mean_pct"],
    ) = map(lambda x: [x], _calculate_stats(col))

    col = da1_IV_group["resistance_at_test_points"]
    (
        df_da2_foms_IV["resistance_at_test_points_mean"],
        df_da2_foms_IV["resistance_at_test_points_std"],
        df_da2_foms_IV["resistance_at_test_points_std_r_mean_pct"],
        df_da2_foms_IV["resistance_at_test_points_range_r_mean_pct"],
    ) = map(lambda x: [x], _calculate_stats(col))

    # df_da2_foms_IV['device_group_name'] = da1_IV_group["device_group_id"]

    return df_da2_foms_IV


def _process_group(name, group, groupby):
    """
    Process an individual group from the dataframe based on given groupby criteria.

    Parameters:
    - name: The name of the group,
    which could be a tuple if multiple columns are used for grouping.
    - group: The subset of the dataframe corresponding to this group.
    - groupby: The columns used for grouping.

    Returns:
    - A processed dataframe for the group with the group name info added as columns.
    """

    # Generate stats for the current group
    result_df = _get_IVda2_stats(group)

    # Check if the name of the group is a tuple.
    # This would be the case if multiple columns were used for grouping.
    if isinstance(name, tuple):
        # Loop through each groupby key and assign its corresponding value to the resulting dataframe
        for key, value in zip(groupby, name):
            result_df[key] = [value] * len(result_df)

        # Reorder columns such that the group info comes first
        cols = groupby + [col for col in result_df if col not in groupby]
        result_df = result_df[cols]
    else:
        # If only one column was used for grouping, assign its value to the resulting dataframe
        result_df[groupby[0]] = [name] * len(result_df)

        # Reorder columns
        cols = [groupby[0]] + [col for col in result_df if col != groupby[0]]
        result_df = result_df[cols]

    return result_df


def find_non_constant_columns(df, columns):
    non_constant_columns = []

    for col in columns:
        if col in df.columns and df[col].nunique() > 1:
            non_constant_columns.append(col)

    return non_constant_columns


def _get_figure(da2_input, df, col_name, non_constant_cols):
    # Find non-constant columns
    non_constant_cols = find_non_constant_columns(df, non_constant_cols)

    # Determine the number of columns in the subplot
    ncols = 1 if col_name == "current_switch_uA" else 2

    # Create subplots for main fig

    groups_resistance = da2_input.groupby(non_constant_cols)[col_name].apply(list)

    filtered_groups = {
        k: v
        for k, v in groups_resistance.items()
        if len(v) > 0 and not pd.isna(v).all()
    }
    fig, ax = plt.subplots(
        nrows=1, ncols=ncols, figsize=(10 * len(filtered_groups), 10), squeeze=False
    )

    # Set Y-axis to logarithmic scale

    axis_label_fontsize = 25
    tick_label_fontsize = 20

    for i in range(ncols):
        # Create violin plots for each group (or other appropriate plots for ax[0, 1])
        box_positions = range(1, len(filtered_groups) + 1)
        ax[0, i].violinplot(
            filtered_groups.values(),
            positions=box_positions,
            showmeans=True,
            showmedians=True,
        )
        # Add 10 uA line for switching current
        if col_name == "current_switch_uA":
            ax[0, i].axhline(y=10, color="red", linestyle="--", linewidth=1, alpha=0.5)

        max_y_value = 0
        min_y_value = float("inf")
        for pos, (group, values) in zip(box_positions, filtered_groups.items()):
            # Calculate statistics
            num_devices = len(values)
            median_val = np.median(values)
            mean_val = np.mean(values)
            std_val = np.std(values, ddof=0)
            std_r_mean_pct = (std_val / mean_val) * 100 if mean_val != 0 else np.nan
            min_val = np.min(values)
            max_val = np.max(values)
            range_r_mean_pct = (
                ((max_val - min_val) / mean_val) * 100 if mean_val != 0 else np.nan
            )

            # Annotate the plot with these values
            vertical_offset = 10  # Adjust as needed for clarity
            annotation_text = (
                f"N: {num_devices}\nMean: {mean_val:.2f}\nStd/Mean: {std_r_mean_pct:.2f}%\n"
                f"Median: {median_val:.2f}\nMin: {min_val:.2f}\nMax: {max_val:.2f}\n"
                f"Range/Mean: {range_r_mean_pct:.2f}%"
            )
            ax[0, i].annotate(
                annotation_text,
                xy=(pos, max_val),
                xytext=(0, vertical_offset),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=25,
            )
            ax[0, i].tick_params(axis="y", labelsize=tick_label_fontsize)

            # Update max_y_value with consideration for text height
            num_lines = annotation_text.count("\n") + 1
            line_height = 3  # Estimated height for each line of text
            max_y_value = max(max_y_value, max_val + std_val + num_lines * line_height)
            min_y_value = min(min_y_value, min_val)

            # Adjust the x-axis limits for annotations
            x_left_margin = 0.8
            x_right_margin = 0.8
            ax[0, i].set_xlim(
                [
                    min(box_positions) - x_left_margin,
                    max(box_positions) + x_right_margin,
                ]
            )

            # Set x-ticks and labels
            ax[0, i].set_xticks(box_positions)
            ax[0, i].set_xticklabels(
                filtered_groups.keys(), fontsize=tick_label_fontsize
            )

            # Set axis labels
            ax[0, i].set_xlabel(
                f"{', '.join(non_constant_cols)}", fontsize=axis_label_fontsize
            )
            ax[0, i].set_ylabel(col_name, fontsize=axis_label_fontsize)

            # Add grid with dotted lines and some transparency
            ax[0, i].grid(True, linestyle=":", alpha=0.5)

        # Set y-axis limit to ensure annotations fit within the plots
        if ncols == 1 and i == 0:
            ax[0, i].set_ylim([min_y_value - 5, max_y_value])

        if ncols == 2 and i == 0:
            ax[0, i].set_ylim([min_y_value - 5, max_y_value * 1.5])
        # Set log scale for 2nd plot of 2 col plot
        if ncols == 2 and i == 1:
            ax[0, i].set_yscale("log")
            ax[0, i].set_ylim([min_y_value - 5, max_y_value * 10])

    plt.tight_layout()
    return fig


def generate_figures(da2_input, df, col_names, non_constant_cols):
    figures = []
    scaled_da2_input = (
        da2_input.copy()
    )  # Create a copy to avoid modifying the original DataFrame

    for col_name in col_names:
        if col_name == "current_switch_A":
            # Scale the values and update the column name
            scaled_da2_input["current_switch_uA"] = (
                scaled_da2_input["current_switch_A"] * 1e6
            )  # Convert A to µA
            fig = _get_figure(
                scaled_da2_input, df, "current_switch_uA", non_constant_cols
            )
        else:
            fig = _get_figure(scaled_da2_input, df, col_name, non_constant_cols)

        figures.append(fig)

    # Create a dictionary with updated column names as keys and figures as values
    figs_dict = {}
    for i, col_name in enumerate(col_names):
        updated_col_name = (
            "current_switch_uA" if col_name == "current_switch_A" else col_name
        )
        figs_dict[updated_col_name] = figures[i]

    return figs_dict


def iv_res_da2(
    die_id,
    wafer_name: str = "",
    dataset_id: int = None,
    die_x: int = None,
    die_y: int = None,
):
    """
    Note:

        This function does the following:
            - the input is da1 analysis of IV data of resiistors  augmented with device metadata. (da2_input)
            - the above data is at cryo.
            - computes a bunch of statistcs on resistance FOM's


    Args:
        die_id: die id for the analysis
        wafer_name:
        dataset_id:
        die_x:
        die_y:

    Returns:

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
            subdie
            resistor_layer
            via_layer
            connect_width
            contact_width
            contact_overlap
            additional_resistor_length_sq
            additional_resistor_width
            via
            safety
            half_taper
            offset_side
            additional_connect_length
            bridge', 'N_resistors
            add_WGDET_box
            WGDET_box
            biased
            OPC
            num_devices
            resistance_sc_ohm_mean
            resistance_sc_ohm_std
            resistance_sc_ohm_std_r_mean_pct
            resistance_sc_ohm_range_r_mean_pct
            resistance_bounded_sc_ohm_mean
            resistance_bounded_sc_ohm_std
            resistance_bounded_sc_ohm_std_r_mean_pct
            resistance_bounded_sc_ohm_range_r_mean_pct
            resistance_at_test_points_mean
            resistance_at_test_points_std
            resistance_at_test_points_std_r_mean_pct
            resistance_at_test_points_range_r_mean_pct
            }

    """
    df_heur = _get_drilldown_heuristics(dataset_id, die_x, die_y, wafer_name)

    # Get bar plot for yield
    fig_yield = _get_yield_fig(df_heur)

    analyses = _get_da1_analyses(
        dataset_id, die_x, die_y, wafer_name, function_name="pnrd_iv"
    )
    da2_input = _get_da1_data(analyses)[0]
    group_by = _get_da1_data(analyses)[1]

    group_by_unique = find_non_constant_columns(da2_input, group_by)

    list_of_dfs = [
        _process_group(name, group, group_by_unique)
        for name, group in da2_input.groupby(group_by_unique)
    ]
    df_IV_res_da2_foms = pd.concat(list_of_dfs, ignore_index=True)
    output = df_IV_res_da2_foms.replace(np.nan, None).to_dict("list")

    cols_for_figs = [
        "resistance_at_test_points",
        "current_switch_A",
        "resistance_sc_ohm",
    ]
    figs_dict = generate_figures(
        da2_input=da2_input,
        df=df_IV_res_da2_foms,
        col_names=cols_for_figs,
        non_constant_cols=group_by,
    )
    main_fig = fig_yield
    sup_fig_dict = {
        "plot_1": figs_dict["current_switch_uA"],
        "plot_2": figs_dict["resistance_at_test_points"],
        "plot_3": figs_dict["resistance_sc_ohm"],
    }

    # return df_IV_res_da2_foms
    return AnalysisFunctionOutput(
        output=output,
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids": da2_input.measurement_id.unique().tolist(),
        },
        summary_plot=matplotlib_fig_to_png(main_fig),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(sup_fig_dict),
        die_id=die_id,
    )
