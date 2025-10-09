import ast
import platform

import pandas as pd
import numpy as np
from scipy import constants
from scipy.optimize import curve_fit
from scipy.stats import norm, gamma
from scipy.special import erfinv, erfc
from scipy.integrate import trapezoid
from lmfit.models import LinearModel

import matplotlib
from matplotlib import pyplot as plt
from matplotlib.ticker import EngFormatter

from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png

if platform.system().lower() == "darwin":
    matplotlib.use("macosx")
else:
    matplotlib.use("Agg")


def _get_raw_data(measurement_id):
    measurement = models.Measurement.query.get(measurement_id)
    df_raw = measurement_to_dataframe(measurement)
    df_raw["measurement_id"] = measurement_id
    return df_raw, measurement.test_meta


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


def _get_iv_columns(measurement_data):
    """

    Returns:
        np.array, np.array: voltage, current
    """

    v, i = "v", "i"

    if "voltage_snspd_measure_V" in measurement_data.columns:
        if len(measurement_data.voltage_snspd_measure_V.unique()) == 1:
            v = "voltage_source_applied_V"
        else:
            v = "voltage_snspd_measure_V"
        i = "current_measure_A"
    elif "voltage_source_applied_V" in measurement_data.columns:
        v = "voltage_source_applied_V"
        i = "current_measure_A"
    elif "current_source_applied_A" in measurement_data.columns:
        v = "voltage_measure_V"
        i = "current_source_applied_A"
    elif "voltage_V" in measurement_data.columns:
        v = "voltage_V"
        i = "current_A"
    elif "voltage_source_V" in measurement_data.columns:
        v = "voltage_snspd_measured"
        i = "current_measure"

    return measurement_data[v].to_numpy(), measurement_data[i].to_numpy()


def _get_test_conditions_key(metadata_dict, key, default_value=None):
    """
    Gets metadata from instruments under 'test_conditions' when the actual instrument name is
    unknown.
    Args:
        metadata_dict (dict): metadata dict which may contain 'test_conditions'
        key (str): key to look for under instruments
        default_value: If the key is not found, this value is returned
    """

    value = default_value
    if "test_conditions" in metadata_dict.keys():
        for instr in metadata_dict["test_conditions"].values():
            if isinstance(instr, dict):
                if key in instr.keys():
                    if isinstance(instr[key], str):
                        try:
                            value = ast.literal_eval(instr[key])
                        except ValueError as e:  # noqa
                            value = instr[key]
                    else:
                        value = instr[key]
            else:
                value = instr
    return value


def _iv_preprocess(
    voltage,
    current,
    i_ptp_A=0,
    v_ptp_V=0,
    compliance_V=np.inf,
    compliance_diff_V=0,
    compliance_A=np.inf,
    compliance_diff_A=0,
):
    """
    Electrical IV pre-processing:
    1) Open: (current peak-to-peak < i_ptp_A) OR (voltage peak-to-peak < v_ptp_V)
    2) Voltage compliance OR Current compliance

    Args:
        voltage (array): voltage in Volts
        current (array): current in Amps
        i_ptp_A (float): minimum current peak-to-peak in Amps
        v_ptp_V (float): minimum voltage peak-to-peak in Volts
        compliance_V (float): Voltage compliance (Volts)
        compliance_diff_V (float): effective_compliance_V = compliance_V - compliance_diff_V
        compliance_A (float): Current compliance (Amps)
        compliance_diff_A (float): effective_compliance_A = compliance_A - compliance_diff_A

    Returns:
        foms, mdata, flags, plots, preproc_passed
    """

    preproc_passed, flags, plots = True, [], []

    # Check for opens
    if np.ptp(current) < i_ptp_A:
        preproc_passed = False
        plots.append(
            _get_plot_dict(
                data={"x": current, "y": voltage},
                linestyle="None",
                color="grey",
                marker=".",
                label="_nolegend_",
            )
        )

    if preproc_passed and (np.ptp(voltage) < v_ptp_V):
        preproc_passed = False
        plots.append(
            _get_plot_dict(
                data={"x": current, "y": voltage},
                linestyle="None",
                color="grey",
                marker=".",
                label="_nolegend_",
            )
        )

    if preproc_passed:
        # Check for compliance
        effective_compliance_V = compliance_V - compliance_diff_V
        pass_compliance_V = np.abs(voltage) < effective_compliance_V
        effective_compliance_A = compliance_A - compliance_diff_A
        pass_compliance_A = np.abs(current) < effective_compliance_A
        pass_compliance = np.logical_and(pass_compliance_V, pass_compliance_A)
        failed_v = voltage[~pass_compliance]
        failed_i = current[~pass_compliance]
        voltage = voltage[pass_compliance]
        current = current[pass_compliance]
        if failed_v.shape[0]:
            plots.append(
                _get_plot_dict(
                    data={"x": failed_i, "y": failed_v},
                    linestyle="None",
                    color="grey",
                    marker=".",
                    label="compliance",
                )
            )
        plots.append(
            _get_plot_dict(
                data={"x": current, "y": voltage},
                linestyle="None",
                color="k",
                marker=".",
                label="_no_legend_",
            )
        )
        if len(voltage) <= 2:
            preproc_passed = False
    return flags, plots, preproc_passed, voltage, current


def _preprocess(
    measurement_data,
    metadata,
    i_ptp_A=1e-6,
    v_ptp_V=0,
    compliance_V=None,
    compliance_diff_V=0.1,
    compliance_A=None,
    compliance_diff_A=0,
):
    """

    Returns:
        preprocess_output (dict): {
            mdata (pd.DataFrame),
            flags (list of dicts),
            plots (dict),
            preprocess_passed (bool),
            processed_rawdata (pd.DataFrame)}
    """
    mdata = pd.DataFrame()  # noqa
    voltage, current = _get_iv_columns(measurement_data)
    source_type = _get_test_conditions_key(metadata_dict=metadata, key="source_type", default_value="current")
    if not compliance_V:
        # tries to get compliance from test conditions
        if source_type == "current":
            compliance_V = _get_test_conditions_key(metadata_dict=metadata, key="compliance_limit", default_value=np.inf)
        else:
            compliance_V = np.inf

    if not compliance_A:
        # tries to get compliance from test conditions
        if source_type == "voltage":
            compliance_A = _get_test_conditions_key(metadata_dict=metadata, key="compliance_limit", default_value=np.inf)
        else:
            compliance_A = np.inf

    flags, _, preproc_passed, voltage, current = _iv_preprocess(
        voltage,
        current,
        i_ptp_A=i_ptp_A,
        v_ptp_V=v_ptp_V,
        compliance_V=compliance_V,
        compliance_diff_V=compliance_diff_V,
        compliance_A=compliance_A,
        compliance_diff_A=compliance_diff_A,
    )
    processed_raw_df = measurement_data.copy()
    processed_raw_df["voltage"] = voltage
    processed_raw_df["current"] = current
    return processed_raw_df


def _analyze_and_get_output_dict(
    df,
    metadata,
    add_ms_foms=False,
    erf_p0=None,
    double_erf_p0=None,
    v_thresh=0.010,
    reweight_low_efficiency=False,
    dcr_budget=10000,
    pnrd_wires=100,
    pnrd_wire_length=5,
):
    # Dark counts (dcr) identified where attenuation is set to 9999
    # The rest is count rate (cr)
    df["isDCR"] = df["attenuation_dB"] == 9999
    dcr = df[df["isDCR"]]["count_rate_measured_cps"].values
    cr = df[~df["isDCR"]]["count_rate_measured_cps"].values
    i_bright = df[~df["isDCR"]]["current_measure_A"].values
    v_bright = df[~df["isDCR"]]["voltage_snspd_measure_V"].values
    i_dark = df[df["isDCR"]]["current_measure_A"].values
    v_dark = df[df["isDCR"]]["voltage_snspd_measure_V"].values

    # Run the analysis:
    output_dict = _analyze(
        i_bright,
        v_bright,
        cr,
        i_dark,
        v_dark,
        dcr,
        add_ms_foms,
        erf_p0=erf_p0,
        double_erf_p0=double_erf_p0,
        v_thresh=v_thresh,
        reweight_low_efficiency=reweight_low_efficiency,
    )

    # now add some metadata relevant for calculating on-chip detection efficiency (OCDE)
    keys_to_find = [
        "coupler_2_3_calib",
        "reference_power_dBm",
        "optical_power_coupler_1_dBm",
        "coupler_1_calib",
        "switching_current_A",
        "temperature_user1_k",
        "post_testmethod_temperature_user1_k",
    ]
    for key in keys_to_find:
        val = metadata.get("test_station_metadata", {}).get(key)
        val = None if val == "None" else val
        output_dict["foms"][key] = float(val) if val else None

    val = metadata.get("test_conditions", {}).get("KeysightLMS", {}).get("wavelength_start")
    output_dict["foms"]["wavelength"] = float(val) if val else None

    if "optical_power_coupler_2_dBm" in df.columns:
        y = df[~df["isDCR"]]["optical_power_coupler_2_dBm"].values
        value = y[np.where(i_bright == output_dict["foms"]["current_at_max_counts_A"].values)[0]]
        if max(y) > 1e10:
            output_dict["foms"]["optical_power_coupler_2_dBm"] = None
        else:
            output_dict["foms"]["optical_power_coupler_2_dBm"] = value
    else:
        output_dict["foms"]["optical_power_coupler_2_dBm"] = None

    output_dict["foms"]["power_at_snspd_dBm"] = _get_power_at_snspd(output_dict["foms"])
    output_dict["foms"]["photon_flux_at_snspd"] = _get_photon_flux_at_snspd(output_dict["foms"])
    output_dict["foms"]["OCDE"] = _get_OCDE(output_dict["foms"])
    output_dict["foms"]["IDE"] = _get_IDE(output_dict["foms"])
    output_dict["foms"]["IDE"] = _get_IDE(output_dict["foms"])

    # Now add OCDE to the plot
    ocde = output_dict["foms"]["photon_flux_at_snspd"].values
    if ocde:
        if ocde < 5 * np.max(cr):
            x = [min(i_bright), max(i_bright)]
            output_dict["plots"].append(
                _get_plot_dict(
                    data={
                        "x": x,
                        "y": ocde * np.ones_like(x),
                    },
                    linestyle="--",
                    color="k",
                    label="Estimated 100% OCDE",
                )
            )

    # manually fix the column order for backwards compatibility
    ms_columns_pcr, ms_columns_dcr, gamma_columns = [], [], []
    if add_ms_foms:
        try:
            ms_columns_dcr = [
                "dcr_power_I_scale_A",
                "dcr_power_I_scale_A_err",
                "dcr_power_I_thresh_A",
                "dcr_power_I_thresh_A_err",
                "dcr_power_RMSE",
            ]
        except Exception as e:
            print(f"An error occurred while processing: {e}")
    else:
        gamma_columns = [
            "pcr_gamma_I_scale_A",
            "pcr_gamma_I_scale_A_err",
            "pcr_gamma_I_shift_A",
            "pcr_gamma_I_shift_A_err",
            "pcr_gamma_PCR0",
            "pcr_gamma_PCR0_err",
            "pcr_gamma_shape_param",
            "pcr_gamma_shape_param_err",
            "pcr_gamma_RMSE",
        ]
    column_order = [
        "current_at_max_counts_A",
        "current_switch_dcr_A",
        "current_switch_pcr_A",
        "dcr_I_scale_A",
        "dcr_I_scale_A_err",
        "dcr_I_thresh_A",
        "dcr_I_thresh_A_err",
    ]
    if all(col in df.columns for col in ms_columns_dcr):
        column_order += ms_columns_dcr
    column_order += (
        [
            "pcr_double_erf_I_scale1_A",
            "pcr_double_erf_I_scale1_A_err",
            "pcr_double_erf_I_scale2_A",
            "pcr_double_erf_I_scale2_A_err",
            "pcr_double_erf_I_thresh1_A",
            "pcr_double_erf_I_thresh1_A_err",
            "pcr_double_erf_I_thresh2_A",
            "pcr_double_erf_I_thresh2_A_err",
            "pcr_double_erf_PCR0",
            "pcr_double_erf_PCR0_err",
        ]
        + ms_columns_pcr
        + [
            "pcr_erf_I_scale_A",
            "pcr_erf_I_scale_A_err",
            "pcr_erf_I_thresh_A",
            "pcr_erf_I_thresh_A_err",
            "pcr_erf_PCR0",
            "pcr_erf_PCR0_err",
        ]
        + gamma_columns
        + [
            "pcr_max",
            "coupler_2_3_calib",
            "reference_power_dBm",
            "optical_power_coupler_1_dBm",
            "coupler_1_calib",
            "switching_current_A",
            "temperature_user1_k",
            "post_testmethod_temperature_user1_k",
            "optical_power_coupler_2_dBm",
            "power_at_snspd_dBm",
            "photon_flux_at_snspd",
            "OCDE",
            "IDE",
            "dcr_RMSE",
            "pcr_double_erf_RMSE",
            "pcr_erf_RMSE",
            "wavelength",
            "plateau_length_90pct_uA",
            "plateau_slope_cps_per_uA",
            "current_at_90pct_uA",
            "current_at_end_uA",
            "rel_plateau_length_90pct",
            "counts_in_range_10kHz_1MHz",
        ]
    )
    output_dict["foms"] = output_dict["foms"][column_order]
    return output_dict


def _analyze(
    i_bright,
    v_bright,
    CR,
    i_dark,
    v_dark,
    DCR,
    add_ms_foms=False,
    v_thresh=0.010,
    reweight_low_efficiency=False,
    erf_p0=None,
    double_erf_p0=None,
    cr_filter_thresh=1e3,
    dcr_cr_filter_ratio=0.01,
):
    """
    Args:
        i_bright (array): current during bright count measurement
        v_bright (array): voltage during bright count measurement
        CR (array): count rate
        i_dark (array): current during dark count measurement
        v_dark (array): voltage during dark count measurement
        DCR (array): dark count rate
        add_ms_foms (bool): add material study foms
        v_thresh (float): voltage threshold to detect switching current
        reweight_low_efficiency (bool): If true, for curves that do not plateau,
            fit using weights proportional to slope
        erf_p0 (list): starting parameters for erf fit. If None, starting params are
            estimated. Params are ['PCR0', 'I_thresh_A', 'I_scale_A']
        double_erf_p0 (list): starting parameters for erf fit. If None, starting
            params are estimated. Params are ['PCR0', 'I_thresh1_A', 'I_scale1_A',
            'I_thresh2_A', 'I_scale2_A']
        cr_filter_thresh (float): count rate above which points will be filtered if
            the dark count / bright count ratio is also more than dcr_cr_filter_ratio
        dcr_cr_filter_ratio (float): ratio of dcr / cr above which points are filtered
            if cr is also more than cr_filter_thresh

    Returns:
        output_dict (dict): results with foms, mdata, flags, and plots
    """

    results = {"current_switch_pcr_A": None, "current_switch_dcr_A": None}

    df = pd.DataFrame(data=dict(ib=i_bright, vb=v_bright, cr=CR, id=i_dark, vd=v_dark, dcr=DCR))

    df.cr = df.cr - np.mean(df.cr[0:9])
    df.dcr = df.dcr - np.mean(df.dcr[0:9])

    df["pcr"] = df.cr - df.dcr
    df["i"] = df["ib"]

    # find switching current(s) and filter out normal region
    df["pcr_filtered"] = df["vb"] > v_thresh
    df["dcr_filtered"] = df["vd"] > v_thresh
    idx_b = df["pcr_filtered"].argmax()
    idx_d = df["dcr_filtered"].argmax()
    if idx_b > 0:
        results["current_switch_pcr_A"] = df.iloc[idx_b - 1].ib
    if idx_d > 0:
        results["current_switch_dcr_A"] = df.iloc[idx_d - 1].id

    # filter pcr when dcr gets large (as a fraction of cr)
    df["pcr_filtered"] = df["pcr_filtered"] | ((df.dcr / df.cr > dcr_cr_filter_ratio) & (df.cr > cr_filter_thresh))

    # if True in df["pcr_filtered"].values:
    #     # Find first filtered point and filter everything that follows.
    #     df["pcr_filtered"] = df.index >= df[df["pcr_filtered"]].index[0]

    # Get all indices where pcr_filtered is True
    true_indices = df[df["pcr_filtered"]].index

    # Initialize filter start index
    filter_start_idx = None

    for idx in true_indices:
        # Define before and after indices
        before_indices = [idx - 2, idx - 1]
        after_indices = [idx + 1, idx + 2]

        # Ensure indices exist within the DataFrame range
        before_valid = all(i in df.index for i in before_indices)
        after_valid = all(i in df.index for i in after_indices)

        if before_valid and after_valid:
            # Get boolean values for before and after indices
            before_values = df.loc[before_indices, "pcr_filtered"].tolist()
            after_values = df.loc[after_indices, "pcr_filtered"].tolist()

            # If both before values are False and both after values are True → Trigger Full Filtering
            if all(v is False for v in before_values) and all(v is True for v in after_values):
                filter_start_idx = idx  # Mark this index to start filtering from
                break  # Stop checking further

    # Ensure isolated `True` values are preserved
    if filter_start_idx is not None:
        mask = df.index >= filter_start_idx  # Create a boolean mask

        # Apply filtering only to rows that were originally False
        df.loc[mask & ~df.index.isin(true_indices), "pcr_filtered"] = True

    # Now also filter individual bad points
    df["pcr_filtered"] = df["pcr_filtered"] | ((df.pcr < 0) | (df.pcr.diff() / df.pcr < -0.1))

    # make sure everything after max dcr is filtered
    idx_d = df[~df["dcr_filtered"]].dcr.argmax()
    df["dcr_filtered"] = df["dcr_filtered"] | (df.index > idx_d) | (df.id > df.iloc[idx_d].id)

    # Now run whatever fit routines you want
    results["pcr_erf_fit"] = _fit_pcr_erf(
        df,
        plot=False,
        reweight_low_efficiency=reweight_low_efficiency,
        initial_params=erf_p0,
    )

    results["pcr_double_erf_fit"] = _fit_pcr_double_erf(
        df,
        plot=False,
        PCR0_init=results["pcr_erf_fit"]["foms"]["pcr_erf_PCR0"],
        loc_init=results["pcr_erf_fit"]["foms"]["pcr_erf_I_thresh_A"],
        scale_init=results["pcr_erf_fit"]["foms"]["pcr_erf_I_scale_A"],
        reweight_low_efficiency=reweight_low_efficiency,
        initial_params=double_erf_p0,
    )

    if add_ms_foms:
        try:
            results["dcr_power_fit"] = _fit_dcr_power(df, plot=False)
        except Exception:
            print("DCR power law fit failed")
    # skip gamma for MS
    else:
        results["pcr_gamma_fit"] = _fit_pcr_gamma(df, plot=False)

    results["dcr_fit"] = _fit_dcr_least_squares(df, plot=False)

    # Grab some separate foms
    results["pcr_max"] = df[~df["pcr_filtered"]].pcr.max()
    results["current_at_max_counts_A"] = df[df.pcr == results["pcr_max"]].i.min()

    p_len, p_slope, p_start, p_end = _get_plateau_length_and_slope(df)
    results["plateau_length_90pct_uA"] = p_len
    results["plateau_slope_cps_per_uA"] = p_slope
    results["current_at_90pct_uA"] = p_start
    results["current_at_end_uA"] = p_end

    # pass the data along
    results["data"] = df

    output_dict = _get_output_dict(results, add_ms_foms=add_ms_foms)
    return output_dict


def _get_power_at_snspd(foms_dict):
    try:
        p = (
            foms_dict["optical_power_coupler_2_dBm"]
            + foms_dict["coupler_2_3_calib"]
            + (foms_dict["reference_power_dBm"] - (foms_dict["optical_power_coupler_1_dBm"] + foms_dict["coupler_1_calib"])) / 2
        )
    except Exception:
        p = None
    return p


def _get_photon_flux_at_snspd(foms_dict):
    h = constants.Planck
    c = constants.speed_of_light
    try:
        P_dBm = foms_dict["power_at_snspd_dBm"].values
        P_W = 10 ** (P_dBm / 10 - 3)
        wavelength = foms_dict["wavelength"].values
        n = wavelength * P_W / (h * c)
    except Exception:
        n = None
    return n


def _get_OCDE(foms_dict):
    try:
        return foms_dict["pcr_max"] / foms_dict["photon_flux_at_snspd"]
    except Exception:
        return None


def _get_IDE(foms_dict):
    try:
        return foms_dict["pcr_max"] / foms_dict["pcr_double_erf_PCR0"]
    except Exception:
        return None


def _erf_model(x, A, loc, scale):
    return A * norm.cdf(x, loc, scale)


def _double_erf_model(x, A, loc1, scale1, loc2, scale2):
    return A * norm.cdf(x, loc1, scale1) * norm.cdf(x, loc2, scale2)


def _gamma_model(x, A, loc, scale, a):
    return A * gamma.cdf(x, a, loc, scale)


def _RMSE(ydata, yfit):
    """Calculate root mean square error"""
    return np.sqrt(np.mean((ydata - yfit) ** 2))


def _curve_fit_with_flags(fit_func, x, y, p0, yerr, **kwargs):
    try:
        p, c = curve_fit(fit_func, x, y, p0=p0, sigma=yerr, **kwargs)
        flags = None
    except (RuntimeError, TypeError) as e:
        p = p0
        c = np.zeros([len(p), len(p)])
        flags = f"{str(e)}: Optimal parameters not found."
    return p, c, flags


def _get_plot_dict(
    data,
    plot_type="plot",
    row_idx=1,
    column_idx=1,
    x_label=None,
    y_label=None,
    axis_off=False,
    **plot_format,
):
    """
    Returns standard plot dictionary to be used as input for `get_aw_figure_dict()`
    The purpose of this function is to remind the designer what is needed to build a plot in PsiDA.

    Args:
        data (dict): dict containing plot data (e.g. 'x', 'y' for plot_type='plot'). Check
            the definition of the desired pyplot method.
        plot_type (str): matplotlib.pyplot plot type (e.g. 'plot', 'contourf')
        row_idx (int): subplot row index, starting at 1
        column_idx (int): subplot column index, starting at 1
        x_label (str): optional label for X axis
        y_label (str): optional label for Y axis
        axis_off (bool): optional flag to turn off all axis for the plot
        plot_format (kwargs): plot formatting specifications (label, color, marker, linestyle, etc)

    Returns:
        dict with keys 'plot_type', 'data', 'format', 'column_idx', 'row_idx'
    """
    return {
        "plot_type": plot_type,
        "data": data,
        "format": plot_format,
        "column_idx": column_idx,
        "row_idx": row_idx,
        "x_label": x_label,
        "y_label": y_label,
        "axis_off": axis_off,
    }


def _get_foms_dict(result_dict):
    pnames = result_dict["fit_output"]["param_names"]
    p = result_dict["fit_output"]["params"]
    c = result_dict["fit_output"]["covmat"]
    foms = dict(zip(pnames, p))
    foms.update(dict(zip([i + "_err" for i in pnames], np.sqrt(np.diag(c)))))
    foms_dict = {result_dict["fit_name"] + "_" + k: v for k, v in foms.items()}
    foms_dict[result_dict["fit_name"] + "_RMSE"] = result_dict["fit_output"]["RMSE"]
    return foms_dict


def _fit_pcr_erf(df, plot=False, reweight_low_efficiency=False, initial_params=None):
    # fit transformed data to a line to get starting params for nonlinear fit
    x = df[(~df["pcr_filtered"]) & (df.pcr > 0)].i.values
    y = df[(~df["pcr_filtered"]) & (df.pcr > 0)].pcr.values
    fit_func = _erf_model
    y_trans = np.sqrt(2) * erfinv(2 * 0.99 * y / max(y) - 1)
    r = np.polyfit(x, y_trans, 1)
    y_err = np.ones_like(y)

    if initial_params is None:
        # now use the starting fit to do the nonlinear least squares
        # for this model, use equal weights
        p0 = np.array([max(y), -r[1] / r[0], 1 / r[0]])
    else:
        p0 = initial_params
    normalization = np.array([1 / max(y), 1e6, 1e6])
    p, c, flags = _curve_fit_with_flags(fit_func, x * 1e6, y / max(y), p0 * normalization, y_err)
    p = p / normalization
    c = c / np.outer(normalization, normalization)

    # figure out if data plateaus
    if flags:
        data_did_not_plateau = True
    else:
        data_did_not_plateau = False

    if data_did_not_plateau and reweight_low_efficiency:
        ysmooth = pd.Series(y).rolling(3).mean()
        weight = ysmooth.diff()
        weight = weight.fillna(value=0).clip(lower=1e-6)

        yerr = 1 / np.sqrt(weight.values)
        p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, yerr)
        flags = "Using alternative weights"

    if plot:
        plt.plot(x, y, ".")
        plt.plot(x, fit_func(x, *p))
        plt.plot(x, fit_func(x, *p0), "--")
        plt.show()

    result_dict = {
        "fit_name": "pcr_erf",
        "fit_output": {
            "param_names": ["PCR0", "I_thresh_A", "I_scale_A"],
            "params": p,
            "covmat": c,
            "RMSE": _RMSE(y, fit_func(x, *p)),
            "initial_params": p0,
            "fit_func": "_erf_model(x, A, loc, scale))",
            "x_data": x,
            "y_data": y,
            "y_fit": fit_func(x, *p),
            "flags": flags,
        },
    }
    result_dict["foms"] = _get_foms_dict(result_dict)
    return result_dict


def _fit_pcr_double_erf(
    df,
    plot=False,
    loc_init=None,
    scale_init=None,
    PCR0_init=None,
    reweight_low_efficiency=False,
    initial_params=None,
):
    # fit transformed data to a line to get starting params for nonlinear fit
    x = df[(~df["pcr_filtered"]) & (df.pcr > 0)].i.values
    y = df[(~df["pcr_filtered"]) & (df.pcr > 0)].pcr.values
    fit_func = _double_erf_model
    y_trans = np.sqrt(2) * erfinv(2 * 0.99 * y / max(y) - 1)
    r = np.polyfit(x, y_trans, 1)

    # now use the starting fit to do the nonlinear least squares
    # for this model, use modified Poisson weights
    x = df[(~df["pcr_filtered"])].i.values
    y = df[(~df["pcr_filtered"])].pcr.values
    dcr = df[~df["pcr_filtered"]].dcr.values
    loc0 = loc_init if loc_init else -r[1] / r[0]
    scale0 = scale_init if scale_init else 1 / r[0]
    PCR0 = PCR0_init if PCR0_init else max(y)
    if initial_params is None:
        p0 = [PCR0, loc0, scale0, loc0 * 0.75, scale0 / 2]
    else:
        p0 = initial_params
    # Use modified Poisson weights, where variance equals mean. Propagate uncertainty
    # from cr and dcr (poisson processes) to pcr ( = cr - dcr):
    #     V_pcr = cr + dcr  = pcr + 2 dcr
    # Also, set variance to 1 when counts are 0, so as to not give those points infinite weight.
    # A more correct way to do it would be maximum likelihood estimation with the Poisson
    # distribution, but least-squares with Poisson-like weights is a good alternative
    # for large count rates, where Poisson is approximately normal.
    yerr = [1 if i == 0 else i for i in np.sqrt(y + 2 * dcr)]
    p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, yerr)

    # figure out if data plateaus
    if (flags) or (max(y) < 0.5 * PCR0):
        data_did_not_plateau = True
    else:
        data_did_not_plateau = False

    if data_did_not_plateau and reweight_low_efficiency:
        ysmooth = pd.Series(y).rolling(3).mean()
        weight = ysmooth.diff()
        weight = weight.fillna(value=0).clip(lower=1e-6)

        yerr = 1 / np.sqrt(weight.values)
        p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, yerr)
        flags = "Using alternative weights"

    if plot:
        plt.errorbar(x, y, yerr=yerr, fmt=".")
        plt.plot(x, fit_func(x, *p))
        plt.plot(x, fit_func(x, *p0), "--")
        plt.show()

    result_dict = {
        "fit_name": "pcr_double_erf",
        "fit_output": {
            "param_names": [
                "PCR0",
                "I_thresh1_A",
                "I_scale1_A",
                "I_thresh2_A",
                "I_scale2_A",
            ],
            "params": p,
            "covmat": c,
            "RMSE": _RMSE(y, fit_func(x, *p)),
            "initial_params": p0,
            "fit_func": "_double_erf_model(x, A, loc1, scale1, loc2, scale2)",
            "x_data": x,
            "y_data": y,
            "y_fit": fit_func(x, *p),
            "flags": flags,
        },
    }
    result_dict["foms"] = _get_foms_dict(result_dict)
    return result_dict


def _fit_pcr_gamma(df, plot=False):
    # fit transformed data to a line to get starting params for nonlinear fit
    x = df[(~df["pcr_filtered"]) & (df.pcr > 0)].i.values
    y = df[(~df["pcr_filtered"]) & (df.pcr > 0)].pcr.values
    fit_func = _gamma_model
    y_trans = np.sqrt(2) * erfinv(2 * 0.99 * y / max(y) - 1)
    r = np.polyfit(x, y_trans, 1)

    # now use the starting fit to do the nonlinear least squares
    # for this model, use modified Poisson weights
    x = df[(~df["pcr_filtered"])].i.values
    y = df[(~df["pcr_filtered"])].pcr.values
    loc0 = -r[1] / r[0]
    shape0 = 20  # large shape param gets back to normal distribution
    scale0 = 1 / r[0] / shape0
    p0 = [max(y), loc0, scale0, shape0]
    yerr = [1 if i == 0 else i for i in np.sqrt(y)]
    p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, yerr)

    if plot:
        plt.errorbar(x, y, yerr=yerr, fmt=".")
        plt.plot(x, fit_func(x, *p))
        plt.plot(x, fit_func(x, *p0), "--")
        plt.show()

    result_dict = {
        "fit_name": "pcr_gamma",
        "fit_output": {
            "param_names": ["PCR0", "I_shift_A", "I_scale_A", "shape_param"],
            "params": p,
            "covmat": c,
            "RMSE": _RMSE(y, fit_func(x, *p)),
            "initial_params": p0,
            "fit_func": "_gamma_model(x, A, loc, scale, a)",
            "x_data": x,
            "y_data": y,
            "y_fit": fit_func(x, *p),
            "flags": flags,
        },
    }
    result_dict["foms"] = _get_foms_dict(result_dict)
    return result_dict


def _width_integration_model(x, A, loc, k, a, b):
    """
    Width integration model assumes a polynomial form for threshold current as a function
    of position along the wire where the photon is absorbed. PCR is obtained by integrating
    the error function along the width of the wire.

    Args:
        x (np.array): bias current
        A (float): normalization of PCR curve
        loc (float): mean threshold current
        k (float): width of error function (normalized be loc)
        a (float): fourth-order coefficient
        b (float): quadratic coefficient

    Result:
        result (np.array): model of photon count rate at each bias current given
    """
    y = np.linspace(-0.5, 0.5, num=1001)  # points along wire width
    ithresh = a * y**4 + b * y**2 + loc
    ithresh_for_int = np.outer(np.ones_like(x), ithresh)
    x_for_int = np.outer(x, np.ones_like(ithresh))

    integrand = 0.5 * erfc((ithresh_for_int - x_for_int) / (np.sqrt(2) * k * ithresh_for_int))
    result = A * trapezoid(integrand, x=y, axis=1)
    return result


def _exp_func(x, loc, scale):
    return np.exp((x - loc) / scale)


def _fit_dcr_least_squares(df, plot=False):
    # Transform data and fit to a line
    x = df[(~df["dcr_filtered"]) & (df.dcr > 0)].id.values
    y = df[(~df["dcr_filtered"]) & (df.dcr > 0)].dcr.values
    fit_func = _exp_func

    if len(x) != 0:
        y_trans = np.log(y)
        r = np.polyfit(x, y_trans, 1)

        # now do nonlinear least squares
        p0 = [-r[1] / r[0], 1 / r[0]]
        p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, None)
    else:
        p = np.array([9999, 1])
        p0 = p
        c = np.zeros([2, 2])
        flags = "No dark counts found"

    if plot:
        plt.plot(x, y, ".")
        plt.plot(x, fit_func(x, *p))
        plt.plot(x, fit_func(x, *p0), "--")
        plt.show()

    result_dict = {
        "fit_name": "dcr",
        "fit_output": {
            "param_names": ["I_thresh_A", "I_scale_A"],
            "params": p,
            "covmat": c,
            "RMSE": _RMSE(y, fit_func(x, *p)),
            "fit_func": "_exp_func(x, loc, scale)",
            "x_data": x,
            "y_data": y,
            "y_fit": fit_func(x, *p),
            "flags": flags,
        },
    }
    result_dict["foms"] = _get_foms_dict(result_dict)
    return result_dict


def _get_plateau_length_and_slope(df: pd.DataFrame, plateau_pct=90):
    """
    find plateau by selecting 90% of max counts.
    Returns:
        plateau length (uA)
        slope (cps per uA)
        plateau start (uA)
        plateau end (uA)
    """
    p_len, p_slope = 0, 0

    dftmp = pd.DataFrame(dict(i=df.ib[~df.pcr_filtered], pcr=df.pcr[~df.pcr_filtered]))

    # select plateau
    dftmp["plateau"] = dftmp.pcr >= (dftmp.pcr.max() * plateau_pct / 100)

    x = 1e6 * dftmp[dftmp["plateau"]].i.values
    y = dftmp[dftmp["plateau"]].pcr.values

    p_len = np.ptp(x)
    p_slope = np.polyfit(x, y, 1)[0]
    p_start = np.min(x)
    p_stop = np.max(x)

    return p_len, p_slope, p_start, p_stop


def _get_output_dict(results, add_ms_foms=False):
    """
    Formats results as output_dict keys (foms, mdata, flags, plots)
    Args:
        results (dict): dictionary with results

    Returns:
        output_dict
    """
    foms, mdata, flags, plots = {}, {}, [], {}
    df = results["data"]

    # Foms
    for key, val in results.items():
        if key.endswith("fit"):
            foms.update(val["foms"])
    for key in [
        "current_switch_pcr_A",
        "current_switch_dcr_A",
        "pcr_max",
        "current_at_max_counts_A",
        "plateau_length_90pct_uA",
        "plateau_slope_cps_per_uA",
        "current_at_90pct_uA",
        "current_at_end_uA",
    ]:
        foms[key] = results[key]
    foms["rel_plateau_length_90pct"] = (foms["current_switch_pcr_A"] - foms["current_at_90pct_uA"] * 1e-6) / foms["current_switch_dcr_A"]
    foms["counts_in_range_10kHz_1MHz"] = True if (foms["pcr_max"] >= 10e3 and foms["pcr_max"] <= 1e6) else False
    # Mdata

    # Flags
    for key, val in results.items():
        if key.endswith("fit"):
            flag_str = val["fit_output"]["flags"]  # noqa

    # Plots
    plot_dict = _get_plot_dict(
        data={"x": df[~df["pcr_filtered"]].i, "y": df[~df["pcr_filtered"]].pcr},
        linestyle="None",
        color="C0",
        marker=".",
        label="PCR",
    )
    plots["pcr_not_filtered"] = plot_dict

    plot_dict = _get_plot_dict(
        data={"x": df[df["pcr_filtered"]].i, "y": df[df["pcr_filtered"]].pcr},
        linestyle="None",
        color="0.5",
        marker=".",
        label="_nolegend_",
    )
    plots["pcr_filtered"] = plot_dict

    plot_dict = _get_plot_dict(
        data={
            "x": results["pcr_erf_fit"]["fit_output"]["x_data"],
            "y": results["pcr_erf_fit"]["fit_output"]["y_fit"],
        },
        linestyle="-",
        color="C0",
        marker="None",
        label="Erf fit",
    )
    plots["pcr_erf_fit"] = plot_dict

    plot_dict = _get_plot_dict(
        data={
            "x": results["pcr_double_erf_fit"]["fit_output"]["x_data"],
            "y": results["pcr_double_erf_fit"]["fit_output"]["y_fit"],
        },
        linestyle="-",
        color="C1",
        marker="None",
        label="Double erf fit",
    )
    plots["pcr_double_erf_fit"] = plot_dict

    if add_ms_foms:
        try:
            plot_dict = _get_plot_dict(
                data={
                    "x": results["dcr_power_fit"]["fit_output"]["x_data"],
                    "y": results["dcr_power_fit"]["fit_output"]["y_fit"],
                },
                linestyle="-",
                color="C3",
                marker="None",
                label="_nolegend_",
            )
            plots["dcr_power_fit"] = plot_dict
        except Exception as e:
            print(f"An error occurred with DCR fit: {e}")

    else:
        plot_dict = _get_plot_dict(
            data={
                "x": results["pcr_gamma_fit"]["fit_output"]["x_data"],
                "y": results["pcr_gamma_fit"]["fit_output"]["y_fit"],
            },
            linestyle="-",
            color="C3",
            marker="None",
            label="Gamma fit",
        )
        plots["gamma_fit"] = plot_dict

    plot_dict = _get_plot_dict(
        data={"x": df[~df["dcr_filtered"]].id, "y": df[~df["dcr_filtered"]].dcr},
        linestyle="None",
        color="C2",
        marker=".",
        label="Dark counts",
    )

    plots["dcr_not_filtered"] = plot_dict

    plot_dict = _get_plot_dict(
        data={"x": df[df["dcr_filtered"]].id, "y": df[df["dcr_filtered"]].dcr},
        linestyle="None",
        color="0.5",
        marker=".",
        label="_nolegend_",
    )

    plots["dcr_filtered"] = plot_dict

    plot_dict = _get_plot_dict(
        data={
            "x": results["dcr_fit"]["fit_output"]["x_data"],
            "y": results["dcr_fit"]["fit_output"]["y_fit"],
        },
        linestyle="-",
        color="C2",
        marker="None",
        label="_nolegend_",
    )
    plots["dcr_exp_fit"] = plot_dict

    x = [df.i.min(), df.i.max()]
    A = results["pcr_double_erf_fit"]["fit_output"]["params"][0]
    y = np.ones_like(x) * A
    if A < 5 * df.pcr.max():
        plot_dict = _get_plot_dict(
            data={
                "x": x,
                "y": y,
            },
            linestyle="--",
            color="C1",
            label="Estimated 100% IDE",
        )
        plots["IDE"] = plot_dict
    try:
        foms_df = pd.DataFrame(foms)
    except ValueError as e:
        if str(e) == "If using all scalar values, you must pass an index":
            foms_df = pd.DataFrame(foms, index=[0])
        else:
            raise (e)
    output_dict = {"foms": foms_df, "mdata": mdata, "flags": flags, "plots": plots}
    # re-arrange column positions for foms
    output_dict["foms"] = output_dict["foms"].sort_index(axis=1)
    return output_dict


def _sum_erf_model(x, A1, A2, loc1, scale1, loc2, scale2):
    return A1 * norm.cdf(x, loc1, scale1) + A2 * norm.cdf(x, loc2, scale2)


def _power_func(i, p0, p1, p2):
    return p0 + p2 * np.power(i, p1)


def _fit_dcr_power(df, dcr_thresh=1000, plot=False):
    # Transform data and fit to a line
    x = df[(~df["dcr_filtered"]) & (df.dcr > dcr_thresh)].id.values
    x = x / 1e-6
    y = df[(~df["dcr_filtered"]) & (df.dcr > dcr_thresh)].dcr.values
    fit_func = _power_func

    if len(x) != 0:
        y_trans = np.log10(y)
        x_trans = np.log10(x)
        model_lin = LinearModel()
        out_lin = model_lin.fit(y_trans, x=x_trans)

        p0 = [0, out_lin.values["slope"], 10 ** out_lin.values["intercept"]]
        p, c, flags = _curve_fit_with_flags(fit_func, x, y, p0, None)
    else:
        p = np.array([9999, 1])
        p0 = p
        c = np.zeros([3, 3])
        flags = "No dark counts found"

    if plot:
        plt.figure(figsize=(20, 12))
        plt.plot(x * 1e-6, y, ".", label="data")
        plt.plot(x * 1e-6, fit_func(x, *p), label="power fit")
        plt.plot(x * 1e-6, fit_func(x, *p0), "--", label="power in fit")
        plt.legend()
        plt.show()

    result_dict = {
        "fit_name": "dcr_power",
        "fit_output": {
            "param_names": ["I_thresh_A", "I_scale_A"],
            "params": p,
            "covmat": c,
            "RMSE": _RMSE(y, fit_func(x, *p)),
            "fit_func": "_power_func_1(i, p0, p1, p2)",
            "x_data": x * 1e-6,
            "y_data": y,
            "y_fit": fit_func(x, *p),
            "flags": flags,
        },
    }
    result_dict["foms"] = _get_foms_dict(result_dict)
    return result_dict


def _get_length_um(device):
    device_metadata = device.cell.meta
    if "length_um" in device_metadata:
        return device_metadata.get("length_um")
    elif "length_nm" in device_metadata:
        return device_metadata.get("length_nm") / 1_000
    elif "nwLength_sq" in device_metadata:
        nwLength_sq = device_metadata.get("nwLength_sq")
        if "width_detector" in device_metadata or "current_carry_width" in device_metadata:
            width_detector = device_metadata.get("width_detector") or device_metadata.get("current_carry_width")
            if width_detector is None or nwLength_sq is None:
                raise ValueError(f"Check the param values. width_detector = {width_detector}, nwLength_sq = {nwLength_sq}")
            else:
                length_um = width_detector * nwLength_sq
        elif "width_detector_nm" in device_metadata or "current_carry_width_nm" in device_metadata:
            width_detector_nm = device_metadata.get("width_detector_nm") or device_metadata.get("current_carry_width_nm")
            if width_detector_nm is None or nwLength_sq is None:
                raise ValueError(f"Check the param values. width_detector = {width_detector}, nwLength_sq = {nwLength_sq}")
            else:
                length_um = width_detector_nm / 1_000 * nwLength_sq
    return length_um


def _get_da1_df(
    measurement_id,
    measurement_data,
    metadata,
    add_ms_foms=False,
    erf_p0=None,
    double_erf_p0=None,
    v_thresh=0.010,
    reweight_low_efficiency=False,
    dcr_budget=10000,
    pnrd_wires=100,
    pnrd_wire_length=5,
):
    # need to fix some weirdly named columns
    measurement_data.rename(
        {
            "current_measure": "current_measure_A",
            "voltage_snspd_measured": "voltage_snspd_measure_V",
        },
        axis=1,
        inplace=True,
    )

    # When DE3 is back or more than one channel per measurement the below if else will need to be added back
    # if "counter_channel" not in measurement_data.columns:
    output_dict = _analyze_and_get_output_dict(
        measurement_data,
        metadata=metadata,
        add_ms_foms=add_ms_foms,
        erf_p0=erf_p0,
        double_erf_p0=double_erf_p0,
        v_thresh=v_thresh,
        reweight_low_efficiency=reweight_low_efficiency,
        dcr_budget=dcr_budget,
        pnrd_wires=pnrd_wires,
        pnrd_wire_length=pnrd_wire_length,
    )
    foms, plots = output_dict["foms"], output_dict["plots"]

    # else:
    #     outputs = []
    #     for name, group in measurement_data.groupby("counter_channel"):
    #         single_output = _analyze_and_get_output_dict(
    #             group,
    #             metadata=metadata,
    #             add_ms_foms=add_ms_foms,
    #             erf_p0=erf_p0,
    #             double_erf_p0=double_erf_p0,
    #             v_thresh=v_thresh,
    #             reweight_low_efficiency=reweight_low_efficiency,
    #             dcr_budget=dcr_budget,
    #             pnrd_wires=pnrd_wires,
    #             pnrd_wire_length=pnrd_wire_length,
    #         )
    #         single_output["foms"]["counter_channel"] = name
    #         outputs.append(single_output)
    #     combined_output = _combine_output_dicts(*outputs)
    #     foms, plots = combined_output["foms"], combined_output["plots"]

    if add_ms_foms:
        measurement = models.Measurement.query.get(measurement_id)
        device = measurement.device
        length_um = _get_length_um(device)
        foms["PCR0_derf_pct_err"] = (foms["pcr_double_erf_PCR0_err"] / foms["pcr_double_erf_PCR0"]) * 100
        foms["dcr_budget"] = (dcr_budget / pnrd_wires) * (length_um / pnrd_wire_length)
        dcr_limit = foms.dcr_budget

        def interpolate_if_monotonic(x, y, y0):
            # Iterate through y to find monotonic increasing segments
            for i in range(len(y) - 1):
                if y[i] <= y0 <= y[i + 1] and y[i + 1] > y[i]:
                    # Found a monotonic increasing segment containing y0
                    x0 = np.interp(y0, [y[i], y[i + 1]], [x[i], x[i + 1]])
                    return x0
            # If not found, do something else (e.g., return None or handle differently)
            return None  # or handle otherwise
        dcr_I_at_budget = interpolate_if_monotonic(
            measurement_data[measurement_data['attenuation_dB'] == 9999]['current_measure_A'].values,
            measurement_data[measurement_data['attenuation_dB'] == 9999]['count_rate_measured_cps'].values,
            dcr_limit[0]
            )
        if dcr_I_at_budget is not None:
            foms["dcr_I_at_budget"] = dcr_I_at_budget
        else:
            foms["dcr_I_at_budget"] = np.log(dcr_limit) * foms.dcr_I_scale_A + foms.dcr_I_thresh_A
        pcr_limits = [0.90, 0.95, 0.99]
        i_ = np.linspace(0, 120e-6, 1000)
        for pcr_limit in pcr_limits:
            pcr_limit_s = int(pcr_limit * 100)
            foms[f"pcr_I_at_{pcr_limit_s}_derf"] = foms.apply(
                lambda row: np.interp(
                    pcr_limit,
                    _double_erf_model(
                        i_,
                        1,
                        row.pcr_double_erf_I_thresh1_A,
                        row.pcr_double_erf_I_scale1_A,
                        row.pcr_double_erf_I_thresh2_A,
                        row.pcr_double_erf_I_scale2_A,
                    ),
                    i_,
                ),
                axis=1,
            )

            foms[f"plat_size_at_{pcr_limit_s}_derf"] = foms.dcr_I_at_budget - foms[f"pcr_I_at_{pcr_limit_s}_derf"]
    return foms, plots


def _combine_output_dicts(*output_dicts):
    foms = pd.concat((f["foms"] for f in output_dicts), ignore_index=True)
    foms = foms.fillna(value=np.nan)

    flags = []
    mdata = pd.DataFrame()
    plots = []
    for i, output_i in enumerate(output_dicts):
        for p in output_i["plots"]:
            p["row_idx"] = i + 1
            plots.append(p)

        for f in output_i["flags"]:
            flags.append(f)

    return {"foms": foms, "mdata": mdata, "flags": flags, "plots": plots}


def _get_figure(plots_dict, df_da1, metadata, measurement_id):
    """Plot the results of the analysis."""

    pcr_not_filtered_x_data = plots_dict["pcr_not_filtered"]["data"]["x"]
    pcr_not_filtered_y_data = plots_dict["pcr_not_filtered"]["data"]["y"]

    erf_x_fit = plots_dict["pcr_erf_fit"]["data"]["x"]
    erf_y_fit = plots_dict["pcr_erf_fit"]["data"]["y"]

    derf_x_fit = plots_dict["pcr_double_erf_fit"]["data"]["x"]
    derf_y_fit = plots_dict["pcr_double_erf_fit"]["data"]["y"]

    pcr_x_filtered = plots_dict["pcr_filtered"]["data"]["x"]
    pcr_y_filtered = plots_dict["pcr_filtered"]["data"]["y"]

    dcr_x_not_filtered_data = plots_dict["dcr_not_filtered"]["data"]["x"]
    dcr_y_not_filtered_data = plots_dict["dcr_not_filtered"]["data"]["y"]

    dcr_x_fit = plots_dict["dcr_exp_fit"]["data"]["x"]
    dcr_y_fit = plots_dict["dcr_exp_fit"]["data"]["y"]

    dcr_I_at_budget = df_da1["dcr_I_at_budget"][0]
    dcr_budget = df_da1["dcr_budget"][0]

    derf_PCR0 = df_da1["pcr_double_erf_PCR0"][0]
    # print(derf_PCR0)
    pcr_I_at_99_derf = df_da1["pcr_I_at_99_derf"][0]
    pcr_I_at_95_derf = df_da1["pcr_I_at_95_derf"][0]
    pcr_I_at_90_derf = df_da1["pcr_I_at_90_derf"][0]

    fig, ax = plt.subplots(nrows=1, ncols=2, figsize=(20, 10))

    # wafer_id = group_name[0]
    # die = group_name[1]

    measurement = models.Measurement.query.get(measurement_id)
    device = measurement.device
    length_um = _get_length_um(device)
    figure_title = _get_title(measurement, metadata)

    # linear scale plots
    ax[0].scatter(
        pcr_not_filtered_x_data,
        pcr_not_filtered_y_data,
        alpha=0.9,
        marker=".",
        s=60,
        color="black",
        label="PCR Data",
    )
    ax[0].scatter(pcr_x_filtered, pcr_y_filtered, label="filtered_PCR_data", color="grey")
    ax[0].scatter(
        dcr_x_not_filtered_data,
        dcr_y_not_filtered_data,
        alpha=0.9,
        marker="*",
        s=60,
        color="black",
        label=f"DCR Data\nmeasurement_id: {measurement_id}",
    )

    ax[0].plot(erf_x_fit, erf_y_fit, linestyle="dotted", label="erf_fit", linewidth=1.5)
    ax[0].plot(derf_x_fit, derf_y_fit, linestyle="dashed", label="derf_fit", linewidth=2)

    ax[0].plot(
        dcr_x_fit,
        dcr_y_fit,
        linestyle="dashed",
        label="dcr_fit",
        linewidth=2,
        color="grey",
    )

    ax[0].axhline(
        y=derf_PCR0,
        alpha=0.8,
        color="magenta",
        label="derf_PCR0 = {:.2f}".format(derf_PCR0),
        linestyle="dashdot",
    )
    ax[0].axvline(
        x=dcr_I_at_budget,
        alpha=0.8,
        color="red",
        label="I_at_dcr__budget = {:.2e}".format(dcr_I_at_budget),
        linestyle="dashdot",
    )
    ax[0].axvline(
        x=pcr_I_at_99_derf,
        alpha=0.8,
        color="green",
        label="I_at_99_eff = {:.2e}".format(pcr_I_at_99_derf),
        linestyle="dashdot",
    )
    ax[0].axvline(
        x=pcr_I_at_95_derf,
        alpha=0.8,
        color="purple",
        label="I_at_95_eff = {:.2e}".format(pcr_I_at_95_derf),
        linestyle="dashdot",
    )
    ax[0].axvline(
        x=pcr_I_at_90_derf,
        alpha=0.8,
        color="blue",
        label="I_at_90_eff = {:.2e}".format(pcr_I_at_90_derf),
        linestyle="dashdot",
    )

    ax[0].xaxis.set_major_formatter(EngFormatter())
    ax[0].xaxis.set_minor_formatter(EngFormatter(places=1))
    ax[0].yaxis.set_major_formatter(EngFormatter())
    ax[0].yaxis.set_minor_formatter(EngFormatter())
    ax[0].set(xlabel="current_measure_A", ylabel="count_rate_measured_cps")
    ax[0].legend(loc="upper left", bbox_to_anchor=(1, 1))
    ax[0].grid()

    # Log scale plots
    ax[1].scatter(
        dcr_x_not_filtered_data,
        dcr_y_not_filtered_data,
        alpha=0.9,
        marker="*",
        s=60,
        color="black",
        label=f"DCR Data \nMeasurement: {measurement_id}\n length_um:{length_um}",
    )
    ax[1].plot(
        dcr_x_fit,
        dcr_y_fit,
        linestyle="dashed",
        label="dcr_fit",
        linewidth=2,
        color="grey",
    )
    ax[1].axhline(
        y=dcr_budget,
        alpha=0.8,
        color="blue",
        label="dcr_budget = {:.2f}".format(dcr_budget),
        linestyle="dotted",
    )
    ax[1].axvline(
        x=dcr_I_at_budget,
        alpha=0.8,
        color="red",
        label="I_at_dcr__budget = {:.2e}".format(dcr_I_at_budget),
        linestyle="dashdot",
    )
    ax[1].set_yscale("log")

    ax[1].xaxis.set_major_formatter(EngFormatter())
    ax[1].xaxis.set_minor_formatter(EngFormatter(places=1))
    ax[1].yaxis.set_major_formatter(EngFormatter())
    ax[1].set(xlabel="current_measure_A", ylabel="count_rate_measured_cps")
    ax[1].legend(loc="upper left", bbox_to_anchor=(1, 1))
    ax[1].grid()
    ax[1].set_ylim(bottom=0.5)
    plt.suptitle(figure_title, fontsize=16)
    plt.tight_layout()
    return fig


def _get_title(measurement, metadata):
    device = measurement.device
    die = measurement.die
    cell_metadata = device.cell.meta
    temp = metadata["test_run"].get("temperature_k")

    # Create a title for both plots
    return (
        f"Device: {cell_metadata['device_id']}\n "
        f"Device Group: {cell_metadata['device_group_id']}\n "
        f"Measurement: {measurement.id}\n "
        f"Mask: {device.cell.mask_id}\n "
        f"Lot: {die.wafer.lot.name}\n "
        f"Wafer: {die.wafer.name}\n "
        f"Die: {(die.x, die.y)}\n"
        f"Run: {measurement.run.name}\n "
        f"Tester: {measurement.teststation.name}\n "
        f"Temp: {temp}K"
    )


def analyze_snspd_pcr(
    measurement_id,
    add_ms_foms=True,
    i_ptp_A=1e-6,
    v_ptp_V=0,
    compliance_V=None,
    compliance_diff_V=0.1,
    compliance_A=None,
    compliance_diff_A=0,
    erf_p0=None,
    double_erf_p0=None,
    v_thresh=0.010,
    reweight_low_efficiency=False,
    dcr_budget=10000,
    pnrd_wires=100,
    pnrd_wire_length=5,
) -> AnalysisFunctionOutput:
    """
    Args:
        measurement_id (int): Measurement ID.
        add_ms_foms (bool):
        i_ptp_A (float):
        v_ptp_V (float):
        compliance_V (float):
        compliance_diff_V (float):
        compliance_A (float):
        compliance_diff_A (float):
        erf_p0 (float):
        double_erf_p0 (float):
        v_thresh (float):
        reweight_low_efficiency (bool):
        dcr_budget (float):
        pnrd_wires (int):
        pnrd_wire_length(int):

    Returns:
        This function returns the output dictionary  relevant FOM's related to the PCR curve of SNSPD's

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
            }

        :code:`output`: ::

            {
                'current_at_max_counts_A':Float
                'current_switch_dcr_A': Float
                'current_switch_pcr_A': Float
                'dcr_I_scale_A': Float
                'dcr_I_scale_A_err': Float
                'dcr_I_thresh_A': Float
                'dcr_I_thresh_A_err': Float
                'dcr_power_I_scale_A': Float
                'dcr_power_I_scale_A_err': Float
                'dcr_power_I_thresh_A': Float
                'dcr_power_I_thresh_A_err': Float
                'dcr_power_RMSE': Float
                'pcr_double_erf_I_scale1_A': Float
                'pcr_double_erf_I_scale1_A_err': Float
                'pcr_double_erf_I_scale2_A': Float
                'pcr_double_erf_I_scale2_A_err': Float
                'pcr_double_erf_I_thresh1_A': Float
                'pcr_double_erf_I_thresh1_A_err': Float
                'pcr_double_erf_I_thresh2_A': Float
                'pcr_double_erf_I_thresh2_A_err': Float
                'pcr_double_erf_PCR0': Float
                'pcr_double_erf_PCR0_err': Float
                'pcr_erf_I_scale_A': Float
                'pcr_erf_I_scale_A_err': Float
                'pcr_erf_I_thresh_A': Float
                'pcr_erf_I_thresh_A_err': Float
                'pcr_erf_PCR0': Float
                'pcr_erf_PCR0_err': Float
                'pcr_max': Float
                'coupler_2_3_calib': Float
                'reference_power_dBm': Float
                'optical_power_coupler_1_dBm': Float
                'coupler_1_calib': Float
                'switching_current_A': Float
                'temperature_user1_k': Float
                'post_testmethod_temperature_user1_k': Float
                'optical_power_coupler_2_dBm': Float
                'power_at_snspd_dBm': Float
                'photon_flux_at_snspd': Float
                'IDE': Float
                'dcr_RMSE': Float
                'pcr_double_erf_RMSE': Float
                'pcr_erf_RMSE': Float
                'wavelength': Float
                'plateau_length_90pct_uA': Float
                'plateau_slope_cps_per_uA': Float
                'current_at_90pct_uA': Float
                'current_at_end_uA': Float
                'rel_plateau_length_90pct': Float
                'counts_in_range_10kHz_1MHz': Boolean,
                'PCR0_derf_pct_err': Float
                'dcr_budget': Float
                'dcr_I_at_budget': Float
                'pcr_I_at_90_derf': Float
                'plat_size_at_90_derf': Float
                'pcr_I_at_95_derf': Float
                'plat_size_at_95_derf': Float
                'pcr_I_at_99_derf': Float
                'plat_size_at_99_derf': Float

            }
    """

    df_raw, metadata = _get_raw_data(measurement_id)
    df_processed = _preprocess(
        df_raw,
        metadata,
        i_ptp_A=i_ptp_A,
        v_ptp_V=v_ptp_V,
        compliance_V=compliance_V,
        compliance_diff_V=compliance_diff_V,
        compliance_A=compliance_A,
        compliance_diff_A=compliance_diff_A,
    )
    df_da1, plots = _get_da1_df(
        measurement_id,
        df_processed,
        metadata,
        add_ms_foms=add_ms_foms,
        erf_p0=erf_p0,
        double_erf_p0=double_erf_p0,
        v_thresh=v_thresh,
        reweight_low_efficiency=reweight_low_efficiency,
        dcr_budget=dcr_budget,
        pnrd_wires=pnrd_wires,
        pnrd_wire_length=pnrd_wire_length,
    )

    df_da1_dict = df_da1.replace(np.nan, None).to_dict("records")[0]
    mainfig = _get_figure(plots, df_da1, metadata, measurement_id)
    return AnalysisFunctionOutput(
        output=df_da1_dict,
        summary_plot=matplotlib_fig_to_png(mainfig),
        measurement_id=measurement_id,
    )
