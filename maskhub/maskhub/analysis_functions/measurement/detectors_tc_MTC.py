import pandas as pd
import numpy as np
from scipy.optimize import curve_fit
from scipy.constants import elementary_charge, Planck
from matplotlib import pyplot as plt
from maskhub import models
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png

from matplotlib.ticker import EngFormatter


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
    cell = (
        models.Cell.query.join(models.Mask)
        .filter(models.Mask.id == mask_id)
        .filter(models.Cell.name == device_id)
        .one()
    )
    return cell.meta


def _get_starting_params(temperature, resistance):
    """
    Choose starting parameters for the CPF model
    """
    df = pd.DataFrame(dict(T=temperature, R=resistance))

    Rn = df["R"].max()
    Tc = df.loc[df["R"] > Rn / 2, "T"].min()
    C = 1e-4 * 16 * 2 * np.pi * Planck / (Rn * elementary_charge**2)
    return [Tc, Rn, C]


def _cooper_pair_fluct_model(T, Tc, Rn, C):
    """
    Fit function for resistance vs temperature from Cooper-pair fluctuation
    model

    Args:
        T (np.array): Temperature in Kelvin
        Tc (float): Critical temperature (Kelvin)
        Rn (float): Normal state resisitance (Ohm)
        C (float): Dimensionless steepness parameter

    Returns:
        result (np.array): Resistance in Ohms
    """
    hbar = Planck / (2 * np.pi)
    t = T / Tc
    result = 1 + Rn * C * elementary_charge**2 / (16 * hbar * (t - 1))
    result = Rn / result
    result = np.clip(np.abs(result) * np.sign(t - 1), 0, None)
    return result


def _fit_CPF_model(df, fit_above_Tc_K_CPF, fraction_of_max_R_CPF):
    """
    Fit R vs T to the Cooper-pair fluctuation model

    Args:
        df (pd.DataFrame): needs columns R and T
    """
    Roffset = df["R"].min()

    p0 = _get_starting_params(df["T"], df["R"] - Roffset)
    Tc, Rn, C = p0
    df["CPF"] = (df["R"] > Roffset + Rn * fraction_of_max_R_CPF) & (
        df["T"] < Tc + fit_above_Tc_K_CPF
    )

    # Fit to Cooper pair fluctuaion model
    try:
        fit_params, cov = curve_fit(
            _cooper_pair_fluct_model,
            df.loc[df["CPF"], "T"],
            df.loc[df["CPF"], "R"] - Roffset,
            p0=p0,
        )
    except RuntimeError:
        fit_params, cov = (np.zeros_like(p0), np.zeros([len(p0), len(p0)]))

    df["CPF_fitted_R"] = Roffset + _cooper_pair_fluct_model(
        df.loc[df["CPF"], "T"], *fit_params
    )

    output_dict = dict(zip(["Tc", "Rn", "C"], fit_params))
    output_dict["StdErrs"] = dict(zip(["Tc", "Rn", "C"], np.sqrt(np.diag(cov))))
    tc_standard_error, rn_standard_error, c_standard_error = output_dict.pop(
        "StdErrs"
    ).values()
    # output_dict['CovMat'] = cov.tolist()
    output_dict["Tc_standard_error"] = tc_standard_error
    output_dict["Rn_standard_error"] = rn_standard_error
    output_dict["C_standard_error"] = c_standard_error
    output_dict["Roffset"] = Roffset

    return output_dict


def _fit_sigmoid_model(df, Tn_sigmoid, interval_for_sigmoid_fit):
    # Run the legacy fit from process team code
    r = _find_Tc(*_interp_data(df["T"], df["R"], 0.001), Tn_sigmoid, interval_for_sigmoid_fit)
    output_dict = {
        "Tc": r["Tc"],
        "delta_Tc": r["delta_Tc"],
        "R20K": r["R20K"],
        "fit_params": r["popt"],
        "Tc_10pct": r["Tc_10pct"],
        "Tc_90pct": r["Tc_90pct"],
    }
    return output_dict


def _sigmoid_func(x, a, b, c, d):
    """
    Sigmoidal fit of data
    Args:
        x (np.array): temperature parameter
        a (float): R20K_fit
        b (float): Slope of transition
        c (float): Tc_fit
        d (float): Res_offset_fit
    Returns:
        result (np.array): Resistance
    """
    return a / (1 + np.exp(-b * (x - c))) + d


def _interp_data(T, R, dT):
    """
    Interpolate raw data with given step size

    Args:
        T (np.array): raw temperature data in K
        R (np.array): raw resistance data in Ohms
        dT (float): step size for interpolation in K
    Returns:
        T_interp (np.array): interpolated temperature
        R_interp (np.array): interpolated resistance
    """
    df = pd.DataFrame(data={"temp": T, "resistance": R})
    df_sort = df.sort_values(by=["temp"])

    T_interp = np.arange(np.min(T), np.max(T), dT)
    R_interp = np.interp(T_interp, df_sort["temp"], df_sort["resistance"])

    return T_interp, R_interp


def _fit_Tc(temp, res, R20K, Tn_sigmoid, interval_for_sigmoid_fit):
    """
    Fit the warmupcooldown curve to extract Tc parameter

    Args:
        temp (np.array): temperature data
        res (np.array): resistance data
        R20K (float): R20K experimental value

    Returns:
        popt (np.array): fit parameters to sigmoidal curve
        pcov (np.array): covariance matrix for fit
    """

    # If user specified an `interval_for_sigmoid_fit` only take into account
    # resistance data within this interval
    if interval_for_sigmoid_fit is not None:
        lower_bound, upper_bound = interval_for_sigmoid_fit
        mask = (temp >= lower_bound) & (temp <= upper_bound)
        temp = temp[mask]
        res = res[mask]

    popt, pcov = curve_fit(
        _sigmoid_func, temp, res, bounds=(0, [R20K * 2, 100, Tn_sigmoid + 2, 10000])
    )
    return popt, pcov


def _find_Tc(T_interp, R_interp, Tn_sigmoid, interval_for_sigmoid_fit, RTc_thresh=0):
    """
    Legacy Tc fit to a sigmoidal curve

    Args:
        T_interp (np.array): Interpolated temperature array
        R_interp (np.array): Interpolated resistance array
        RTc_thresh (float): Relative range over which to interpolate for Tc.
            Default 0.

    Returns:
        output (dict): Dictionary containing all the results.

    """
    delta_T_Rn1 = Tn_sigmoid - 0.5
    delta_T_Rn2 = Tn_sigmoid + 0.5

    # Find R @ T=20K (+/- 0.5K)
    # R20K_i1 = np.argmin(np.abs(T_interp - 19.5))
    R20K_i1 = np.argmin(np.abs(T_interp - delta_T_Rn1))
    # R20K_i2 = np.argmin(np.abs(T_interp - 20.5))
    R20K_i2 = np.argmin(np.abs(T_interp - delta_T_Rn2))
    R20K = np.average(R_interp[R20K_i1 : R20K_i2 + 1])

    # Find Tc(temperature at which R = R20K / 2)
    try:
        popt, pcov = _fit_Tc(T_interp, R_interp, R20K, Tn_sigmoid, interval_for_sigmoid_fit)
        R_fit = _sigmoid_func(T_interp, *popt)
        R_offset_fit = popt[3]  # more robust than taking offset @4K

        RTc_corr = (R20K - R_offset_fit) / 2.0
        RTc = RTc_corr + R_offset_fit
        R_corr = R_interp - R_offset_fit
        R_corr_fit = R_fit - R_offset_fit
        RTc_i1 = np.argmin(np.abs(R_corr - (RTc_corr * (1 - RTc_thresh))))
        RTc_i2 = np.argmin(np.abs(R_corr - (RTc_corr * (1 + RTc_thresh))))

        Tc = np.average(T_interp[RTc_i1 : RTc_i2 + 1])

        # Find delta Tc (10% to 90% of R20K) <-- does not estimate curve well
        Tc_10pct_fit = T_interp[np.argmin(np.abs(R_corr_fit - (popt[0] * 0.1)))]
        Tc_90pct_fit = T_interp[np.argmin(np.abs(R_corr_fit - (popt[0] * 0.9)))]
        delta_Tc_fit = Tc_90pct_fit - Tc_10pct_fit

        Tc_10pct = T_interp[np.argmin(np.abs(R_corr - ((R20K - R_offset_fit) * 0.1)))]
        Tc_90pct = T_interp[np.argmin(np.abs(R_corr - ((R20K - R_offset_fit) * 0.9)))]
        delta_Tc = Tc_90pct - Tc_10pct
    except Exception as e:
        print(e)
        return dict(Tc=0, delta_Tc=0, R20K=0, Tc_10pct=0, Tc_90pct=0)
    return dict(
        R_fit=R_fit,
        R20K=R20K,
        RTc=RTc,
        Tc=Tc,
        Tc_10pct=Tc_10pct,
        Tc_90pct=Tc_90pct,
        delta_Tc=delta_Tc,
        Tc_10pct_fit=Tc_10pct_fit,
        Tc_90pct_fit=Tc_90pct_fit,
        delta_Tc_fit=delta_Tc_fit,
        popt=popt,
    )


def _analyze_RvsT(df, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug, interval_for_sigmoid_fit):
    """
    Accepts a dataframe with 'resistance_fitted_ohm', 'temperature_K',
    'exponent', and 'ramp_status' columns and analyzes for Tc and Tbkt.

    Args:
        fit_above_Tc_K_CPF (float): How many degrees Kelvin above Tc to fit to
            the Cooper pair fluctuation model.
        fraction_of_max_R_CPF (float): After finding the maximum resistance, Rmax, the CPF
            model fit will only try to fit above fraction_of_max_R_CPF * Rmax.

    Returns:
        output_dict (dict): formatted results
    """
    results = {}

    df["T"] = df["temperature_K"]
    df["R"] = df["resistance_fitted_ohm"]

    results_cpf = _fit_CPF_model(df, fit_above_Tc_K_CPF, fraction_of_max_R_CPF)
    results_cpf["function"] = "CPF"
    results_cpf["ramp_status"] = {1: "warmup", 2: "cooldown"}[
        df["ramp_status"].values[0]
    ]
    results_sigmoid = _fit_sigmoid_model(df, Tn_sigmoid, interval_for_sigmoid_fit)

    results_sigmoid["function"] = "sigmoid"
    results_sigmoid["ramp_status"] = {1: "warmup", 2: "cooldown"}[
        df["ramp_status"].values[0]
    ]
    results = [results_cpf, results_sigmoid]
    return results


def _get_figure(
    df_ramp_1,
    df_ramp_2,
    output_dict_CPF,
    output_dict_sigmoid,
    Tn_sigmoid,
    metadata,
    measurement_id,
):
    ramp_status = output_dict_CPF["ramp_status"]
    Tc_CPF = output_dict_CPF["Tc"]
    Rn_CPF = output_dict_CPF["Rn"]
    R_offset = output_dict_CPF["Roffset"]
    Tc_sigmoid = output_dict_sigmoid["Tc"]
    Rn_sigmoid = output_dict_sigmoid["R20K"]
    fit_params_sigmoid = output_dict_sigmoid["fit_params"]

    df_ramp = [df_ramp_1, df_ramp_2]
    df_ramp_non_empty = []
    for df in df_ramp:
        if not df.empty:
            df_ramp_non_empty.append(df)

    sigmoid_fitted_R = []
    for i in range(len(ramp_status)):
        l = _sigmoid_func(df_ramp_non_empty[i]["temperature_K"], *fit_params_sigmoid[i])
        sigmoid_fitted_R.append(l)

    if df_ramp_1.empty or df_ramp_2.empty:
        fig, ax = plt.subplots(1, 1)
        ax = [ax]
    else:
        fig, ax = plt.subplots(1, 2)
    fig.set_size_inches(16, 8, forward=True)
    mdata_str = metadata_header_str(metadata, measurement_id)
    for i in range(len(df_ramp_non_empty)):
        x, y = _interp_data(
            df_ramp_non_empty[i]["temperature_K"],
            df_ramp_non_empty[i]["resistance_fitted_ohm"],
            0.001,
        )

        ax[i].plot(
            x,
            y,
            linestyle="solid",
            color="orange",
        )
        ax[i].plot(
            df_ramp_non_empty[i]["temperature_K"],
            df_ramp_non_empty[i]["resistance_fitted_ohm"],
            ".",
            label=f"$R$ (Offset: {EngFormatter('Ω', places=1).format_data(R_offset[i])})",
        )
        ax[i].plot(
            df_ramp_non_empty[i]["temperature_K"],
            df_ramp_non_empty[i]["CPF_fitted_R"],
            "-",
            color="r",
            label=(f"CPF fit range (Rn: {EngFormatter('Ω', places=1).format_data(Rn_CPF[i])}, "
                   f"Tc: {EngFormatter('K', places=1).format_data(Tc_CPF[i])})"),
        )
        temp = df_ramp_non_empty[i]["temperature_K"]
        y_sigmoid = sigmoid_fitted_R[i]
        ax[i].plot(
            temp,
            y_sigmoid,
            "-",
            color="g",
            label=(f"Sigmoid fit (Rn: {EngFormatter('Ω', places=1).format_data(Rn_sigmoid[i])}, "
                   f"Tc: {EngFormatter('K', places=1).format_data(Tc_sigmoid[i])})"),
        )

        ax[i].axvline(
            x=Tc_CPF[i],
            linestyle="dotted",
            color="r",
        )
        ax[i].axvline(
            x=Tc_sigmoid[i],
            linestyle="dotted",
            color="g",
        )
        ax[i].legend(fontsize=12)
        ax[i].set_xlabel("Temperature (K)", fontsize=16)
        ax[i].set_ylabel("Resistance ($\\Omega$)", fontsize=16)
        title = ramp_status[i]
        ax[i].set_title(title)
        ax[i].grid()
        plt.suptitle(mdata_str, fontfamily="monospace", fontsize=16)
        plt.close()
    return fig


def convert_np_floats_to_python_floats(data):
    # Recursive function to handle nested dictionaries and lists
    if isinstance(data, dict):
        return {
            key: convert_np_floats_to_python_floats(value)
            for key, value in data.items()
        }
    elif isinstance(data, list):
        return [convert_np_floats_to_python_floats(item) for item in data]
    elif isinstance(data, np.float64):
        return float(data)  # Convert np.float64 to Python float
    else:
        return data  # Return other types as-is


def analyze_Tc_MTC(
    measurement_id: int,
    Tn_sigmoid=40,
    fit_above_Tc_K_CPF=10,
    fraction_of_max_R_CPF=0.75,
    debug=False,
    interval_for_sigmoid_fit=None,
):
    """Analyzes resistance data to obtain transition temperature.

    Args:
        measurement_id (int): Measurement ID.
        Tn: Temperature at which resistance flatlines , needed for Sigmoid fit. Need to change value if its not NbN.
        fit_above_Tc_K_CPF (int): Bound of temperature used to fit points above transition temperature.
        fraction_of_max_R_CPF (float): Bound of normal state resistance used to fit points above transition temperature.
        interval_for_sigmoid_fit (list): Should be either None or a 2-length list of floats, the latter specifying
                                         [temperature_min, temperature_max]. If this parameter is not None,
                                         only resistance data in the interval [temperature_min, temperature_max]
                                         will be used for the fit.

    Returns:
        The Analysis output for analyze TC.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
            }

        :code:`output`: ::

            {
                'Tc': list[float]                    # Transition temperature
                'Rn': list[float]                    # Normal state resistance
                'C': list[float]                     # Fitting constant
                'Tc_standard_error': list[float]     # Standard error in transition temperature
                'Rn_standard_error': list[float]     # Standard error in normal state resistance
                'C_standard_error': list[float]      # Error in CPF fitting constant
                'Roffset': list[float]               # Offset resistance near origin of IV
                'function': list[str]                # Model used to get Tc, in this case CPF model
                'ramp_status': list[str]             # Status of cryo, warmup (1) or cooldown (2)
            }

    Owner:
        Sourav Sen Choudhury (schoudhury@psiquantum.com)
    """
    df_raw, metadata = _get_raw_data(measurement_id)
    measurement = models.Measurement.query.get(measurement_id)
    meta = extract_common_metadata(measurement)
    # Empty dataframe tostore relevant raw data
    df = pd.DataFrame()
    df["temperature_K"] = df_raw["Temperature Sensor 4 - Plate Center (K)"]
    df["ramp_status"] = df_raw["ramp_status"]
    df["resistance_fitted_ohm"] = df_raw["Resistance (Ohm)"]

    df = df[df["temperature_K"] > 1]
    df_ramp_1 = df[df["ramp_status"] == 1]
    df_ramp_2 = df[df["ramp_status"] == 2]

    # Validate `interval_for_sigmoid_fit`, if specified
    if interval_for_sigmoid_fit is not None:
        if (not isinstance(interval_for_sigmoid_fit, list)) or (len(interval_for_sigmoid_fit) != 2):
            raise ValueError("interval_for_sigmoid_fit should be a list of length 2")

    output_dict_CPF_warm = {}
    output_dict_CPF_cool = {}
    output_dict_sigmoid_warm = {}
    output_dict_sigmoid_cool = {}
    if not df_ramp_1.empty:
        output_dict_CPF_warm = _analyze_RvsT(
            df_ramp_1, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug, interval_for_sigmoid_fit
        )[0]
        output_dict_sigmoid_warm = _analyze_RvsT(
            df_ramp_1, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug, interval_for_sigmoid_fit
        )[1]
    if not df_ramp_2.empty:
        output_dict_CPF_cool = _analyze_RvsT(
            df_ramp_2, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug, interval_for_sigmoid_fit
        )[0]
        output_dict_sigmoid_cool = _analyze_RvsT(
            df_ramp_2, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug, interval_for_sigmoid_fit
        )[1]
    # # now combine the outputs from the two ramps
    # Initialize an empty output_dicts for CPF and sigmoid
    output_dict_CPF = {}
    output_dict_sigmoid = {}

    # Merge output_dict_CPF_cool and output_CPF_warm into the output_dict_CPF
    for dictionary in [output_dict_CPF_warm, output_dict_CPF_cool]:
        for k, v in dictionary.items():
            output_dict_CPF.setdefault(k, []).append(v)
    # print(output_dict_CPF)

    # Merge output_dict_sigmoid_cool and
    # output_sigmoid_warm into the output_dict_sigmoid
    for dictionary in [output_dict_sigmoid_warm, output_dict_sigmoid_cool]:
        for k, v in dictionary.items():
            output_dict_sigmoid.setdefault(k, []).append(v)
    # Extract and convert 'fit_params' to a list of lists
    fit_params_list = [list(arr) for arr in output_dict_sigmoid["fit_params"]]
    # Update the input dictionary with the new 'fit_params' value
    output_dict_sigmoid["fit_params"] = fit_params_list
    output_dict = {"CPF": output_dict_CPF, "sigmoid": output_dict_sigmoid}
    output_dict = convert_np_floats_to_python_floats(output_dict)
    # print(output_dict)
    supplementary_plots = {}
    mainfig = _get_figure(
        df_ramp_1,
        df_ramp_2,
        output_dict_CPF,
        output_dict_sigmoid,
        Tn_sigmoid,
        meta,
        measurement_id,
    )

    # return df_ramp_1, df_ramp_2, meta
    return AnalysisFunctionOutput(
        output=output_dict,
        summary_plot=matplotlib_fig_to_png(mainfig),
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
        meta=meta,
    )
