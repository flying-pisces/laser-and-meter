import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
import uuid
import tempfile
from io import BytesIO
from PIL import Image
import os

from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub import models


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


def _get_parameters(device_metadata: dict):
    """
    Get the relevant parameters from the metadata

    Args:
        device_metadata: Dictionary containing device metadata

    Returns:
        current_carry_width: Width of the current carry
        nwLength_sq: Length of the nanowire squared
    """
    if "nwLength_sq" in device_metadata:
        nwLength_sq = device_metadata["nwLength_sq"]
    elif "length_sq" in device_metadata:
        nwLength_sq = device_metadata["length_sq"]
    else:
        raise ValueError(
            "Neither 'nwLength_sq' nor 'length_sq' found in device_metadata"
        )

    current_carry_width = device_metadata.get("current_carry_width")

    return current_carry_width, nwLength_sq


def _get_analysis_dataframes(analysis):
    df_cpf = pd.DataFrame(analysis.output["CPF"])  # DataFrame for "CPF"
    df_sigmoid = pd.DataFrame(analysis.output["sigmoid"])  # DataFrame for "sigmoid"

    # Fetch measurement and related metadata
    measurement = models.Measurement.query.get(analysis.measurement_id)
    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    test_meta = measurement.test_meta
    temperature_k = test_meta["test_run"]["temperature_k"]
    dm = _get_cell_metadata(device_id, mask_id)

    current_carry_width, nwLength_sq = _get_parameters(dm)

    # Add common metadata to both DataFrames
    for df in [df_cpf, df_sigmoid]:
        df["mask_id"] = mask_id
        df["measurement_id"] = measurement.id
        df["measurement_type_name"] = measurement.type
        df["device_id"] = device_id
        df["device_group_id"] = dm["device_group_id"]
        df["current_carry_width"] = current_carry_width
        df["nwLength_sq"] = nwLength_sq
        df["temperature_k"] = temperature_k
        df["length_um"] = current_carry_width * nwLength_sq

    return df_cpf, df_sigmoid


def _get_da1_data(analyses):
    df_cpf_list = []
    df_sigmoid_list = []

    for analysis in analyses:
        # Get both DataFrames for each analysis
        df_cpf, df_sigmoid = _get_analysis_dataframes(analysis)

        # Append each DataFrame to its respective list
        df_cpf_list.append(df_cpf)
        df_sigmoid_list.append(df_sigmoid)

    # Concatenate both lists of DataFrames separately
    df_cpf_combined = pd.concat(df_cpf_list, axis=0)
    df_sigmoid_combined = pd.concat(df_sigmoid_list, axis=0)

    # Rename the "R20K" column to "Rn" in df_sigmoid_combined
    if "R20K" in df_sigmoid_combined.columns:
        df_sigmoid_combined = df_sigmoid_combined.rename(columns={"R20K": "Rn"})

    # Concatenate df_cpf_combined and df_sigmoid_combined vertically
    df_combined = pd.concat(
        [df_cpf_combined, df_sigmoid_combined], axis=0, ignore_index=True
    )

    return df_combined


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


def get_stats(da1_group, column_name):
    """
    Compute statistics for a specified column in a pandas DataFrame group.

    Parameters:
    da1_group (pd.DataFrame): DataFrame containing the data.
    column_name (str): Name of the column to compute statistics on.

    Returns:
    pd.DataFrame: DataFrame containing the computed statistics.
    """
    df_stats = pd.DataFrame()
    num_devices = da1_group["device_id"].unique().size
    df_stats["num_devices"] = [num_devices]

    # Calculate statistics for the specified column
    col_min = da1_group[column_name].min()
    df_stats[f"{column_name}_min"] = [col_min]

    col_max = da1_group[column_name].max()
    df_stats[f"{column_name}_max"] = [col_max]

    col_mean = da1_group[column_name].mean()
    df_stats[f"{column_name}_mean"] = [col_mean]

    col_std = da1_group[column_name].std(ddof=0)
    df_stats[f"{column_name}_std"] = [col_std]

    # Calculate the standard deviation relative to the mean as a percentage
    col_std_r_mean_pct = (col_std / col_mean) * 100
    df_stats[f"{column_name}_std_r_mean_pct"] = [col_std_r_mean_pct]

    return df_stats


def _add_boxplot(input_data, axis, y_axis_label, label):
    title_fontsize = 25
    axis_label_fontsize = 18
    tick_label_fontsize = 16
    annotation_fontsize = 20
    text_fontsize = 25  # noqa
    marker_size = 200  # noqa

    box_positions = range(1, len(input_data) + 1)
    _ = axis.boxplot(input_data, positions=box_positions)

    # Find the y_max for annotataions for box plots
    max_values = []  # list to store max values for each group
    range_values = []
    for position, data in zip(box_positions, input_data.items()):
        max_val = np.max(data[1])
        range_val = np.ptp(data[1])
        max_values.append(max_val)
        range_values.append(range_val)
    y_max = max(max_values)
    range_max = max(range_values)

    # Annotate each boxplot with mean and standard deviation
    for position, (length, data) in zip(box_positions, input_data.items()):
        num_meas = len(data)
        mean_val = np.mean(data)
        std_val = np.std(data)
        std_pct = (std_val / mean_val) * 100

        axis.annotate(
            f"N_meas: {num_meas:.2f}",
            xy=(position, y_max + 0.15 * range_max),
            ha="center",
            va="center",
            color="green",
            fontsize=annotation_fontsize,
        )
        axis.annotate(
            f"Mean: {mean_val:.2f}",
            xy=(position, y_max + 0.1 * range_max),
            ha="center",
            va="center",
            color="red",
            fontsize=annotation_fontsize,
        )
        axis.annotate(
            f"Std: {std_pct:.2f}%",
            xy=(position, y_max + 0.05 * range_max),
            ha="center",
            va="center",
            color="blue",
            fontsize=0.8 * annotation_fontsize,
        )

    axis.set_xticks(box_positions)
    axis.set_xticklabels(input_data.keys())
    axis.set_xlabel("width_um", fontsize=axis_label_fontsize)
    axis.set_ylabel(y_axis_label, fontsize=axis_label_fontsize)
    axis.tick_params(axis="both", labelsize=tick_label_fontsize)
    axis.set_ylim(top=y_max + 0.2 * range_max)
    axis.grid()
    axis.set_title(fontdict={"fontsize": title_fontsize}, label=label)


def calculate_slope_for_group(group):
    x = group["nwLength_sq"].values
    y = group["Rn"].values

    # Check if there are at least two points to perform linear fitting
    if len(x) > 1 and len(y) > 1:
        slope, intercept = np.polyfit(x, y, 1)
    else:
        slope = np.nan  # Return NaN if fitting is not possible

    # Add slope to each row in the group
    group["Rsq"] = slope
    return group


def _get_Rsq(df):
    # Group by 'device_group_id' and 'function' and apply slope calculation
    df_result = df.groupby(["device_group_id", "function"], group_keys=False).apply(
        calculate_slope_for_group
    )

    return df_result


# def _get_linear_fit_fig(df, ax, device_group_id, label):
#     title_fontsize = 25
#     axis_label_fontsize = 18
#     tick_label_fontsize = 16
#     text_fontsize = 25  # noqa
#     marker_size = 200  # noqa
#     if device_group_id:
#         device_group_id = device_group_id
#     else:
#         device_group_id = "EDG1a1"

#     df = df[df["device_group_id"] == device_group_id]

#     x = df["nwLength_sq"].values
#     y = df["Rn"]
#     slope, intercept = _get_linear_fit_params(df, device_group_id)

#     ax.scatter(x, y, label="Rn")
#     ax.plot(
#         x,
#         slope * x + intercept,
#         color="green",
#         linestyle="-",
#         label=f"Rn_sq = {slope:.1f}\nDev_group_id = {device_group_id}",
#     )

#     ax.legend(fontsize=text_fontsize)
#     ax.set_xlabel("length_sq", fontsize=axis_label_fontsize)
#     ax.set_ylabel("Rn(Ohms)", fontsize=axis_label_fontsize)
#     ax.tick_params(axis="both", labelsize=tick_label_fontsize)
#     ax.grid()
#     ax.set_title(fontdict={"fontsize": title_fontsize}, label=label)


def _get_figure(df_da1_Tc_cool, df_da1_Tc_warm, col_name, y_axis_label):
    # Get unique 'function' values from both dataframes
    unique_functions_cool = (
        df_da1_Tc_cool["function"].unique() if not df_da1_Tc_cool.empty else []
    )
    unique_functions_warm = (
        df_da1_Tc_warm["function"].unique() if not df_da1_Tc_warm.empty else []
    )

    # Get a combined set of unique 'function' values from both cool and warm datasets
    unique_functions = set(unique_functions_cool).union(set(unique_functions_warm))

    # Determine how many subplots we need (up to two per function: cool down and warm up)
    total_plots = 0
    for function in unique_functions:
        df_cool_func = df_da1_Tc_cool[df_da1_Tc_cool["function"] == function]
        df_warm_func = df_da1_Tc_warm[df_da1_Tc_warm["function"] == function]
        if not df_cool_func.empty:
            total_plots += 1
        if not df_warm_func.empty:
            total_plots += 1

    # Create a single figure with the correct number of subplots
    fig, axes = plt.subplots(nrows=total_plots, figsize=(10, 10 * total_plots))

    # If there's only one subplot, make axes a list for consistency
    if total_plots == 1:
        axes = [axes]

    plot_idx = 0  # Track subplot index

    # Loop through each unique function
    for function in unique_functions:
        # Filter cool dataframe based on the 'function' column
        df_cool_func = df_da1_Tc_cool[df_da1_Tc_cool["function"] == function]
        # Filter warm dataframe based on the 'function' column
        df_warm_func = df_da1_Tc_warm[df_da1_Tc_warm["function"] == function]

        # Plot for "Cool Down" if data is available
        if not df_cool_func.empty:
            groups_cool = df_cool_func.groupby("current_carry_width")[col_name].apply(
                list
            )
            _add_boxplot(
                groups_cool,
                axes[plot_idx],
                y_axis_label,
                label=f"Cool Down - Function: {function}",
            )
            axes[plot_idx].set_title(f"Cool Down - Function: {function}")
            plot_idx += 1

        # Plot for "Warm Up" if data is available
        if not df_warm_func.empty:
            groups_warm = df_warm_func.groupby("current_carry_width")[col_name].apply(
                list
            )
            _add_boxplot(
                groups_warm,
                axes[plot_idx],
                y_axis_label,
                label=f"Warm Up - Function: {function}",
            )
            axes[plot_idx].set_title(f"Warm Up - Function: {function}")
            plot_idx += 1

    # Adjust the layout of the figure
    plt.tight_layout()
    plt.close(fig)

    return fig


# def _get_supp_figure(df_da1_Tc_cool, df_da1_Tc_warm, device_group_id=None):
#     nrows = 2
#     if df_da1_Tc_cool.empty:
#         nrows -= 1
#     if df_da1_Tc_warm.empty:
#         nrows -= 1
#     fig, ax = plt.subplots(nrows=nrows, figsize=(20, 20))
#     # Create boxplots for each group
#     if not df_da1_Tc_cool.empty:
#         axis = ax if nrows == 1 else ax[0]
#         _get_linear_fit_fig(df_da1_Tc_cool, axis, device_group_id, label="Cool Down")
#     if not df_da1_Tc_warm.empty:
#         axis = ax if nrows == 1 else ax[1]
#         _get_linear_fit_fig(df_da1_Tc_warm, axis, device_group_id, label="Warm Up")
#     plt.close()
#     return fig


def _convert_fig_to_bytes(fig):
    """
    hack to convert figure to bytes.
    'matplotlib_fig_to_png' didnt work

    Args:
        fig:

    Returns:
        bytes
    """
    buffer = BytesIO()
    with tempfile.TemporaryDirectory() as tmpdirname:
        temp_path = os.path.join(tmpdirname, f"{str(uuid.uuid1())}.png")
        fig.savefig(temp_path)
        img = Image.open(temp_path, formats=("png",))
        img.save(buffer, "png")
        buffer.seek(0)
    return buffer


def _process_group(name, group, groupby, Rsq=False):
    """
    Process an individual group from the dataframe based on given groupby criteria.

    Args:
        name: The name of the group, which could be a tuple if multiple columns are used for grouping.
        group: The subset of the dataframe corresponding to this group.
        groupby: The columns used for grouping.

    Returns:
    - A processed dataframe for the group with the group name info added as columns.
    """

    # Generate stats for the current group

    # Get statistics for 'Tc' , 'Rn' and 'Rsq'
    if Rsq:
        Rsq_stats = get_stats(group, "Rsq")
        result_df = Rsq_stats
    else:
        Tc_stats = get_stats(group, "Tc")
        Rn_stats = get_stats(group, "Rn")
        # Concatenate the results into a single DataFrame
        result_df = pd.concat([Tc_stats, Rn_stats], axis=1)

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


def compute_tc_da2(
    die_id,
    wafer_name: str = "",
    dataset_id: int = None,
    die_x: int = None,
    die_y: int = None,
    device_group_id=None,
) -> AnalysisFunctionOutput:
    """
    Compute Tc Da2-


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
            'measurement_type_name'
            'ramp_status' : int # 1 for warm up , 2 for cooldown
            'device_group_id'
            'current_carry_width'
            'num_devices'
            'CPF_Tc_K_min' : float # minimum value of Tc from CPF model for devices in this group
            'CPF_Tc_K_max' : float # maximum value of Tc from CPF model for devices in this group
            'CPF_Tc_K_mean': float # mean value of Tc from CPF model for devices in this group
            'CPF_Tc_K_std' : float # standard deviation value of Tc from CPF model for devices in this group
            'CPF_Tc_std_r_mean_pct': float # (CPF_Tc_K_std/CPF_Tc_K_mean)*100
            'measurement_ids'
            }

    """
    groupby = [
        "function",
        "measurement_type_name",
        "ramp_status",
        "device_group_id",
        "current_carry_width",
    ]

    function_name = "analyze_Tc"
    analyses = _get_da1_analyses(dataset_id, die_x, die_y, wafer_name, function_name)
    da2_input = _get_da1_data(analyses)
    # da2_input = _get_Rsq(da2_input)
    # return da2_input
    df_da1_Tc_cool = da2_input[da2_input["ramp_status"] == "cooldown"]
    df_da1_Tc_warm = da2_input[da2_input["ramp_status"] == "warmup"]

    # # For each group in the dataframe, apply the process_group function
    # # This will generate stats for each group and also include the group's name info as columns
    list_of_dfs_cool = [
        _process_group(name, group, groupby)
        for name, group in df_da1_Tc_cool.groupby(groupby)
    ]
    list_of_dfs_warm = [
        _process_group(name, group, groupby)
        for name, group in df_da1_Tc_warm.groupby(groupby)
    ]
    # # # Concatenate all individual dataframes for each group into one single dataframe
    # # # This final dataframe will have each group's stats as rows
    df_Tc_da2_foms_cool = (
        pd.concat(list_of_dfs_cool, ignore_index=True)
        if list_of_dfs_cool
        else pd.DataFrame()
    )
    df_Tc_da2_foms_warm = (
        pd.concat(list_of_dfs_warm, ignore_index=True)
        if list_of_dfs_warm
        else pd.DataFrame()
    )
    list_cw = [df_Tc_da2_foms_cool, df_Tc_da2_foms_warm]
    df_Tc_da2_foms = pd.concat(list_cw, ignore_index=True)

    fig_Tc = _get_figure(
        df_da1_Tc_cool, df_da1_Tc_warm, col_name="Tc", y_axis_label="Tc(K)"
    )
    fig_Rn = _get_figure(
        df_da1_Tc_cool, df_da1_Tc_warm, col_name="Rn", y_axis_label="Rn(Ohm)"
    )
    sup_fig_list = [fig_Rn]

    # # Getting R_sq da2 dataframe
    # df_Rsq = da2_input[
    #     [
    #         "device_group_id",
    #         "measurement_type_name",
    #         "device_id",
    #         "function",
    #         "ramp_status",
    #         "Rn",
    #         "nwLength_sq",
    #     ]
    # ]
    # da2_input_Rsq = _get_Rsq(df_Rsq)
    # df_Rsq_cool = da2_input_Rsq[da2_input_Rsq["ramp_status"] == "cooldown"]
    # df_Rsq_warm = da2_input_Rsq[da2_input_Rsq["ramp_status"] == "warmup"]
    # group_by_Rsq = [
    #     "function",
    #     "measurement_type_name",
    #     "ramp_status",
    # ]
    # list_of_dfs_Rsq_cool = [
    #     _process_group(name, group, group_by_Rsq, Rsq=True)
    #     for name, group in df_Rsq_cool.groupby(group_by_Rsq)
    # ]
    # list_of_dfs_Rsq_warm = [
    #     _process_group(name, group, group_by_Rsq, Rsq=True)
    #     for name, group in df_Rsq_warm.groupby(group_by_Rsq)
    # ]
    # # # Concatenate all individual dataframes for each group into one single dataframe
    # # # This final dataframe will have each group's stats as rows
    # df_Rsq_da2_foms_cool = (
    #     pd.concat(list_of_dfs_Rsq_cool, ignore_index=True)
    #     if list_of_dfs_Rsq_cool
    #     else pd.DataFrame()
    # )
    # df_Rsq_da2_foms_warm = (
    #     pd.concat(list_of_dfs_Rsq_warm, ignore_index=True)
    #     if list_of_dfs_Rsq_warm
    #     else pd.DataFrame()
    # )
    # list_Rsq = [df_Rsq_da2_foms_cool, df_Rsq_da2_foms_warm]
    # df_Rsq_da2_foms = pd.concat(list_Rsq, ignore_index=True)

    # if device_group_id:
    #     device_group_id = device_group_id
    # else:
    #     device_group_id = "EDG1a1"

    # # Check if the specific device_group_id is in either DataFrame

    # if (device_group_id in df_da1_Tc_cool["device_group_id"].values) or (
    #     device_group_id in df_da1_Tc_warm["device_group_id"].values
    # ):
    #     # Check if df_da1_Tc_cool is empty and process accordingly
    #     if df_da1_Tc_cool.empty:
    #         df_Tc_da2_foms["Rn_sq_cool"] = None
    #     else:
    #         # Only process if the specific device_group_id is in df_da1_Tc_cool
    #         if device_group_id in df_da1_Tc_cool["device_group_id"].values:
    #             df_Tc_da2_foms["Rn_sq_cool"] = _get_linear_fit_params(
    #                 df_da1_Tc_cool, device_group_id
    #             )[0]

    #     # Check if df_da1_Tc_warm is empty and process accordingly
    #     if df_da1_Tc_warm.empty:
    #         df_Tc_da2_foms["Rn_sq_warm"] = None
    #     else:
    #         # Only process if the specific device_group_id is in df_da1_Tc_warm
    #         if device_group_id in df_da1_Tc_warm["device_group_id"].values:
    #             df_Tc_da2_foms["Rn_sq_warm"] = _get_linear_fit_params(
    #                 df_da1_Tc_warm, device_group_id
    #             )[0]
    #     fig_Rsq = _get_supp_figure(df_da1_Tc_cool, df_da1_Tc_warm, device_group_id)
    #     sup_fig_list.append(fig_Rsq)
    # else:
    #     print(
    #         f"The specified device_group_id {device_group_id} is not present in the data."
    #     )

    supplementary_plots = {
        f"fig_{i}": _convert_fig_to_bytes(fg) for i, fg in enumerate(sup_fig_list)
    }
    # return df_Tc_da2_foms, df_Rsq_da2_foms
    output = df_Tc_da2_foms.replace(np.nan, None).to_dict("list")
    return AnalysisFunctionOutput(
        output=output,
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids": da2_input.measurement_id.unique().tolist(),
        },
        summary_plot=matplotlib_fig_to_png(fig_Tc),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
