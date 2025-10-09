import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import find_peaks
from scipy.signal import savgol_filter
from typing import Optional

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    get_length_analysis_key_from_cell_meta,
    extract_common_metadata,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from scipy.optimize import curve_fit


# %%
def optical_iv_fine_analysis(measurement_id: int, optical_out_filter: list = []):
    measurement = models.Measurement.query.get(measurement_id)
    measurement_data = measurement_to_dataframe(measurement)
    meta = extract_common_metadata(measurement)

    # Get total phase shifter length
    individual_ps_length_m = get_length_analysis_key_from_cell_meta(measurement)  # Phase shifter length
    if (len(measurement.test_meta['test_conditions']['KeysightB2200']['bias_heater_1']) ==
            len(measurement.test_meta['test_conditions']['KeysightB2200']['bias_heater_2'])):
        length_multiplier = 2
    else:
        length_multiplier = 1
    total_ps_length_m = individual_ps_length_m*length_multiplier

    device_name = meta["cell_name"]

    trimmed_data = _opticaliv_dataprep(measurement_data, device_name)

    df_results = DCamzi_analysis(trimmed_data, device_name, total_ps_length_m)
    # return df_results
    DCVpiL_at_15, DCVpiL_slope = dcvpi_extrapolation(df_results)
    Leakage_current_maxV, voltages_setpoints_V, currents_setpoints_A = leakageCurrent_extraction(df_results)
    Phase_turning_voltage = df_results["coercive_voltage"][0]
    opt_losses_Vp_dB, opt_losses_V0_dB, opt_losses_Vc_dB, opt_losses_Vn_dB, losses_15V_dB = optical_loss_extraction(df_results, device_name)
    fig = DCamzi_plot(df_results, total_ps_length_m, verbose=True,)
    output = {
        "DCVpiL_at_15V(Vcm)": float(DCVpiL_at_15),
        "DCVpiL_slope(Vcm/V)": float(DCVpiL_slope),
        "Leakage_current_maxV(A)": float(Leakage_current_maxV),
        "Phase_turning_voltage(V)": float(Phase_turning_voltage),
        "opt_losses_Vp(dB)": float(opt_losses_Vp_dB),
        "opt_losses_V0(dB)": float(opt_losses_V0_dB),
        "opt_losses_Vc(dB)": float(opt_losses_Vc_dB),
        "opt_losses_Vn(dB)": float(opt_losses_Vn_dB),
        "opt_losses_15V(dB)": float(losses_15V_dB),
        "total_ps_length(m)": float(total_ps_length_m)
    }
    for idx in range(len(voltages_setpoints_V)):
        output[f"Leakage_current_{voltages_setpoints_V[idx]}V(A)".replace("-", "m").replace(".", "p")] = currents_setpoints_A[idx]
    # Add trimmed data to metadata.
    meta["voltage_V_all"] = list(trimmed_data["voltage"])
    meta["current_A_2wire"] = list(trimmed_data["current"])
    meta["Cro_power_mW"] = list(trimmed_data["Cro_power_mW"])
    meta["Bar_power_mW"] = list(trimmed_data["Bar_power_mW"])

    return AnalysisFunctionOutput(
        output=output,
        summary_plot=matplotlib_fig_to_png(fig),
        measurement_id=measurement_id,
        meta=meta,
    )


def _linear(x, a, b):
    return a * x + b


def _opticaliv_dataprep(df: pd.DataFrame, device_name: str) -> Optional[pd.DataFrame]:
    """
    (df: pd.DataFrame with columns
         ['voltage_V_source', 'optical_power_W' or 'optical_power_dBm',
          'current_A_2wire', 'optical_out'],
     device_name: str)
    -> Optional[pd.DataFrame with columns
         ['voltage', 'Cro_power_dBm' (if present), 'Cro_power_mW',
          'Bar_power_dBm' (if present), 'Bar_power_mW', 'current']]

    1. Ensure required columns exist and convert to numeric.
    2. Trim to one full sweep: from last max-voltage row to first min-voltage row.
    3. Split into cross/bar ports via get_optical_out_channels(device_name).
    4. Merge on voltage and clean up columns.
    Returns None on missing data or unknown device.
    """
    # 1) numeric conversion
    for col in ["voltage_V_source", "optical_power_W", "current_A_2wire", "optical_out"]:
        if col not in df.columns:
            return None
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["voltage_V_source"] = df["voltage_V_source"].round(2)

    # 1b) compute optical_power_mW
    if "optical_power_dBm" in df.columns:
        df["optical_power_dBm"] = pd.to_numeric(df["optical_power_dBm"], errors="coerce")
        df["optical_power_mW"] = 10 ** (df.optical_power_dBm / 10)
    else:
        df["optical_power_mW"] = df["optical_power_W"].where(df.optical_power_W > 0, 10 ** (df.optical_power_W / 10)) * (
            1000 if df.optical_power_W.mean() >= 0 else 1
        )

    # 2) trim to one sweep based on voltage extremes
    max_v = df["voltage_V_source"].max()
    min_v = df["voltage_V_source"].min()
    start_idx = df.index[df["voltage_V_source"] == max_v][-1]
    end_idx = df.index[df["voltage_V_source"] == min_v][0]
    if start_idx >= end_idx:
        return None
    df_trimmed = df.loc[start_idx:end_idx].copy()

    # 3) split ports
    out_cro, out_bar = get_optical_out_channels(df.optical_in.unique()[0])
    if out_bar is None or out_cro is None:
        return None

    df_cro = df_trimmed[df_trimmed["optical_out"] == out_cro]
    df_bar = df_trimmed[df_trimmed["optical_out"] == out_bar]

    # 4) merge on voltage
    df_merged = pd.merge(
        df_cro[["voltage_V_source", "optical_power_W", "optical_power_mW", "current_A_2wire"]],
        df_bar[["voltage_V_source", "optical_power_W", "optical_power_mW"]],
        on="voltage_V_source",
        suffixes=("_Cro", "_Bar"),
    )

    # 5) rename and clean up
    df_clean = df_merged.rename(
        columns={
            "voltage_V_source": "voltage",
            "optical_power_W_Cro": "Cro_power_dBm",
            "optical_power_mW_Cro": "Cro_power_mW",
            "optical_power_W_Bar": "Bar_power_dBm",
            "optical_power_mW_Bar": "Bar_power_mW",
            "current_A_2wire": "current",
        }
    )

    for c in ["Cro_power_mW", "Bar_power_mW", "current"]:
        df_clean[c] = pd.to_numeric(df_clean[c], errors="coerce")

    return df_clean


def _validate_measurement_type(measurement_id: int) -> str:
    measurement_type = models.Measurement.query.get(measurement_id).type
    if measurement_type not in ["Optical IV"]:
        raise _MeasurementTypeError(f"The measurement type should be either Optical IV. Instead, {measurement_type} was found.")
    return measurement_type


def _plot_iv(measurement_data, ax):
    # Iterate through the unique combinations of 'hi' and 'lo'
    idx = 0
    for (hi_val, lo_val), group in measurement_data.groupby(["pad_force_hi", "pad_force_lo"]):
        # Create a color map based on the 'n' values
        norm = plt.Normalize(group["sweep_number"].min(), group["sweep_number"].max())
        cmap = plt.get_cmap("plasma")

        # Draw line with colored segments
        for i in range(len(group) - 1):
            ax.plot(
                list(group["voltage_V_source"])[i : i + 2],
                list(group["current_A_2wire"])[i : i + 2],
                "-" if idx == 0 else ":",
                color=cmap(norm(list(group["sweep_number"])[i])),
                label="_ignore_",
            )
        # Add colorbar
        if idx == 0:
            sm = plt.cm.ScalarMappable(
                cmap=cmap,
                norm=norm,
            )
            sm.set_array([])
            cbar = plt.colorbar(sm, ax=ax)
            cbar.set_label("sweep_number")
        ax.plot([], [], "k-" if idx == 0 else "k:", label=f"PS on pads ({hi_val}, {lo_val})")
        idx = idx + 1
    # Add title and labels
    ax.set_xlabel("Voltage (V)")
    ax.set_ylabel("Current (A)")
    ax.legend()
    ax.grid(True)


def DCamzi_analysis(trimmed_data, device_name, total_ps_length_m):
    voltage = trimmed_data["voltage"]
    Cro_power_mW = trimmed_data["Cro_power_mW"]
    Bar_power_mW = trimmed_data["Bar_power_mW"]
    current = trimmed_data["current"]

    Cro_peaks, Cro_troughs, Cro_extrema, Cro_coercive_voltage = find_extrema(voltage, Cro_power_mW)
    Bar_peaks, Bar_troughs, Bar_extrema, Bar_coercive_voltage = find_extrema(voltage, Bar_power_mW)

    # print(Cro_peaks)
    # print(Cro_troughs)
    if abs(Cro_coercive_voltage - Bar_coercive_voltage) < 1:
        coercive_voltage = (Cro_coercive_voltage + Bar_coercive_voltage) / 2
    else:
        coercive_voltage = 404

    # Determine Beamsplitter T, R
    T_list = []
    t_avg = 0
    vi = 0

    for i in range(len(Cro_extrema) - 1):
        idx1, idx2 = Cro_extrema[i], Cro_extrema[i + 1]
        v1, v2 = voltage[idx1], voltage[idx2]
        midpoint = (v1 + v2) / 2
        span = abs(v2 - v1)
        p1, p2 = Cro_power_mW[idx1], Cro_power_mW[idx2]
        p3, p4 = Bar_power_mW[idx1], Bar_power_mW[idx2]
        if p1 > p3:
            T_cro_0 = p1
            T_cro_pi = p2
            T_bar_0 = p3
            T_bar_pi = p4
        else:
            T_cro_0 = p2
            T_cro_pi = p1
            T_bar_0 = p4
            T_bar_pi = p3

        D = (np.sqrt(T_bar_pi) + np.sqrt(T_bar_0)) / (np.sqrt(T_cro_pi) + np.sqrt(T_cro_0))
        t_squared = D**2 / (D**2 + 1)
        T_list.append(t_squared)
        if midpoint > 0 and midpoint < (voltage.max() - 1):
            vi = vi + 1
            t_avg = t_avg + np.sqrt(t_squared)
    t_avg = t_avg / vi
    r_avg = np.sqrt(1 - t_avg**2)

    # Determine midpoint voltage span and loss
    voltage_midpoints = []
    voltage_spans = []
    arm_loss_list_1 = []

    for i in range(len(Cro_extrema) - 1):
        idx1, idx2 = Cro_extrema[i], Cro_extrema[i + 1]
        v1, v2 = voltage[idx1], voltage[idx2]
        midpoint = (v1 + v2) / 2
        span = abs(v2 - v1)
        p1, p2 = Cro_power_mW[idx1], Cro_power_mW[idx2]
        p3, p4 = Bar_power_mW[idx1], Bar_power_mW[idx2]
        if p1 > p3:
            T_cro_0 = p1
            T_cro_pi = p2
            T_bar_0 = p3
            T_bar_pi = p4
        else:
            T_cro_0 = p2
            T_cro_pi = p1
            T_bar_0 = p4
            T_bar_pi = p3

        B = np.sqrt(T_bar_pi / T_bar_0)
        # C = np.sqrt(T_cro_pi/T_cro_0)
        arm_loss_1 = (B - 1) / (B + 1)
        # arm_loss_2 = (1-t_avg**2) * (1-C) / (t_avg**2) / (1+C)

        voltage_midpoints.append(midpoint)
        voltage_spans.append(span)
        arm_loss_list_1.append(arm_loss_1)
    DCVpiL_Vcm = np.array(voltage_spans) * total_ps_length_m * 100

    # Determine extrema loss
    v_list_2 = []
    arm_loss_list_2 = []
    for i in range(len(Bar_peaks)):
        idx = Bar_peaks[i]
        v1 = voltage[idx]
        T_cro_0 = Cro_power_mW[idx]
        T_bar_0 = Bar_power_mW[idx]

        E = np.sqrt(T_cro_0 / T_bar_0)
        arm_loss_2 = (r_avg**2 - E * r_avg * t_avg) / (E * r_avg * t_avg + t_avg**2)

        v_list_2.append(v1)
        arm_loss_list_2.append(arm_loss_2)

    for i in range(len(Bar_troughs)):
        idx = Bar_troughs[i]
        v1 = voltage[idx]
        T_cro_pi = Cro_power_mW[idx]
        T_bar_pi = Bar_power_mW[idx]

        F = np.sqrt(T_cro_pi / T_bar_pi)
        arm_loss_2 = (F * r_avg * t_avg - r_avg**2) / (F * r_avg * t_avg + t_avg**2)

        v_list_2.append(v1)
        arm_loss_list_2.append(arm_loss_2)

    df_raw = pd.DataFrame(
        {
            "Voltage (V)": voltage,
            "Cross_power(mW)": Cro_power_mW,
            "Bar_power(mW)": Bar_power_mW,
            "current (A)": current,
        }
    )

    # 1) Pack midpoint stuff into its own DataFrame
    df_midpoint = pd.DataFrame(
        {
            "Midpoint Voltage (V)": voltage_midpoints,
            "Voltage Span (V)": voltage_spans,
            "arm_loss_1": arm_loss_list_1,
            "t_squared": T_list,
            "DCVpiL(V.cm)": DCVpiL_Vcm,
        }
    )

    # 2) Pack extrema stuff into its own DataFrame
    df_extrema = pd.DataFrame(
        {
            "extrema voltage (V)": v_list_2,
            "arm_loss_2": arm_loss_list_2,
        }
    )

    # 4) Build your final 1-row DataFrame, nesting the three small tables plus the scalar
    df_results = pd.DataFrame(
        [
            {
                "raw_data": df_raw,
                "midpoint_data": df_midpoint,
                "extrema_data": df_extrema,
                "coercive_voltage": coercive_voltage,
                "T_avg": t_avg**2,
                "Cro_peaks": Cro_peaks,
                "Cro_troughs": Cro_troughs,
                "Bar_peaks": Bar_peaks,
                "Bar_troughs": Bar_troughs,
            }
        ]
    )

    return df_results


def get_optical_out_channels(input_port):
    if input_port % 4 == 1:
        return input_port+2, input_port+3
    elif input_port % 4 == 2:
        return input_port+2, input_port+1
    elif input_port % 4 == 3:
        return input_port-2, input_port-1
    elif input_port % 4 == 0:
        return input_port-2, input_port-3
    # if "AMZI_TLM_psL1500_G10p0_WO0_1" in device_name or "AMZI_TLM_psL1500_G10p0_WOm1p48_1" in device_name:
    #     return 11, 12
    # elif "AMZI_TLM_psL1500_G5p6_WO0_1" in device_name or "AMZI_TLM_psL1500_G5p6_WO0p6_1" in device_name:
    #     return 7, 8
    # elif "AMZI_TLM_psL1500_G20p75_WO0_1" in device_name or "AMZI_TLM_psL1500_G20p75_WO3p63_1" in device_name:
    #     return 3, 4
    else:
        return None, None


def find_extrema(voltage, power_mW, max_voltage=35):
    """
    Returns:
      peaks, troughs, extrema_indices, coercive_voltage

    coercive_voltage is found by:
      1) max_power = max(power_mW)
      2) for each peak at V<0, use its power
      3) for each trough at V<0, use (max_power - its power)
      4) pick the V corresponding to the smallest of those values
    """
    smoothed = savgol_filter(power_mW, window_length=11, polyorder=2)
    max_voltage = voltage.max() - 1

    # 1) find raw peaks & troughs (min spacing=3 samples)
    rough_peaks, _ = find_peaks(smoothed, distance=3)
    rough_troughs, _ = find_peaks(-smoothed, distance=3)

    # 2) filter out anything beyond max_voltage
    peaks = rough_peaks[voltage[rough_peaks] <= max_voltage]
    troughs = rough_troughs[voltage[rough_troughs] <= max_voltage]

    # 3) merge & sort for generic extrema use
    extrema_indices = np.sort(np.concatenate([peaks, troughs]))

    # 4) compute the metric for coercive-voltage selection:
    max_power = np.max(power_mW)
    min_power = np.min(power_mW)

    # 4a) for negative-voltage peaks, metric = power_mW
    neg_peaks = peaks[voltage[peaks] < 0]
    peak_metrics = power_mW[neg_peaks] - min_power

    # 4b) for negative-voltage troughs, metric = max_power - power_mW
    neg_troughs = troughs[voltage[troughs] < 0]
    trough_metrics = max_power - power_mW[neg_troughs]

    # 5) combine and pick the smallest metric
    all_vs = np.concatenate([voltage[neg_peaks], voltage[neg_troughs]])
    all_metrics = np.concatenate([peak_metrics, trough_metrics])

    if all_metrics.size:
        idx_min = np.argmin(all_metrics)
        coercive_voltage = all_vs[idx_min]
    else:
        coercive_voltage = None

    return peaks, troughs, extrema_indices, coercive_voltage


def DCamzi_plot(df_results, total_ps_length_m , verbose=False):
    voltage = df_results["raw_data"][0]["Voltage (V)"]
    Cro_power_mW = df_results["raw_data"][0]["Cross_power(mW)"]
    Bar_power_mW = df_results["raw_data"][0]["Bar_power(mW)"]
    current = df_results["raw_data"][0]["current (A)"]
    coercive_voltage = df_results["coercive_voltage"][0]

    voltage_midpoints = df_results["midpoint_data"][0]["Midpoint Voltage (V)"]
    arm_loss_list_1 = df_results["midpoint_data"][0]["arm_loss_1"]
    t_squared = df_results["midpoint_data"][0]["t_squared"]
    voltage_extrema = df_results["extrema_data"][0]["extrema voltage (V)"]
    arm_loss_list_2 = df_results["extrema_data"][0]["arm_loss_2"]

    T_avg = df_results["T_avg"][0]

    voltage_spans = df_results["midpoint_data"][0]["Voltage Span (V)"]
    DCVpi = np.array(voltage_spans) * 100 * total_ps_length_m

    Cro_peaks = df_results["Cro_peaks"][0]
    Cro_troughs = df_results["Cro_troughs"][0]
    Bar_peaks = df_results["Bar_peaks"][0]
    Bar_troughs = df_results["Bar_troughs"][0]

    # Plot unified figure
    fig, axs = plt.subplots(3, 2, figsize=(14, 12))
    fig.suptitle("Voltage-Power Analysis and α_bto Extraction", fontsize=18)

    axs[0, 0].plot(voltage, Cro_power_mW, color="black", label="cross")
    axs[0, 0].plot(voltage, Bar_power_mW, color="orange", label="bar")
    axs[0, 0].plot(voltage, Bar_power_mW + Cro_power_mW, color="green", label="total")
    axs[0, 0].scatter(voltage[Cro_peaks], Cro_power_mW[Cro_peaks], color="red", marker="^", label="Maxima")
    axs[0, 0].scatter(voltage[Cro_troughs], Cro_power_mW[Cro_troughs], color="blue", marker="v", label="Minima")
    axs[0, 0].scatter(voltage[Bar_peaks], Bar_power_mW[Bar_peaks], color="red", marker="^")
    axs[0, 0].scatter(voltage[Bar_troughs], Bar_power_mW[Bar_troughs], color="blue", marker="v")
    axs[0, 0].set_title("Power vs Voltage")
    axs[0, 0].legend()
    axs[0, 0].grid(True)
    axs[0, 0].set_ylim(0, np.max(Bar_power_mW + Cro_power_mW) * 1.1)
    axs[0, 0].set_xlim(-max(voltage), max(voltage))

    # Annotate the coercive voltage in the top-right corner
    if coercive_voltage is not None:
        axs[0, 0].text(
            0.95,
            0.95,
            f"Vc = {coercive_voltage:.2f} V",
            transform=axs[0, 0].transAxes,
            ha="right",
            va="top",
            fontsize=12,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.5),
        )

    axs[0, 1].bar(voltage_midpoints, DCVpi, width=0.5, color="skyblue")
    axs[0, 1].set_title("DC VpiL(V.cm)")
    axs[0, 1].grid(True)
    axs[0, 1].set_xlim(-max(voltage), max(voltage))
    # axs[0, 1].set_ylim(  0,1.5)

    axs[1, 0].bar(voltage_midpoints, arm_loss_list_1, width=0.5, color="salmon", label="midpoint")
    axs[1, 0].bar(voltage_extrema, arm_loss_list_2, width=0.5, color="blue", label="extrema")
    axs[1, 0].set_title("arm_loss(100%)")
    axs[1, 0].grid(True)
    axs[1, 0].set_xlim(-max(voltage), max(voltage))
    axs[1, 0].set_ylim(0, 1)
    axs[1, 0].legend()

    axs[1, 1].bar(voltage_midpoints, t_squared, width=0.5, color="mediumseagreen")
    axs[1, 1].set_title("T_bs (100%)")
    axs[1, 1].grid(True)
    axs[1, 1].set_xlim(-max(voltage), max(voltage))
    axs[1, 1].set_ylim(0, 1)
    axs[1, 1].text(
        0.95,
        0.95,
        f"T_avg = {T_avg:.2f}",
        transform=axs[1, 1].transAxes,
        ha="right",
        va="top",
        fontsize=12,
        bbox=dict(boxstyle="round,pad=0.3", facecolor="white", alpha=0.5),
    )

    axs[2, 0].bar(voltage_midpoints, -10 * np.log10(arm_loss_list_1), width=0.5, color="mediumpurple")
    axs[2, 0].bar(voltage_extrema, -10 * np.log10(arm_loss_list_2), width=0.5, color="blue")
    axs[2, 0].set_title("arm_loss(dB)")
    axs[2, 0].grid(True)
    axs[2, 0].set_xlim(-max(voltage), max(voltage))

    axs[2, 1].plot(voltage, current, color="mediumpurple")
    axs[2, 1].set_title("Current(A)")
    axs[2, 1].grid(True)
    plt.tight_layout()
    plt.show()

    if verbose is False:
        plt.close()

    return fig


def dcvpi_extrapolation(df_summary):
    # Fit each die’s DC Vpi vs Midpoint Voltage (for V>2V)
    df_mid = df_summary["midpoint_data"][0]
    v_mid = df_mid["Midpoint Voltage (V)"]
    dcvpil = df_mid["DCVpiL(V.cm)"]

    mask = (v_mid > 8) & (v_mid < 22) & (dcvpil > 0)
    v_fit = v_mid[mask]
    d_fit = dcvpil[mask]

    slope, intercept = np.polyfit(v_fit, d_fit, 1)

    DCVpiL_at_15 = intercept + 15 * slope
    DCVpiL_slope = slope
    return DCVpiL_at_15, DCVpiL_slope


def leakageCurrent_extraction(df_summary):
    # Leakage current at extrema
    current_pos = df_summary["raw_data"][0]["current (A)"].iloc[0]
    current_neg = df_summary["raw_data"][0]["current (A)"].iloc[-1]
    current_extr = (current_pos - current_neg) / 2
    # Leakage current at set voltage points
    voltages_V = np.array([30, 15, -15, -30])
    df_raw_sorted = df_summary["raw_data"][0].sort_values("Voltage (V)").reset_index(drop=True)
    voltages = df_raw_sorted["Voltage (V)"].values
    currents = df_raw_sorted["current (A)"].values

    def interpolate_current(v):
        if v < voltages[0] or v > voltages[-1]:
            return None
        return float(np.interp(v, voltages, currents))
    currents_A = [interpolate_current(v) for v in voltages_V]
    return current_extr, voltages_V, currents_A


def optical_loss_extraction(df_results, device_name):
    """
    Compute average arm losses in four voltage regions:
      V > +5 V  → avg_losses_Vp
      −2 V ≤ V ≤ +5 V → avg_losses_V0
      −20 V ≤ V ≤ −2 V → avg_losses_Vc
      V < −20 V → avg_losses_Vn

    Returns: (avg_losses_Vp, avg_losses_V0, avg_losses_Vc, avg_losses_Vn)
    """
    df_mid = df_results["midpoint_data"][0]
    df_ext = df_results["extrema_data"][0]

    # Comment Koen, I don't think we should base anything on substrings in the device name!
    # I made the change so that if there is no "G20p75" substring in the name, the second option will be default.
    # There are other ways of specifying these voltage ranges, e.g. using analysis_keys column in the manifest
    if "G20p75" in device_name:
        # Region 1: V > +10 V
        mask_mid = df_mid["Midpoint Voltage (V)"] > 10
        avg_mid_Vp = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = df_ext["extrema voltage (V)"] > 10
        avg_ext_Vp = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 2: −5 V ≤ V ≤ +10 V
        mask_mid = (df_mid["Midpoint Voltage (V)"] >= -5) & (df_mid["Midpoint Voltage (V)"] <= 10)
        avg_mid_V0 = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = (df_ext["extrema voltage (V)"] >= -5) & (df_ext["extrema voltage (V)"] <= 10)
        avg_ext_V0 = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 3: −30 V ≤ V ≤ −5 V
        mask_mid = (df_mid["Midpoint Voltage (V)"] >= -30) & (df_mid["Midpoint Voltage (V)"] <= -5)
        avg_mid_Vc = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = (df_ext["extrema voltage (V)"] >= -30) & (df_ext["extrema voltage (V)"] <= -5)
        avg_ext_Vc = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 4: V < −30 V
        mask_mid = df_mid["Midpoint Voltage (V)"] < -30
        avg_mid_Vn = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = df_ext["extrema voltage (V)"] < -30
        avg_ext_Vn = df_ext.loc[mask_ext, "arm_loss_2"].mean()
    else:  # if "G10p0" in device_name or "G5p6" in device_name:
        # Region 1: V > +5 V
        mask_mid = df_mid["Midpoint Voltage (V)"] > 5
        avg_mid_Vp = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = df_ext["extrema voltage (V)"] > 5
        avg_ext_Vp = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 2: −2 V ≤ V ≤ +5 V
        mask_mid = (df_mid["Midpoint Voltage (V)"] >= -2) & (df_mid["Midpoint Voltage (V)"] <= 5)
        avg_mid_V0 = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = (df_ext["extrema voltage (V)"] >= -2) & (df_ext["extrema voltage (V)"] <= 5)
        avg_ext_V0 = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 3: −20 V ≤ V ≤ −2 V
        mask_mid = (df_mid["Midpoint Voltage (V)"] >= -20) & (df_mid["Midpoint Voltage (V)"] <= -2)
        avg_mid_Vc = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = (df_ext["extrema voltage (V)"] >= -20) & (df_ext["extrema voltage (V)"] <= -2)
        avg_ext_Vc = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Region 4: V < −20 V
        mask_mid = df_mid["Midpoint Voltage (V)"] < -20
        avg_mid_Vn = df_mid.loc[mask_mid, "arm_loss_1"].mean()
        mask_ext = df_ext["extrema voltage (V)"] < -20
        avg_ext_Vn = df_ext.loc[mask_ext, "arm_loss_2"].mean()

        # Combine midpoint + extrema for each region
    avg_losses_Vp = (avg_mid_Vp + avg_ext_Vp) / 2
    avg_losses_V0 = (avg_mid_V0 + avg_ext_V0) / 2
    avg_losses_Vc = (avg_mid_Vc + avg_ext_Vc) / 2
    avg_losses_Vn = (avg_mid_Vn + avg_ext_Vn) / 2

    avg_losses_Vp_dB = 10 * np.log10(avg_losses_Vp)
    avg_losses_V0_dB = 10 * np.log10(avg_losses_V0)
    avg_losses_Vc_dB = 10 * np.log10(avg_losses_Vc)
    avg_losses_Vn_dB = 10 * np.log10(avg_losses_Vn)

    # Addition Koen -  add estimate of loss at 15 V
    # (a) Find subset of voltages around 15V
    # (b) Estimate value at 15 V (currently a linear fit)

    # Select data points between 5 V and 30 V
    mid_mask = (df_mid["Midpoint Voltage (V)"] > 5) & (df_mid["Midpoint Voltage (V)"] < 25)
    ext_mask = (df_ext["extrema voltage (V)"] > 5) & (df_ext["extrema voltage (V)"] < 25)

    # Extract the relevant voltage and loss values
    x_mid = df_mid.loc[mid_mask, "Midpoint Voltage (V)"].values
    y_mid = df_mid.loc[mid_mask, "arm_loss_1"].values

    x_ext = df_ext.loc[ext_mask, "extrema voltage (V)"].values
    y_ext = df_ext.loc[ext_mask, "arm_loss_2"].values

    # Combine both datasets
    x_all = np.concatenate([x_mid, x_ext])
    y_all = np.concatenate([y_mid, y_ext])

    # Fit the linear model
    popt, _ = curve_fit(_linear, x_all, y_all)

    # Estimate loss at 15 V
    losses_15V = _linear(15, *popt)
    losses_15V_dB = 10 * np.log10(losses_15V)

    return avg_losses_Vp_dB, avg_losses_V0_dB, avg_losses_Vc_dB, avg_losses_Vn_dB, losses_15V_dB


class _MeasurementTypeError(Exception):
    pass
