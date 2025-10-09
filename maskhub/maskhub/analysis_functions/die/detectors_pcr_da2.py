import os
import uuid
import tempfile
from io import BytesIO
from PIL import Image
from collections import defaultdict

import numpy as np
from scipy.stats import norm
import pandas as pd

from matplotlib import pyplot as plt
from matplotlib.ticker import EngFormatter
import matplotlib.ticker as ticker
from matplotlib.ticker import MaxNLocator
from matplotlib.gridspec import GridSpecFromSubplotSpec
import matplotlib.gridspec as gridspec

from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


# try:
#     from engineering_notation import EngNumber
# except Exception:
#     EngNumber = str
em = 10
plt.rcParams.update({"font.size": em})

TARGET_TYPES = ["SNSPD Flood", "SNSPD PCR"]


def _get_parameters(device_metadata: dict):
    """
    Get the relevant parameters from the metadata.

    Args:
        device_metadata (dict): Metadata containing device parameters.

    Returns:
        tuple: (width_detector_um, nwLength_sq, add_WG_crossing) with None as default if missing.
    """

    # Current carry width in um
    if "current_carry_width" in device_metadata:
        current_carry_width = device_metadata.get("current_carry_width", None)
    elif "current_carry_width_nm" in device_metadata:
        current_carry_width = device_metadata.get("current_carry_width_nm", None) / 1000
    # Length in sq
    if "nwLength_sq" in device_metadata:
        nwLength_sq = device_metadata.get("nwLength_sq", None)
    elif "length_um" in device_metadata and "current_carry_width" in device_metadata:
        nwLength_sq = device_metadata.get("length_nm", None) / current_carry_width
    elif "length_nm" in device_metadata and "current_carry_width_nm" in device_metadata:
        nwLength_sq = device_metadata.get("length_nm", None) / device_metadata.get("current_carry_width_nm", None)
    add_WG_crossing = device_metadata.get("add_WG_crossing", None)

    return current_carry_width, nwLength_sq, add_WG_crossing


def _get_analysis_dataframe(analysis):
    df = pd.DataFrame(analysis.output, index=[0])
    measurement = models.Measurement.query.get(analysis.measurement_id)

    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    run_id = measurement.run_id
    test_meta = measurement.test_meta
    temperature_k = test_meta["test_run"]["temperature_k"]
    dm = _get_cell_metadata(device_id, mask_id)
    current_carry_width, nwLength_sq, add_WG_crossing = _get_parameters(dm)
    df["mask_id"] = mask_id
    df["run_id"] = run_id
    df["measurement_id"] = measurement.id
    df["measurement_type_name"] = measurement.type
    df["device_id"] = device_id
    df["device_group_id"] = dm["device_group_id"]
    df["width_detector_um"] = current_carry_width
    df["nwLength_sq"] = nwLength_sq
    df["temperature_k"] = temperature_k
    df["length_um"] = current_carry_width * nwLength_sq
    df["add_WG_crossing"] = add_WG_crossing
    df["die_x"] = measurement.die.x
    df["die_y"] = measurement.die.y
    df["die"] = [(measurement.die.x, measurement.die.y)] * len(df)
    return df


def _get_da1_data(analyses):
    df_list = []
    for analysis in analyses:
        df_list.append(_get_analysis_dataframe(analysis))
    return pd.concat(df_list, axis=0)


def _get_da1_analyses(dataset_id, die_id, wafer_name, function_name):
    analyses = (
        models.Analysis.query.join(models.Measurement, models.Analysis.measurement_id == models.Measurement.id)
        .join(models.Device)
        .join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        )
        .join(
            models.DeviceGroup,
            models.DeviceGroup.id == models.device_device_group_association.c.device_group_id,
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id == models.measurement_dataset_association.c.measurement_id,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .filter(models.Analysis.is_bad == False)  # noqa
        .filter(models.Analysis.is_latest == True)  # noqa
        .filter(models.Analysis.function_name == function_name)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.id == die_id)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .all()
    )
    return analyses


def _get_measurements(wafer_name: str, dataset_id: int, die_id: int):
    """
    measurements matching the query

    Args:
        wafer_name:
        dataset_id:
        die_x:
        die_y:

    Returns:
        list of measurements
    """
    return (
        models.Measurement.query.join(models.Die)
        .join(models.Wafer)
        .join(
            models.measurement_dataset_association,
            models.Measurement.id == models.measurement_dataset_association.c.measurement_id,
        )
        .join(models.DataSet)
        .filter(models.DataSet.id == dataset_id)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.id == die_id)
        .with_entities(models.Measurement.id, models.Measurement.type)
        .all()
    )


def _get_measurement_data(mid_type_mapping: dict, measurement_types: list[str]):
    """
    get the raw measurement data for all the measurements that match the given measurement type

    Args:
        mid_type_mapping: maps measurement id -> measurement type name
        measurement_type:

    Returns:
        pd.DataFrame
    """
    df_list = []
    for mid, mtype in mid_type_mapping.items():
        if mtype in measurement_types:
            measurement = models.Measurement.query.get(mid)
            raw_df = measurement_to_dataframe(measurement)
            raw_df["switching_current_A"] = measurement.test_meta["test_station_metadata"].get("switching_current_A", None)
            raw_df["measurement_id"] = mid
            raw_df["measurement_type_name"] = mtype
            df_list.append(raw_df)
    df_raw = pd.concat(df_list)
    return df_raw


def _get_cell_metadata(device_id: str, mask_id: int):
    """
    device dimension metadata

    Args:
        device_id:
        mask_id:

    Returns:
        cell metadata
    """
    cell = models.Cell.query.join(models.Mask).filter(models.Mask.id == mask_id).filter(models.Cell.name == device_id).one()
    return cell.meta


def _get_cell_metadata_dataframe(df_input: pd.DataFrame):
    """
    get the device metadata for each device and return them as a dataframe

    Args:
        df_input:
        extra_params:

    Returns:
        dataframe
    """
    d = defaultdict(list)
    for device_id, mask_id in zip(df_input["device_id"], df_input["mask_id"]):
        dm = _get_cell_metadata(device_id, mask_id)
        # param_dict = _get_parameters(dm)
        for k, v in dm.items():
            d[k].append(v)
    return pd.DataFrame(d)


def _get_color_list(df_in):
    """

    Args:
        df_in:

    Returns:
        list of colors
    """
    color_list = []
    if "bad" in df_in.columns:
        color_list.append("red")
    if "good" in df_in.columns:
        color_list.append("green")
    return color_list


def _derf(x, loc1, scale1, loc2, scale2):
    return norm.cdf(x, loc1, scale1) * norm.cdf(x, loc2, scale2)


def _sum_derf(x, loc1_list, scale1_list, loc2_list, scale2_list):
    try:
        if not (len(loc1_list) == len(scale1_list) == len(loc2_list) == len(scale2_list)):
            raise ValueError("All parameter lists must be of the same length")

        total_sum = 0.0
        for loc1, scale1, loc2, scale2 in zip(loc1_list, scale1_list, loc2_list, scale2_list):
            total_sum += _derf(x, loc1, scale1, loc2, scale2)

        return (total_sum / len(loc1_list)) * 100

    except ValueError as e:  # noqa
        return None


def _exp_func(x, loc, scale):
    return np.exp((x - loc) / scale)


def _sum_dcr(x, loc_list, scale_list, length_um_list, L_pnrd=5):
    try:
        if not (len(loc_list) == len(scale_list) == len(length_um_list)):
            raise ValueError("All parameter lists must be of the same length")

        total_sum = 0.0
        for loc, scale, length_um in zip(loc_list, scale_list, length_um_list):
            if length_um:
                total_sum += _exp_func(x, loc, scale) * (1 / length_um)

        return total_sum * L_pnrd

    except ValueError as e:  # noqa
        return None


def _get_pcr_stat_derf(df_da2_flood):
    """
    generating stats for each group

    Args:
        df_da2_flood:

    Returns:
        da2 foms
    """
    # create empty dataframe to store stats
    df_da2_foms_derf = pd.DataFrame()

    # total vs analysed measurements
    num_da2_flood_total = df_da2_flood["measurement_id"].unique().size

    num_PCR_FOM_good_total = df_da2_flood.loc[df_da2_flood.fom_quality_derf == "good", "measurement_id"].unique().size
    df_da2_foms_derf["total_PCR_FOM_good"] = [num_PCR_FOM_good_total]

    num_PCR_FOM_bad_total = df_da2_flood.loc[df_da2_flood.fom_quality_derf == "bad", "measurement_id"].unique().size
    df_da2_foms_derf["total_PCR_FOM_bad"] = [num_PCR_FOM_bad_total]

    flags = "some measurements have bad da1 fits" if num_PCR_FOM_bad_total > 0 else None
    df_da2_foms_derf["flags"] = [flags]

    device_id_bad_FOM = df_da2_flood.loc[df_da2_flood.fom_quality_derf == "bad", "device_id"].tolist()
    df_da2_foms_derf["device_id_FOM_bad"] = [device_id_bad_FOM]

    meas_id_bad_FOM = df_da2_flood.loc[df_da2_flood.fom_quality_derf == "bad", "measurement_id"].tolist()
    df_da2_foms_derf["meas_id_FOM_bad"] = [meas_id_bad_FOM]

    # PCR and DCR stats
    dcr_budget = df_da2_flood.dcr_budget.dropna().unique().tolist()
    try:
        df_da2_foms_derf["dcr_budget"] = [dcr_budget]
    except Exception:
        df_da2_foms_derf["dcr_budget"] = [None]

    I_at_dcr_budget_min = df_da2_flood.dcr_I_at_budget.min()
    df_da2_foms_derf["dcr_I_at_budget_min"] = [I_at_dcr_budget_min]

    I_switch_min = df_da2_flood.switching_current_A.min()
    df_da2_foms_derf["I_switch_min"] = [I_switch_min]

    I_sw_mean = df_da2_flood.switching_current_A.mean()
    df_da2_foms_derf["I_sw_mean"] = [I_sw_mean]

    # Add condition if number of measurements is one
    if num_da2_flood_total > 1:
        I_sw_std = df_da2_flood.switching_current_A.std()
        df_da2_foms_derf["I_sw_std"] = I_sw_std
    else:
        df_da2_foms_derf["I_sw_std"] = 0

    if num_da2_flood_total > 1:
        I_sw_std_r_mean_pct = (I_sw_std / I_sw_mean) * 100
        df_da2_foms_derf["I_sw_std_r_mean_pct"] = I_sw_std_r_mean_pct
    else:
        df_da2_foms_derf["I_sw_std_r_mean_pct"] = 0

    for eff in [90, 95, 99]:
        num_plat_eff_pos_derf = (df_da2_flood[f"plat_size_at_{eff}_derf"] > 0).sum()
        df_da2_foms_derf[f"num_plat_{eff}_pos_derf"] = [num_plat_eff_pos_derf]

        num_plat_eff_neg_derf = (df_da2_flood[f"plat_size_at_{eff}_derf"] <= 0).sum()

        df_da2_foms_derf[f"num_plat_{eff}_neg_derf"] = [num_plat_eff_neg_derf]

        yield_percent_eff = (num_plat_eff_pos_derf / num_da2_flood_total) * 100
        df_da2_foms_derf[f"yield_percent_{eff}_derf"] = [np.round(yield_percent_eff, 2)]

        positive_max = (
            df_da2_flood[(df_da2_flood[f"plat_size_at_{eff}_derf"] > 0)][f"plat_size_at_{eff}_derf"].max()
            if num_plat_eff_pos_derf > 0
            else 0
        )
        df_da2_foms_derf[f"plat_size_at_{eff}_derf_max"] = positive_max

        positive_mean = (
            df_da2_flood[(df_da2_flood[f"plat_size_at_{eff}_derf"] > 0)][f"plat_size_at_{eff}_derf"].mean()
            if num_plat_eff_pos_derf > 0
            else 0
        )
        df_da2_foms_derf[f"plat_size_at_{eff}_derf_mean"] = positive_mean

        positive_mean = (
            df_da2_flood[(df_da2_flood[f"plat_size_at_{eff}_derf"] > 0)][f"plat_size_at_{eff}_derf"].mean()
            if num_plat_eff_pos_derf > 0
            else 0
        )
        df_da2_foms_derf[f"plat_size_at_{eff}_derf_mean"] = positive_mean

        if num_plat_eff_pos_derf > 1:
            # plat_size_at_eff_derf_stdv = df_da2_flood[f'plat_size_at_{eff}_derf'].std()
            plat_size_at_eff_derf_stdv = (df_da2_flood[f"plat_size_at_{eff}_derf"]).std()
            plat_size_std_pct = (plat_size_at_eff_derf_stdv / positive_mean) * 100
            df_da2_foms_derf[f"plat_size_at_{eff}_derf_stdv_pct"] = plat_size_std_pct
        else:
            df_da2_foms_derf[f"plat_size_at_{eff}_derf_stdv_pct"] = 0

    # adding length_um for properly analyzing DCR_stats

    length_um = df_da2_flood.length_um.unique().tolist()
    if len(length_um) > 1:
        df_da2_foms_derf["length_um"] = [length_um]
    else:
        df_da2_foms_derf["length_um"] = [length_um[0]]

    # . adding device_id's for each group
    device_id = df_da2_flood.device_id.unique().tolist()
    df_da2_foms_derf["device_id"] = [device_id]

    # getting the group foms

    loc1_list = df_da2_flood["pcr_double_erf_I_thresh1_A"]
    # print(len(loc1_list))
    scale1_list = df_da2_flood["pcr_double_erf_I_scale1_A"]
    loc2_list = df_da2_flood["pcr_double_erf_I_thresh2_A"]
    scale2_list = df_da2_flood["pcr_double_erf_I_scale2_A"]
    N = len(loc1_list)
    # print(N)

    dcr_loc_list = df_da2_flood["dcr_I_thresh_A"]
    dcr_scale_list = df_da2_flood["dcr_I_scale_A"]
    length_um_list = df_da2_flood["length_um"]

    x_lim_min = 2 * 10**-6
    x_lim_max = df_da2_flood["switching_current_A"].max()
    bias = np.linspace(x_lim_min, x_lim_max)
    # print(len(bias))

    dcr_fit_values = _sum_dcr(bias, dcr_loc_list, dcr_scale_list, length_um_list)
    # print(len(dcr_fit_values))
    I_dcr_at_budget_group = np.interp(100 * N, dcr_fit_values, bias)
    df_da2_foms_derf["I_dcr_at_budget_group"] = I_dcr_at_budget_group

    efficiency_values = _sum_derf(bias, loc1_list, scale1_list, loc2_list, scale2_list)

    df_da2_foms_derf["group_eff_at_dcr_budget"] = _sum_derf(I_dcr_at_budget_group, loc1_list, scale1_list, loc2_list, scale2_list)

    for eff in [90, 95, 99]:
        I_pcr = np.interp(eff, efficiency_values, bias)
        op_window = I_dcr_at_budget_group - I_pcr

        df_da2_foms_derf[f"I_pcr_at_{eff}_group"] = I_pcr
        df_da2_foms_derf[f"op_window_at_{eff}_group"] = op_window

    return df_da2_foms_derf


def _process_group(name, group, groupby):
    """
    Process an individual group from the dataframe based on given groupby criteria.

    Parameters:
    - name: The name of the group, which could be a tuple if multiple columns are used for grouping.
    - group: The subset of the dataframe corresponding to this group.
    - groupby: The columns used for grouping.

    Returns:
    - A processed dataframe for the group with the group name info added as columns.
    """

    # Generate stats for the current group
    result_df = _get_pcr_stat_derf(group)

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


def _generate_df_stats(df, groupby):
    """
    Process a dataframe by grouping it based on given criteria, and then generating stats for each group.

    Args:
        df: The dataframe to process.
        groupby:The columns used for grouping.

    Returns:
        A new dataframe where each row corresponds to a group's stats and group name info as columns.
    """
    # For each group in the dataframe, apply the process_group function
    # This will generate stats for each group and also include the group's name info as columns
    list_of_dfs = [_process_group(name, group, groupby) for name, group in df.groupby(groupby)]
    # Concatenate all individual dataframes for each group into one single dataframe
    # This final dataframe will have each group's stats as rows
    df_PCR_da2_foms = pd.concat(list_of_dfs, ignore_index=True)
    return df_PCR_da2_foms


def _get_figure(df, df_raw):
    """

    Args:
        df:

    Returns:
        Figure
    """
    # Extract unique 'measurement_ids's for da2 data

    df_flood = df[df["measurement_type_name"].isin(TARGET_TYPES)]
    unique_measurements_da2_flood = df_flood.measurement_id.unique().size
    good_da1_foms_flood = df_flood.loc[df_flood.fom_quality_derf == "good", "measurement_id"].unique().size
    # Extract unique 'device_id's for raw data
    unique_device_ids = np.sort(df_raw["device_id"].unique())
    unique_measurement_ids = np.sort(df_raw["measurement_id"].unique())

    # Count the number of measurements in raw data for each 'device_id'
    unique_measurement_counts = df_raw.groupby("device_id")["measurement_id"].nunique()
    # print(unique_measurement_counts)
    # Count the 'good' and 'bad' for each 'device_id' in da1 data
    df_flood = df_flood.groupby(["device_id", "fom_quality_derf"]).size().unstack(fill_value=0)
    # df_flood_iv = (
    #     df_flood_iv.groupby(["device_id", "fom_quality_IV"])
    #     .size()
    #     .unstack(fill_value=0)
    # )

    unique_wafer_ids = ", ".join(df["wafer_id"].unique().astype(str))
    fig, ax = plt.subplots(2, 1, figsize=(20, 20))

    # Plot for SNSPD Raw
    unique_measurement_counts.plot(kind="bar", stacked=False, color="blue", ax=ax[0])
    title_line_01 = f"Raw data of SNSPD Flood for Wafer ID: {unique_wafer_ids}"
    title_line_02 = f"Total number of unique devices with raw data of SNSPD Flood = {len(unique_device_ids)}"
    title_line_03 = f"Total number of measurements with raw data of SNSPD Flood = {len(unique_measurement_ids)}"
    combined_title = f"{title_line_01}\n{title_line_02}\n{title_line_03}"
    ax[0].set_title(combined_title)
    ax[0].set_ylabel("Number of Measurements per Device")
    ax[0].set_xlabel("device_id")
    ax[0].yaxis.grid(True)
    ax[0].yaxis.set_major_locator(MaxNLocator(integer=True))
    ax[0].legend(["raw data"], loc="upper right", bbox_to_anchor=(1.2, 1.2))

    # Plot for SNSPD Flood

    color_list = _get_color_list(df_flood)
    df_flood.plot(kind="bar", stacked=False, color=color_list, ax=ax[1])
    title_line_11 = f"da1 FOM quality of SNSPD Flood based on derf for  Wafer ID: {unique_wafer_ids}"
    title_line_12 = f"Total number of measurements of SNSPD Flood with da2 analysis = {unique_measurements_da2_flood}"  # noqa
    title_line_13 = f"Total number of measurements of SNSPD Flood with Good FOM's = {good_da1_foms_flood}"
    bad_da1_foms_flood = unique_measurements_da2_flood - good_da1_foms_flood
    title_line_14 = f"Total number of measurements of SNSPD Flood with Bad FOM's = {bad_da1_foms_flood}"
    combined_title = f"{title_line_11}\n{title_line_12}\n{title_line_13}\n{title_line_14}"
    ax[1].set_title(combined_title)
    ax[1].set_ylabel("Number of FOM's per Device")
    ax[1].set_xlabel("device_id")
    ax[1].yaxis.grid(True)
    ax[1].yaxis.set_major_locator(MaxNLocator(integer=True))
    ax[1].legend(loc="upper right", bbox_to_anchor=(1.2, 1.2), title="da1_foms", ncol=1)  # Move the legend to avoid overlap

    plt.tight_layout()

    plt.close()

    return fig


def _plot_pcr_linear(ax_group, df_raw, y_max_PCR_linear):
    # derf = lambda x, A, loc1, scale1, loc2, scale2: A * norm.cdf(x, loc1, scale1) * norm.cdf(x, loc2, scale2)
    df_grouped = df_raw[df_raw.attenuation_dB < 9999].groupby("device_id")
    for device_id, group in df_grouped:
        ax_group.scatter(
            group.current_measure_A.values,
            group.count_rate_measured_cps.values,
            alpha=0.8,
            marker=".",
            s=48,
            zorder=10,
            label=device_id,
        )
        ax_group.xaxis.set_major_formatter(EngFormatter())
        ax_group.xaxis.set_minor_formatter(EngFormatter(places=1))
        ax_group.yaxis.set_major_formatter(EngFormatter())
        ax_group.yaxis.set_minor_formatter(EngFormatter())
        ax_group.set(xlabel="current_measure_A", ylabel="count_rate_measured_cps")
        ax_group.minorticks_on()
        ax_group.xaxis.set_minor_locator(ticker.AutoMinorLocator(3))
        ax_group.yaxis.set_minor_locator(ticker.AutoMinorLocator(2))
        ax_group.grid(axis="both", alpha=1, zorder=0, linewidth=0.75, which="both")
        ax_group.tick_params(axis="both", which="minor", labelsize=0.6 * em)
        ax_group.set_ylim(top=y_max_PCR_linear)
        ax_group.legend()


def _plot_pcr_dcr_log(ax_group, df_raw):
    df_grouped = df_raw.groupby("device_id")
    for device_id, group in df_grouped:
        ax_group.scatter(
            group.current_measure_A.values,
            group.count_rate_measured_cps.values,
            alpha=0.8,
            marker=".",
            s=48,
            zorder=10,
            label=device_id,
        )
        ax_group.set_yscale("log")
        ax_group.xaxis.set_major_formatter(EngFormatter())
        ax_group.xaxis.set_minor_formatter(EngFormatter(places=1))
        ax_group.yaxis.set_major_formatter(EngFormatter())
        # ax_group.yaxis.set_minor_formatter(EngFormatter())
        ax_group.set(xlabel="current_measure_A", ylabel="count_rate_measured_cps")
        ax_group.minorticks_on()
        ax_group.xaxis.set_minor_locator(ticker.AutoMinorLocator(3))
        ax_group.grid(axis="both", alpha=1, zorder=0, linewidth=0.75, which="both")
        ax_group.tick_params(axis="both", which="minor", labelsize=0.6 * em)
        ax_group.legend()


def _plot_histogram(df, fig, ax, xlim, xticks=None, kind=None):
    subgrid = GridSpecFromSubplotSpec(3, 1, subplot_spec=ax, hspace=0.5, wspace=10)
    iaxs = [fig.add_subplot(subgrid[i]) for i in range(3)]
    g2 = df.dcr_I_at_budget.dropna().values
    g3 = df.switching_current_A.dropna().values

    if np.isnan(df.min().min()):
        return
    bin_edges = np.arange(np.round(df.min().min(), 3), xlim[1], 100e-9)

    for i, eff in enumerate([90, 95, 99]):
        iaxs[i].minorticks_on()
        iaxs[i].xaxis.set_minor_locator(ticker.AutoMinorLocator(4))
        iaxs[i].xaxis.set_major_formatter(EngFormatter())
        iaxs[i].grid(axis="x", alpha=1, linewidth=0.75, which="both")
        iaxs[i].grid(axis="y", alpha=1, linewidth=0.75, which="major")
        g1 = df[f"pcr_I_at_{eff}_{kind}"].dropna().values
        iaxs[i].hist(g1, bins=bin_edges, color="blue", label=f"I at {eff}%")
        iaxs[i].hist(g2, bins=bin_edges, color="red", label="I at DCR budget", alpha=0.3)
        iaxs[i].hist(g3, bins=bin_edges, color="black", label="I at switch", alpha=0.3)
        # iaxs[i].set_xticks(xticks)
        iaxs[i].legend(fontsize=1.1 * em)
        iaxs[i].tick_params(axis="x", labelsize=1.2 * em)
        iaxs[i].set_xlim(xlim)
        iaxs[i].set_title(
            f"histogram at {eff}% efficiency form double error function fits ",
            fontsize=1.4 * em,
        )


def _plot_efficiency_curve(df_da1, df_da2, ax):
    loc1_list = df_da1["pcr_double_erf_I_thresh1_A"]
    scale1_list = df_da1["pcr_double_erf_I_scale1_A"]
    loc2_list = df_da1["pcr_double_erf_I_thresh2_A"]
    scale2_list = df_da1["pcr_double_erf_I_scale2_A"]

    x_lim_min = 2 * 10**-6
    x_lim_max = df_da1["switching_current_A"].max()
    bias = np.linspace(x_lim_min, x_lim_max)
    efficiency_values = _sum_derf(bias, loc1_list, scale1_list, loc2_list, scale2_list)
    ax.plot(bias, efficiency_values, label=" group_efficiency")
    ax.set_xlabel("bias current")
    ax.set_ylabel("efficiency")
    ax.xaxis.set_major_formatter(EngFormatter())
    ax.xaxis.set_minor_formatter(EngFormatter(places=1))
    ax.yaxis.set_major_formatter(EngFormatter())
    ax.yaxis.set_minor_formatter(EngFormatter())
    ax.yaxis.set_minor_locator(ticker.AutoMinorLocator(2))
    ax.grid(axis="both", alpha=1, zorder=0, linewidth=0.75, which="both")
    ax.tick_params(axis="both", which="minor", labelsize=0.6 * em)

    I_sw_min = df_da2["I_switch_min"].iloc[0]
    ax.axvline(
        x=I_sw_min,
        color="red",
        label=f"I_switch_min = {round(I_sw_min / 1e-6, 2)}uA",
        linestyle="dashed",
    )
    I_dcr_at_budget_min = df_da2["dcr_I_at_budget_min"].iloc[0]
    ax.axvline(
        x=I_dcr_at_budget_min,
        color="black",
        label=f"I_dcr_at_budget_min = {round(I_dcr_at_budget_min / 1e-6, 2)}uA",
        linestyle="dashed",
    )
    I_dcr_at_budget_group = df_da2["I_dcr_at_budget_group"].iloc[0]
    I_dcr_at_bud_grp = round(I_dcr_at_budget_group / 1e-6, 2)
    eff_dcr_bud = df_da2["group_eff_at_dcr_budget"].iloc[0]

    ax.axvline(
        x=I_dcr_at_budget_group,
        color="green",
        label=f"I_dcr_at_budget: {I_dcr_at_bud_grp} uA\nEfficiency at budget: {eff_dcr_bud:.2f}%",
        linestyle="dashed",
    )

    I_pcr_at_90_group = df_da2["I_pcr_at_90_group"].iloc[0]
    ax.axvline(
        x=I_pcr_at_90_group,
        color="cyan",
        label=f"I_pcr_at_90_group = {round(I_pcr_at_90_group / 1e-6, 2)}uA",
        linestyle="dashed",
    )
    I_pcr_at_95_group = df_da2["I_pcr_at_95_group"].iloc[0]
    ax.axvline(
        x=I_pcr_at_95_group,
        color="magenta",
        label=f"I_pcr_at_95_group = {round(I_pcr_at_95_group / 1e-6, 2)}uA",
        linestyle="dashed",
    )
    I_pcr_at_99_group = df_da2["I_pcr_at_99_group"].iloc[0]
    ax.axvline(
        x=I_pcr_at_99_group,
        color="blue",
        label=f"I_pcr_at_99_group = {round(I_pcr_at_99_group / 1e-6, 2)}uA",
        linestyle="dashed",
    )
    ax.legend()


def _get_text(narray, fmt):
    if len(narray) == 0:
        return "NA", None
    else:
        val = narray[0]
        if fmt:
            text = "{:" + fmt + "}"
            return text.format(val), val
        else:
            return str(val), val


def _add_pcr_stat(ax, fig, df, kind):
    # Preparing first column text
    text1 = {
        "num_da2_PCR_FOM_good": df.total_PCR_FOM_good.iloc[0],
        "num_da2_PCR_FOM_bad": df.total_PCR_FOM_bad.iloc[0],
        "length_um": df.length_um.iloc[0],
        "dcr_budget": df.dcr_budget.iloc[0],
        "I_at_dcr_budget_min": "{:.1f}uA".format(df.dcr_I_at_budget_min.iloc[0] / 1e-6),
        "I_switch_min": "{:.1f}uA".format(df.I_switch_min.iloc[0] / 1e-6),
        "I_sw_mean": "{:.1f}uA".format(df.I_sw_mean.iloc[0] / 1e-6),
        "I_sw_std_r_mean_pct": "{:.1f}%".format(df.I_sw_std_r_mean_pct.iloc[0]),
    }

    text1_content = "\n\n".join([f"{k}: {v}" for k, v in text1.items()])

    # Preparing the other three columns for each eff
    texts_eff = []
    text_str = {}
    for eff in [90, 95, 99]:
        text_eff = {"FOMS": f"FOMS \quad at \quad eff = {eff}"}
        vars = [
            f"num_plat_{eff}_pos_{kind}",
            f"num_plat_{eff}_neg_{kind}",
            f"yield_percent_{eff}_{kind}",
            f"plat_size_at_{eff}_{kind}_max",
            f"plat_size_at_{eff}_{kind}_mean",
            f"plat_size_at_{eff}_{kind}_stdv_pct",
            f"op_window_at_{eff}_group",
        ]
        fmts = [None, None, ".2f", ".2e", ".2e", ".2f", ".2e", ".2f"]
        for var, fmt in zip(vars, fmts):
            df_unique = df[var].dropna().unique()
            text_str, val = _get_text(df_unique, fmt)
            if var in [f"op_window_at_{eff}_group"] and val is not None:
                if val <= 0:
                    text_str = "{:.1f}".format(val) + ",NW "
            text_eff[var] = text_str

        texts_eff.append(text_eff)

    texts_eff_str = []
    for i, text_eff in enumerate(texts_eff):
        text_eff_str = "\n\n".join([f"{k}: {v}" for k, v in text_eff.items() if k != "FOMS"])
        texts_eff_str.append({"title": text_eff["FOMS"], "content": text_eff_str})

    # Create a grid layout of 1 row and 4 columns for the four side-by-side sections
    gs = gridspec.GridSpecFromSubplotSpec(1, 4, subplot_spec=ax, wspace=1)

    # Add the strings to the corresponding positions
    # First column for text1
    ax1 = fig.add_subplot(gs[0, 0])
    ax1.text(
        0.5,
        0.7,
        "General FOMS",
        ha="center",
        va="center",
        fontsize=1.75 * em,
        weight="bold",
    )
    ax1.text(0.5, -0.2, text1_content, ha="center", va="center", fontsize=1.5 * em)
    ax1.axis("off")

    # Next three columns for texts_eff
    for i in range(3):
        ax = fig.add_subplot(gs[0, i + 1])
        title = texts_eff_str[i]["title"]
        content = texts_eff_str[i]["content"]
        ax.text(
            0.5,
            0.7,
            f"$\mathbf{{{title}}}$",
            ha="center",
            va="center",
            fontsize=1.75 * em,
        )
        ax.text(
            0.5,
            0.0,
            content,
            ha="center",
            va="center",
            fontsize=1.5 * em,
            multialignment="center",
        )
        ax.axis("off")


def _generate_plots(df_da2, df_da1, df_raw, groupby, kind, y_max_PCR_linear):
    df_raw_grouped = df_raw.groupby(groupby)
    group_id = 1
    fig_list = []
    for name, group_df_raw in df_raw_grouped:
        group_details = ", ".join([f"{col}={name[i]}" for i, col in enumerate(groupby)])

        group_df_da1 = df_da1.loc[(df_da1[groupby] == name).all(axis=1)]
        group_df_da2 = df_da2.loc[(df_da2[groupby] == name).all(axis=1)]

        # Define a grid layout for your figure
        gs = gridspec.GridSpec(3, 2, height_ratios=[1, 1.5, 0.5])  # This gives half the height to the third row. Adjust as needed.
        fig_group = plt.figure(figsize=(28, 28))

        # Replace your old axs_group assignments with these:
        axs_group = []
        for r in range(2):  # For the top two rows
            row = []
            for c in range(2):
                row.append(fig_group.add_subplot(gs[r, c]))
            axs_group.append(row)
        axs_group = np.array(axs_group)  # Convert list of lists to a numpy array for consistency

        # Now add the third, wide row for PCR stats
        ax_pcr_stats = fig_group.add_subplot(gs[2, :])  # This will span both columns

        # plotting raw data

        # fig_group, axs_group = plt.subplots(nrows=3, ncols=2, figsize=(28, 20))
        _plot_pcr_linear(axs_group[0, 0], group_df_raw, y_max_PCR_linear=y_max_PCR_linear)
        _plot_pcr_dcr_log(axs_group[0, 1], group_df_raw)

        # plotting histograms
        xlim = list(axs_group[0, 0].get_xlim())
        df_hist_derf = group_df_da1[
            [
                f"pcr_I_at_90_{kind}",
                f"pcr_I_at_95_{kind}",
                f"pcr_I_at_99_{kind}",
                "dcr_I_at_budget",
                "switching_current_A",
            ]
        ]
        _plot_histogram(df_hist_derf, fig_group, axs_group[1, 0], xlim=xlim, xticks=None, kind=kind)  # returns a histogram

        # adding efficiency plots
        _plot_efficiency_curve(
            group_df_da1,
            group_df_da2,
            axs_group[1, 1],
        )

        # Add efficiency plot to axs_group[1,1]

        # adding da2 stats
        _add_pcr_stat(ax_pcr_stats, fig_group, group_df_da2, kind=kind)

        for ax in [axs_group[1, 0], ax_pcr_stats]:
            ax.tick_params(axis="both", which="both", length=0, labelleft=False, labelbottom=False)
            for spine in ax.spines.values():
                spine.set_visible(False)
        title = group_details
        title_with_group_id = f"Group ID: {group_id}, {title}"  # Adding group_id to the title
        fig_group.suptitle(title_with_group_id, fontsize=1.5 * em)
        plt.tight_layout
        plt.close()
        fig_list.append(fig_group)
        group_id += 1
    return fig_list


def _analyze(
    df: pd.DataFrame,
    df_raw: pd.DataFrame,
    pcr0_pct_err: float,
    groupby,
):
    """
    Takes in input dataframe containing da1 data and computes ...

    Args:
        df: input dataframe containing da1 data
        pcr0_pct_err: cut off for error in PVR0 coming from derf fit

    Returns:
        ...
    """
    # add the fit_quality column
    mask = df["measurement_type_name"].isin(TARGET_TYPES)

    df.loc[mask, "fom_quality_derf"] = df.loc[mask].apply(
        lambda row: "bad" if pd.isnull(row["PCR0_derf_pct_err"]) or row["PCR0_derf_pct_err"] > pcr0_pct_err else "good",
        axis=1,
    )

    fig = _get_figure(df, df_raw)
    df_PCR_da2_foms = _generate_df_stats(df, groupby)
    return df_PCR_da2_foms, fig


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


def compute_pcr_da2(
    die_id,
    wafer_name: str = "",
    dataset_id: int = None,
    group_by: list = [
        "measurement_type_name",
        "temperature_k",
        "device_group_id",
        "width_detector_um",
    ],
    pcr0_pct_err: float = 3.0,
    y_max_PCR_linear: float = 1.0e6,
) -> AnalysisFunctionOutput:
    """

    Note:

        This function does the following:
        - the input is PCR da1 data augeneted with device design parameters
        - the data can be at one or more temperatures
        - the function groups the data by the default grouping groupby
        - groupby = ['measurement_type_name', 'temperature_k', 'device_group_id', 'width_detector_um']
        - the function then computes some relevant statistics for each group


    Args:
        die_id: die id for the analysis
        wafer_name:
        dataset_id:
        die_x:
        die_y:
        pcr0_pct_err: minimal tolerated error for PCR0 parameter

    Returns:
        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
            'measurement_type_name'
            'temperature_k'
            'device_group_id'
            'width_detector_um'

            'num_PCR_analysis_failed': int # total number of da2 da1 analysis that failed in in this group
            'num_PCR_analysis_succeeded': int # total number of da2 da1 analysis that succeeded in in this group
            'total_PCR_FOM_good' : int # total number of good PCR FOM's in this group

            'dcr_budget': float # dark count budget calculated per device based on length of device
            'dcr_I_at_budget_min' : float # min of currents which the devices in the group reach the dark count budget
            'I_switch_min': float # min of the switching currents in the group
            'I_sw_mean': float # mean of the switching currents in the group
            'I_sw_std': float # standard deviation of the switching currents in the group
            'I_sw_std_r_mean_pct': float # (I_sw_std/I_sw_mean)*100
            'num_plat_90_pos_derf': float # number of devices with a positive plateau at 90% efficiency
            'num_plat_90_neg_derf': float # number of devices with a negative plateau at 90% efficiency
            'yield_percent_90_derf': float # (num_plat_90_pos_derf/num_PCR_analysis_succeeded)*100
            'plat_size_at_90_derf_mean': float # mean of the positive plateau sizes at 90% efficiency in the group
            'plat_size_at_90_derf_stdv_pct': float # std of the positive plateau sizes at 90% efficiency in the group
            'op_window_at_90_derf':float # (max of current at which device reaches 90% efficiency) -
                (min of current at which device reaches dcr budget)
            'num_plat_95_pos_derf': float # number of devices with a positive plateau at 95% efficiency
            'num_plat_95_neg_derf': float # number of devices with a negative plateau at 95% efficiency
            'yield_percent_95_derf'(num_plat_95_pos_derf/num_PCR_analysis_succeeded)*100
            'plat_size_at_95_derf_mean': float # mean of the positive plateau sizes at 95% efficiency in the group
            'plat_size_at_95_derf_stdv_pct': float # std of the positive plateau sizes at 95% efficiency in the group
            'op_window_at_95_derf':float # (max of current at which device reaches 95% efficiency) -
                (min of current at which device reaches dcr budget)
            'num_plat_99_pos_derf': float # number of devices with a positive plateau at 99% efficiency
            'num_plat_99_neg_derf': float # number of devices with a negative plateau at 99% efficiency
            'yield_percent_99_derf'(num_plat_99_pos_derf/num_PCR_analysis_succeeded)*100
            'plat_size_at_99_derf_mean': float # mean of the positive plateau sizes at 99% efficiency in the group
            'plat_size_at_99_derf_stdv_pct': float # std of the positive plateau sizes at 99% efficiency in the group
            'op_window_at_99_derf':float # (max of current at which device reaches 99% efficiency) -
                (min of current at which device reaches dcr budget)
            'length_um'
            'device_id'
            'I_dcr_at_budget_group':float # current at which the entire group reaches the DCR budget
            'I_pcr_at_90_group': float # current at which group reaches 90% efficiency
            'op_window_at_90_group': float # (current at which the entire group reaches the DCR budget) -
                (current at which group reaches 90% efficiency)
            'I_pcr_at_95_group': float # current at which group reaches 95% efficiency
            'op_window_at_95_group': float # (current at which the entire group reaches the DCR budget) -
                (current at which group reaches 95% efficiency )
            'I_pcr_at_99_group': float # (current at which the entire group reaches the DCR budget) -
                (current at which group reaches 99% efficiency )
            'op_window_at_99_group': float # current at which group reaches 99% efficiency
            }

    """
    # get da1 level data
    function_name = "analyze_snspd_pcr"
    analyses = _get_da1_analyses(dataset_id, die_id, wafer_name, function_name)
    da2_input = _get_da1_data(analyses)
    # da2_input["die"] = [(die_x, die_y)] * len(da2_input)
    da2_input["wafer_id"] = wafer_name
    meas_ids = list(da2_input["measurement_id"].unique())

    # get raw data for the plots
    measurements = _get_measurements(wafer_name, dataset_id, die_id)
    mid_type_mapping = {m.id: m.type for m in measurements}
    df_raw_flood = _get_measurement_data(mid_type_mapping, measurement_types=TARGET_TYPES)
    meta_list = [
        "mask_id",
        "run_id",
        "measurement_id",
        "device_id",
        "device_group_id",
        "width_detector_um",
        "nwLength_sq",
        "temperature_k",
        "length_um",
        "die_x",
        "die_y",
        "die",
        "wafer_id",
        "add_WG_crossing",
    ]

    # Filter the meta_list to only include existing columns in da2_input
    existing_columns = [col for col in meta_list if col in da2_input.columns]

    # Select only those columns from da2_input
    df_metadata = da2_input[existing_columns]

    df_raw_flood = df_raw_flood.merge(df_metadata, on="measurement_id", how="inner")

    group_by = ["wafer_id", "die"] + group_by
    # Columns to check for being all None/NaN
    columns_to_check = group_by

    # Check in both da2_input and df_raw_flood
    for col in columns_to_check:
        for df_name, df in [("da2_input", da2_input), ("df_raw_flood", df_raw_flood)]:
            if col not in df.columns:
                raise ValueError(f"Missing expected group_by column '{col}' in {df_name}.")
            if df[col].isna().all():
                raise ValueError(f"Column '{col}' has all None/NaN values in {df_name}, cannot group by this column.")

    df_da2_foms_derf, fig = _analyze(
        da2_input,
        df_raw_flood,
        pcr0_pct_err=pcr0_pct_err,
        groupby=group_by,
    )

    dev_id_bad_fits = sum(df_da2_foms_derf["device_id_FOM_bad"], [])
    meas_id_bad_fits = sum(df_da2_foms_derf["meas_id_FOM_bad"], [])
    flags = list(df_da2_foms_derf["flags"].dropna().unique())

    fig_list = _generate_plots(
        df_da2_foms_derf,
        da2_input,
        df_raw_flood,
        group_by,
        kind="derf",
        y_max_PCR_linear=y_max_PCR_linear,
    )
    supplementary_plots = {f"fig_{i}": _convert_fig_to_bytes(fg) for i, fg in enumerate(fig_list)}
    output = df_da2_foms_derf.replace(np.nan, None).to_dict("list")

    # return df_da2_foms_derf, da2_input, df_raw_flood
    return AnalysisFunctionOutput(
        output=output,
        meta={
            "measurement_ids": [int(x) for x in meas_ids],
            "execution_flags": flags,
            "measurement_ids of bad da1 fits": meas_id_bad_fits,
            "device_ids of bad da1 fits": dev_id_bad_fits,
        },
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
