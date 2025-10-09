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


def _fit_indiv_IV(x, y, p0=None, debug=False, T=0, ramp_status=1):
    """
    Fit individual IVs
    Args:
        x (array or pd.Series): Current (A)
        y (array or pd.Series): Voltage (V)

    Returns:
        {
            'resistance_fitted_ohm': resistance from linear fit, ignoring any
                                     offset voltage,
            'resistance_2pt_ohm': resistance from first two points,
            'exponent': exponent from V = a * I**b fit,
            'debug' : if true plots individual plots of the fit
            'T' : pass the temperature if needed for debug
            'ramp_status' : pass ramp_status if needed for debug
        }
    """
    if isinstance(x, pd.Series):
        x = x.values
        y = y.values

    # removing first last points if they have issues
    x = x[1:-1]
    y = y[1:-1]
    # Resistance from linear fit to full range
    R, offset = np.polyfit(x, y, 1)

    # Avishai's modification starts here to calculate R0 and offset0 correctly
    # Resistance from points around zero current
    index_closest_y_offset = np.abs(x).argmin()

    # Fitting to positive or negative side as there is usually a jump around zero
    min_points_to_fit = 6
    points_fit_around_zero_pos = np.min([min_points_to_fit, len(x) - index_closest_y_offset])
    points_fit_around_zero_neg = np.min([min_points_to_fit, index_closest_y_offset])
    if points_fit_around_zero_pos > 1:
        points_fit_around_zero = points_fit_around_zero_pos
        ind_closest_y_offset = range(
            index_closest_y_offset + 1,
            index_closest_y_offset + points_fit_around_zero_pos,
        )
    elif points_fit_around_zero_neg > 1:
        points_fit_around_zero = points_fit_around_zero_neg
        ind_closest_y_offset = range(
            index_closest_y_offset - points_fit_around_zero_neg - 1,
            index_closest_y_offset - 1,
        )
    else:
        points_fit_around_zero = 2
        ind_closest_y_offset = range(index_closest_y_offset, index_closest_y_offset + 1)

    R0, offset0 = np.polyfit(x[ind_closest_y_offset], y[ind_closest_y_offset], 1)

    # find offset voltage when current is zero based on resistance around zero current fit
    y -= offset0

    # Old wrong offset (Removed by Avishai Benyamini Sep 27th 2023)
    # y -= y[0]  # subtract a voltage offset

    if np.ptp(y) < 1e-3:
        return dict(
            zip(
                [
                    "resistance_fitted_ohm",
                    "resistance_2pt_ohm",
                    "power_law_power",
                    "power_law_amplitude",
                ],
                [R, R0, 0, 0],
            )
        )

    if not p0:
        p0 = [1]

    # Normalize the values to help the fit converge and reduce fit parameters
    x_n = x / x[-1]
    y_n = y / y[-1]

    try:
        # use abs to prevent value error
        p, c = curve_fit(lambda x_n, power: np.sign(x_n) * abs(x_n) ** power, x_n, y_n, p0=p0)
    except RuntimeError:
        p = p0

    p = [R, R0, p[0] if isinstance(p, list) else p]
    if debug:
        fig, ax1 = plt.subplots(1, 1)
        fig.suptitle("Debug")
        fig.set_size_inches(16, 8, forward=True)
        ax1.plot(x, y, ".", label="data")
        ax1.axvline(x=x[index_closest_y_offset], color="k", label="zero bias offset point")
        ax1.plot(
            x,
            offset + R * x - offset0,
            "--",
            label="linear fit to all range with offset, R={:.2f}".format(R),
        )
        ax1.plot(
            x,
            R0 * x,
            "--",
            label="linear fit to " + str(points_fit_around_zero) + " points, R0={:.2f}".format(R0),
        )
        ax1.legend()
        ax1.set(xlabel="i_A", ylabel="v_V")
        # plt.savefig(os.getcwd() + '/debug/debug_summary_ramp_{:d}_T={:.3f}.png'.format(ramp_status, T))
        plt.close()

    return dict(zip(["resistance_fitted_ohm", "resistance_2pt_ohm", "power_law_power"], p))


def _fit_individual_IVs(
    current,
    voltage,
    temperature,
    ramp_status,
    fit_IVs=True,
    resistance=None,
    debug=False,
):
    """
    Takes many IV measurements at different temperatures
    and analyzes each one, returning a summary dataframe of temperatures,
    resistances, and the exponent in V = a * I^b.

    Resistance is calculated two ways. First, all the IV points are fitted
    to a line, and the slope is returned. Second, the slope is calculated
    using only the first two IV points. The two-point method is noisier but
    useful in the transition region, where the IV characteristic is nonlinear.

    In the power-law fit, the voltage of the first point is first subtracted
    from the IV curve to compensate for a voltage offset in the measurement
    system.

    Args:
        current (np.array): 1-d array of measured current (A)
        voltage (np.array): 1-d array measured voltage (V)
        temperature (np.array): 1-d array of corresponding temperatures (K)
        ramp_status (np.array): 1-d array of 1s and 2s. 1 corresponds to
            upward temperature ramp, 2 corresponds to downward
        fit_IVs (bool): If True, the code will try to fit current  vs voltage for each temperature.
            If False, the code will ignore current & voltage and just use the given resistance
        resistance (np.array): if fit_IVs is False, resistance should be given as 1-d array

    Returns:
        df_res (pd.DataFrame): results dataframe with columns 'temperature_K',
            'resistance_fitted_ohm', 'resistance_2pt_ohm', 'power_law_power','power_law_amplitude', 'ramp_status'
    """

    resistance = resistance or []
    if not fit_IVs:
        return pd.DataFrame(
            {
                "temperature_K": temperature,
                "resistance_fitted_ohm": resistance,
                "resistance_2pt_ohm": resistance,
                "power_law_power": np.ones_like(resistance),
                "power_law_amplitude": resistance,
                "ramp_status": ramp_status,
            }
        )

    df = pd.DataFrame(
        {
            "v": voltage,
            "i": current,
            "temperature_K": temperature,
            "ramp_status": ramp_status,
        }
    )

    df_res = pd.DataFrame()

    for ramp_status in df["ramp_status"].unique():
        temps = df[df["ramp_status"] == ramp_status]["temperature_K"].unique()
        temps = np.sort(temps)
        # Avishai's modifications to psida code start here
        for i, T in enumerate(reversed(temps)):
            if debug:
                print("Ramp_status = {:.2f}, Temperature = {:.2f}".format(ramp_status, T))
            df_T = df[(df["temperature_K"] == T) & (df["ramp_status"] == ramp_status)]
            if len(df_T) == 1:
                R = (df_T.v / df.i).values[0]
                fit_result = dict(
                    zip(
                        [
                            "resistance_fitted_ohm",
                            "resistance_2pt_ohm",
                            "power_law_power",
                            "power_law_amplitude",
                        ],
                        [R, R, 1, R],
                    )
                )
            else:
                fit_result = _fit_indiv_IV(
                    df_T.i,
                    df_T.v,
                    p0=1 if i == 0 else fit_result["power_law_power"],
                    debug=debug,
                    T=T,
                    ramp_status=ramp_status,
                )
            fit_result["temperature_K"] = T
            fit_result["ramp_status"] = ramp_status
            df_res = pd.concat([df_res, pd.DataFrame([fit_result])], ignore_index=True)
            # print(fit_result)

    return df_res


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
    df["CPF"] = (df["R"] > Roffset + Rn * fraction_of_max_R_CPF) & (df["T"] < Tc + fit_above_Tc_K_CPF)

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

    df["CPF_fitted_R"] = Roffset + _cooper_pair_fluct_model(df.loc[df["CPF"], "T"], *fit_params)

    output_dict = dict(zip(["Tc", "Rn", "C"], fit_params))
    output_dict["StdErrs"] = dict(zip(["Tc", "Rn", "C"], np.sqrt(np.diag(cov))))
    tc_standard_error, rn_standard_error, c_standard_error = output_dict.pop("StdErrs").values()
    # output_dict['CovMat'] = cov.tolist()
    output_dict["Tc_standard_error"] = tc_standard_error
    output_dict["Rn_standard_error"] = rn_standard_error
    output_dict["C_standard_error"] = c_standard_error
    output_dict["Roffset"] = Roffset

    return output_dict


def _fit_sigmoid_model(df, Tn_sigmoid):
    # Run the legacy fit from process team code
    r = _find_Tc(*_interp_data(df["T"], df["R"], 0.001), Tn_sigmoid)
    output_dict = {
        "Tc": r["Tc"],
        "Delta_Tc": r["delta_Tc"],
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


def _fit_Tc(temp, res, R20K, Tn_sigmoid):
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
    popt, pcov = curve_fit(_sigmoid_func, temp, res, bounds=(0, [R20K * 2, 100, Tn_sigmoid + 2, 10000]))
    return popt, pcov


def _find_Tc(T_interp, R_interp, Tn_sigmoid, RTc_thresh=0):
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
        popt, pcov = _fit_Tc(T_interp, R_interp, R20K, Tn_sigmoid)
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


def _analyze_RvsT(df, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug):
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
    results_cpf["ramp_status"] = {1: "warmup", 2: "cooldown"}[df["ramp_status"].values[0]]
    results_sigmoid = _fit_sigmoid_model(df, Tn_sigmoid)

    results_sigmoid["function"] = "sigmoid"
    results_sigmoid["ramp_status"] = {1: "warmup", 2: "cooldown"}[df["ramp_status"].values[0]]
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
    # ramp_status = output_dict_CPF["ramp_status"]

    Tc_CPF = output_dict_CPF["Tc"]
    Rn_CPF = output_dict_CPF["Rn"]
    R_offset = output_dict_CPF["Roffset"]
    Tc_sigmoid = output_dict_sigmoid["Tc"]
    Rn_sigmoid = output_dict_sigmoid["R20K"]
    delta_Tc = output_dict_sigmoid["Delta_Tc"]
    fit_params_sigmoid = output_dict_sigmoid["fit_params"]

    df_ramp = [df_ramp_1, df_ramp_2]
    df_ramp_non_empty = []
    ramp_status = []
    for df in df_ramp:
        if len(df) >= 100:
            df_ramp_non_empty.append(df)
            ramp_status.append(df["ramp_status"].unique())

    sigmoid_fitted_R = []
    for i in range(len(ramp_status)):
        l = _sigmoid_func(df_ramp_non_empty[i]["temperature_K"], *fit_params_sigmoid[i])
        sigmoid_fitted_R.append(l)

    if len(df_ramp_1) < 100 or len(df_ramp_2) < 100:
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
        Rn_at_Tn_sigmoid = np.interp(Tn_sigmoid, x, y)

        ax[i].plot(
            x,
            y,
            linestyle="solid",
            color="orange",
            label=f"interpolated data\nRn_interp({Tn_sigmoid}K)={Rn_at_Tn_sigmoid:.1f}",
        )
        ax[i].plot(
            df_ramp_non_empty[i]["temperature_K"],
            df_ramp_non_empty[i]["resistance_fitted_ohm"],
            ".",
            label=f"fitted_resistance, R_offset={R_offset[i]:.1f}",
        )
        ax[i].plot(
            df_ramp_non_empty[i]["temperature_K"],
            df_ramp_non_empty[i]["CPF_fitted_R"],
            "-",
            color="r",
            label=f"CPF_fit range, Rn_CPF={Rn_CPF[i]:.1f}$\\Omega$",
        )
        temp = df_ramp_non_empty[i]["temperature_K"]
        y_sigmoid = sigmoid_fitted_R[i]
        ax[i].plot(
            temp,
            y_sigmoid,
            "-",
            color="g",
            label=f"Sigmoid_fit:(Rn_sigmoid= {Rn_sigmoid[i]:.1f}$\\Omega$)",
        )

        ax[i].axvline(
            x=Tc_CPF[i],
            label=f"CPF_fit:(Tc={Tc_CPF[i]:.1f}K)",
            linestyle="dotted",
            color="r",
        )
        ax[i].axvline(
            x=Tc_sigmoid[i],
            label=f"Sigmoid_fit:(Tc={Tc_sigmoid[i]:.1f}K,Delta_Tc = {delta_Tc[i]:.1f}K)",
            linestyle="dotted",
            color="g",
        )
        ax[i].legend(fontsize=16)
        ax[i].set_xlabel("Temperature (K)", fontsize=16)
        ax[i].set_ylabel("Resistance ($\\Omega$)", fontsize=16)
        title = ramp_status[i]
        ax[i].set_title(title)
        ax[i].grid()
        plt.suptitle(mdata_str, fontfamily="monospace", fontsize=16)
        plt.close()
    return fig


def unwrap_value(v):
    """Convert numpy scalars/arrays to native Python types recursively."""
    if isinstance(v, np.ndarray):
        if v.size == 1:
            return unwrap_value(v.item())
        return [unwrap_value(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        if len(v) == 1:
            return unwrap_value(v[0])
        return [unwrap_value(x) for x in v]
    if isinstance(v, np.generic):
        return v.item()
    return v


def flatten_with_cooldown(output_dict):
    result = {}
    for k1, inner in output_dict.items():
        # figure out the index of the "cooldown" status for this group
        ramp_status = inner.get("ramp_status")
        if isinstance(ramp_status, (list, tuple, np.ndarray)):
            try:
                idx = list(ramp_status).index("cooldown")
            except ValueError:
                idx = None
        else:
            idx = None

        for k2, v2 in inner.items():
            if k2 == "function":
                continue  # skip

            key = f"{k1}_{k2}"

            # If we found a cooldown index, pick only that value
            if idx is not None and isinstance(v2, (list, tuple, np.ndarray)):
                if len(v2) > idx:
                    value = unwrap_value(v2[idx])
                else:
                    value = unwrap_value(v2)
            else:
                value = unwrap_value(v2)

            result[key] = value
    return result


def analyze_Tc(
    measurement_id: int,
    Tn_sigmoid=20,
    fit_above_Tc_K_CPF=10,
    fraction_of_max_R_CPF=0.75,
    debug=False,
):
    """Analyzes resistance data to obtain transition temperature.

    Args:
        measurement_id (int): Measurement ID.
        Tn: Temperature at which resistance flatlines , needed for Sigmoid fit. Need to change value if its not NbN.
        fit_above_Tc_K_CPF (int): Bound of temperature used to fit points above transition temperature.
        fraction_of_max_R_CPF (float): Bound of normal state resistance used to fit points above transition temperature.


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
                'ramp_status': list[str]             # Status of cryo, warmup or cooldown
            }

    Owner:
        Sourav Sen Choudhury (schoudhury@psiquantum.com)
    """
    df_raw, metadata = _get_raw_data(measurement_id)
    measurement = models.Measurement.query.get(measurement_id)
    meta = extract_common_metadata(measurement)
    current = df_raw["current_measure_A"]
    voltage = df_raw["voltage_snspd_measure_V"]
    temperature = df_raw["temperature_sample_K"]
    ramp_status = df_raw["ramp_status"]
    df = _fit_individual_IVs(current, voltage, temperature, ramp_status)
    df = df[df["temperature_K"] > 1]
    df_ramp_1 = df[df["ramp_status"] == 1]
    df_ramp_2 = df[df["ramp_status"] == 2]
    output_dict_CPF_warm = {}
    output_dict_CPF_cool = {}
    output_dict_sigmoid_warm = {}
    output_dict_sigmoid_cool = {}
    if len(df_ramp_1) >= 100:
        print("You are analyzing ramp up data")
        output_dict_CPF_warm = _analyze_RvsT(df_ramp_1, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug)[0]
        output_dict_sigmoid_warm = _analyze_RvsT(df_ramp_1, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug)[1]
    if not df_ramp_2.empty:
        output_dict_CPF_cool = _analyze_RvsT(df_ramp_2, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug)[0]
        output_dict_sigmoid_cool = _analyze_RvsT(df_ramp_2, fit_above_Tc_K_CPF, fraction_of_max_R_CPF, Tn_sigmoid, debug)[1]
    # # now combine the outputs from the two ramps
    # Initialize an empty output_dicts for CPF and sigmoid
    output_dict_CPF = {}
    output_dict_sigmoid = {}

    # Merge output_dict_CPF_cool and output_CPF_warm into the output_dict_CPF
    for dictionary in [output_dict_CPF_warm, output_dict_CPF_cool]:
        for k, v in dictionary.items():
            output_dict_CPF.setdefault(k, []).append(v)
    # print(output_dict_CPF)
    Tc, TcWindow, T90, T10 = Tc_raw(measurement_id)
    output_dict_raw = {"Tc": Tc, "Delta_Tc": TcWindow, "T90": T90, "T10": T10}

    # Merge output_dict_sigmoid_cool and
    # output_sigmoid_warm into the output_dict_sigmoid
    for dictionary in [output_dict_sigmoid_warm, output_dict_sigmoid_cool]:
        for k, v in dictionary.items():
            output_dict_sigmoid.setdefault(k, []).append(v)
    # Extract and convert 'fit_params' to a list of lists
    fit_params_list = [list(arr) for arr in output_dict_sigmoid["fit_params"]]
    # Update the input dictionary with the new 'fit_params' value
    output_dict_sigmoid["fit_params"] = fit_params_list
    output_dict = {"CPF": output_dict_CPF, "sigmoid": output_dict_sigmoid, "Raw": output_dict_raw}

    flattened_dict = flatten_with_cooldown(output_dict)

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

    return AnalysisFunctionOutput(
        output=flattened_dict,
        summary_plot=matplotlib_fig_to_png(mainfig),
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
        meta=meta,
    )


def Tc_raw(measurement_id: int):
    # function which takes I-V measurements and returns Tc, temperatures at which normal state
    # resistance hits 90% and 10% of its normal state value, and the Tc window of the transition,
    # (which is defined as T90-T10), using only raw data.
    # For sigmoid fit, use analyze_Tc. Tc is defined such that the resistance reaches
    # 50% of its normal state value

    # Input: measurement_id, the measurement ID
    # Output: Tc, TcWindow, T90, T10

    df = _get_raw_data(measurement_id)[0]
    df_cooldown = df[df["ramp_status"] == 2]  # Only take data from cooldown, warmup data usually bad

    myrampvalue = df_cooldown["ramp_status"].values
    mytemperature = df_cooldown["temperature_sample_K"].values
    mycurrent = df_cooldown["current_measure_A"].values
    myvoltage = df_cooldown["voltage_snspd_measure_V"].values
    myIVs = _fit_individual_IVs(mycurrent, myvoltage, mytemperature, myrampvalue)  # Fitting IV curves to get temperatures

    MyResistance = myIVs["resistance_2pt_ohm"].values  # Note myIVs has 2 different values of resistance
    MyTemperature = myIVs["temperature_K"].values
    ResistancePlateau = np.max(MyResistance)  # normal state resistance, Ohms
    NinetyThreshold = 0.9 * ResistancePlateau
    FiftyThreshold = 0.5 * ResistancePlateau
    TenThreshold = 0.1 * ResistancePlateau

    # function which outputs the index in an array with the closest value to a target
    def find_closest_element_index(array, target_value):
        if array.size == 0:
            return None
        differences = np.abs(array - target_value)

        closest_index = np.argmin(differences)
        return closest_index

    NinetyThresholdIndex = find_closest_element_index(MyResistance, NinetyThreshold)
    FiftyThresholdIndex = find_closest_element_index(MyResistance, FiftyThreshold)
    TenThresholdIndex = find_closest_element_index(MyResistance, TenThreshold)

    Tc = MyTemperature[FiftyThresholdIndex]
    T90 = MyTemperature[NinetyThresholdIndex]
    T10 = MyTemperature[TenThresholdIndex]
    TcWindow = T90 - T10

    return Tc, TcWindow, T90, T10
