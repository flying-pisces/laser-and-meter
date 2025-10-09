from functools import partial
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
from scipy.signal import find_peaks
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    get_length_analysis_key_from_cell_meta,
    extract_common_metadata,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict


def large_signal_dc_vpil(measurement_id: int, ignore_sweeps: list = [0], optical_out_filter: list = []):
    """
    This function estimates DC Vpi(L) based on a "large" voltage sweep, i.e. recording the transmitted power versus
    voltage at a single wavelength.

    Note:
        *Given*:

        - :math:`P(V)`: Power-versus-voltage measurement. On one or more port pairs of a (G)MZI. This could be a single
          sweep (e.g. 40V to 0 V) or a series of consecutive sweeps.

        *Protocol*:

        1. Individual voltage sweeps are isolated and numbered (sweep_number, starting at 0), and are either marked 'up'
           or 'down'.
        2. With exception of the sweeps in the 'ignore_sweeps' parameter, individual sweeps are fitted to
           :math:`P(V)=(a_0+a_1V)\cdot\cos(\mathrm{tuning\_efficiency}(V+V_0)+\mathrm{chirp}\cdot V^2)+(b_0+b_1V)` .
           From this, the phase-versus-voltage curve can be reconstructed and an estimate of :math:`V_\pi` can be made,
           :math:`V_\pi = \pi/(\mathrm{tuning\_efficiency} + 2 \cdot \mathrm{chirp} \cdot V)` .


    Args:
        measurement_id (int): Measurement ID for the device to be analyzed.
        ignore_sweeps (list[int]): [OPTIONAL] The voltage steps are broken up into consecutive monotonic sweeps
            (0, 1, etc.), use this parameter to not analyze specific sweeps. Defaults to [0] since most measurements
            start with a sweep down from the poling voltage (e.g. 40 V).
        optical_out_filter (list[int]): [OPTIONAL] List of output ports to include in the analysis.


    Returns:

        DC Vpi output given the `measurement_id`. The essential output fields are `V0`, `tuning_efficiency`,
        `chirp` (see above fitted function). Derived from that we estimate `VpiL dc_vpil_[m30,...,30]V_Vcm`
        at a predefined set of voltages.

        :code:`output`: ::

            {
                'sweep_number': list[int],        # The fit is performed for consecutive sweeps
                'input_port': list[int],          # Used input port
                'output_port': list[int],         # Used output port
                'direction': list[str],           # 'up' or 'down' depending on sweep direction
                'sweep_V_min': list[float],       # List of minimum voltages for the sweeps
                'sweep_V_max': list[float],       # List of maximum voltages for the sweeps
                'V0': list[float],                # V0 parameter from the fit (unit V)
                'tuning_efficiency': list[float], # f parameter from the fit (unit V^-1)
                'chirp': list[float],             # chirp parameter from the fit (unit V^-2)
                'dc_vpil_[m30, ..., m5,5,...,30]V_Vcm': list[float],  # DC VpiL in Vcm extracted at -30V, ...-5V,
                                                                      # 5V,..., 30V (steps of 5V) bias voltages for
                                                                      # separate sweeps, NaN if not in range
                'mean_dc_vpil_[m30, ..., m5,5,...,30]V_Vcm': float,   # DC VpiL in Vcm extracted at -30V, ...-5V,
                                                                      # 5V,..., 30V (steps of 5V).
                                                                      # bias voltages averaged over sweeps,
                                                                      # NaN if not in range
                'mean_up_dc_vpil_[m30, ..., m5,5,...,30]V_Vcm': float,    # DC VpiL in Vcm extracted at -30V, ...-5V,
                                                                          # 5V,..., 30V (steps of 5V).
                                                                          # bias voltages averaged over sweeps,
                                                                          # upward sweeps only, NaN if not in range
                'mean_down_dc_vpil_[m30, ..., m5,5,...,30]V_Vcm': float   # DC VpiL in Vcm extracted at -30V, ...-5V,
                                                                          # 5V,..., 30V (steps of 5V)
                                                                          # bias voltages averaged over sweeps,
                                                                          # downward sweeps only, NaN if not in range
            }

        The `meta` dictionary contains all metadata provided by
        `maskhub.analysis_functions.measurement.utils.extract_common_metadata`, as well as:

        :code:`meta`: ::

            {
                'individual_ps_length': float,     # Length of individual phase shifters
                'n_ps': int,                       # Number of phase shifters being actively driven
                'total_ps_length': float,          # Total length of actively driven phase shifters
                'pad_force_hi': list[int],         # For electrical IV, force_pad_hi
                'pad_force_lo': list[int],         # For electrical IV, force_pad_lo
                'voltage_V_source': list[float],   # For electrical IV, sourced voltage
                'current_A': list[float]           # For electrical IV, measured current (2 wire)
            }

    """
    measurement = models.Measurement.query.get(measurement_id)
    _validate_measurement_type(measurement_id)
    measurement_data = measurement_to_dataframe(measurement)
    if len(optical_out_filter):
        measurement_data = measurement_data[measurement_data.optical_out.isin(optical_out_filter)].reset_index()
    measurement_data = _opticaliv_dataprep(measurement_data)
    individual_ps_length = get_length_analysis_key_from_cell_meta(measurement)  # Phase shifter length
    n_ps = len(measurement_data.pad_force_hi.unique())  # If the same voltage is supplied to 2 pads, we assume 2 phase shifters
    # are being addreassed
    total_ps_length = n_ps * individual_ps_length
    output_voltages = [
        -30,
        -25,
        -20,
        -15,
        -10,
        -5,
        5,
        10,
        15,
        20,
        25,
        30,
    ]
    fig, axs = plt.subplots(1, 1, figsize=(7, 3.5))
    supplementary_figs = {}
    outputs = []
    meta = extract_common_metadata(measurement)
    meta["individual_ps_length"] = individual_ps_length
    meta["n_ps"] = n_ps
    meta["total_ps_length"] = total_ps_length
    meta["pad_force_hi"] = list(measurement_data.pad_force_hi)
    meta["pad_force_lo"] = list(measurement_data.pad_force_lo)
    meta["voltage_V_source"] = list(measurement_data.voltage_V_source)
    meta["current_A"] = list(measurement_data.current_A_2wire)
    # Add IV plot to supplementary plots
    sup_fig, sup_axs = plt.subplots(1, 1, figsize=(7, 3.5))
    _plot_iv(measurement_data, sup_axs)
    supplementary_figs = {"current_vs_voltage": sup_fig}

    for sweep_number in list(set(measurement_data.sweep_number.unique()) - set(ignore_sweeps)):
        sup_fig, sup_axs = plt.subplots(1, 3, figsize=(14, 3.5))
        for out_ctr, optical_out in enumerate(measurement_data.optical_out.unique()):
            df_filt = measurement_data[(measurement_data.optical_out == optical_out) & (measurement_data.sweep_number == sweep_number)]
            direction = list(df_filt.direction)[0]
            optical_in = list(df_filt.optical_in)[0]

            # Plot measured power
            sup_axs[0].scatter(
                df_filt.voltage_V_source, df_filt.optical_power_mW, color=f"C{out_ctr}", label=f"output_port = {optical_out}"
            )

            # Perform fit
            # For fitted parameters
            fit_V = np.linspace(df_filt.voltage_V_source.min(), df_filt.voltage_V_source.max(), 200)

            V0 = 0.5 * (df_filt.voltage_V_source.max() + df_filt.voltage_V_source.min())
            # 1: Initial guess
            # Amplitude and offset
            P_max = df_filt.optical_power_mW.max()
            P_min = df_filt.optical_power_mW.min()

            # Inital parameter guesses
            V_min = min(df_filt.voltage_V_source)
            V_max = max(df_filt.voltage_V_source)
            V_range = V_max - V_min
            # Initial guesses for a0, b0
            a0 = (P_max - P_min) / 2
            b0 = (P_max + P_min) / 2
            # Initial guess for a and b, assuming constants
            a_guess = [
                a0,
            ]
            n_a = len(a_guess)
            b_guess = [
                b0,
            ]
            n_b = len(b_guess)

            # Estimate period
            # For sufficient periods,
            P_norm = df_filt.optical_power_mW - b0
            autocorr = np.correlate(P_norm, P_norm, mode="full")
            autocorr = autocorr[autocorr.size // 2 :]
            peaks, _ = find_peaks(autocorr)
            step_V = np.mean(np.diff(np.sort(list(df_filt.voltage_V_source.unique()))))
            if len(peaks):
                periods = [peaks[0] * step_V, 0.75 * V_range, V_range, V_range * 1.5, V_range * 2]
            else:
                periods = [0.75 * V_range, V_range, V_range * 1.5, V_range * 2]

            # Fit for multiple periods
            sol_ctr = 0
            for period_idx, period in enumerate(periods):
                # Initial guess psi1
                psi1 = 2 * np.pi / period
                psi_guess = [
                    0.0,
                    psi1,
                    0.0,
                ]
                n_psi = len(psi_guess)

                # Estimate rate of change of period (only if sufficent periods in range)

                if V_range > 2 * period:
                    sub_periods = []
                    for i in range(2):
                        df_partial_seg = (
                            df_filt[df_filt.voltage_V_source < (V_max - V_range / 3)]
                            if i == 0
                            else (df_filt[df_filt.voltage_V_source > (V_min + V_range / 3)])
                        )
                        P_norm = df_partial_seg.optical_power_mW - b0
                        autocorr = np.correlate(P_norm, P_norm, mode="full")
                        autocorr = autocorr[autocorr.size // 2 :]
                        peaks, _ = find_peaks(autocorr)
                        step_V = np.mean(np.diff(np.sort(list(df_partial_seg.voltage_V_source.unique()))))
                        period = peaks[0] * step_V
                        sub_periods.append(period)
                    psi_est = 2 * np.pi / np.array(sub_periods)
                    # Initial guess psi1
                    psi_guess = [
                        0.0,
                        psi1,
                        3 * (psi_est[1] - psi_est[0]) / V_range,
                    ]
                    n_psi = len(psi_guess)

                # Initial guess psi0
                def err(psi0):
                    psi_guess[0] = psi0
                    err = sum(
                        abs(
                            df_filt.optical_power_mW
                            - _chirped_cos_fit(
                                V0, n_a, n_b, n_psi, np.array(df_filt.voltage_V_source), *np.array(a_guess + b_guess + psi_guess)
                            )
                        )
                        ** 2
                    )
                    return err

                psi_test = np.linspace(0, 2 * np.pi, 50)
                psi0 = psi_test[np.argmin([err(p) for p in psi_test])]
                psi_guess[0] = psi0

                # Perform fit, add linear term to A, B and quadratic term to psi
                n_a = len(a_guess)
                n_b = len(b_guess)
                n_psi = len(psi_guess)
                p0 = a_guess + b_guess + psi_guess
                try:
                    params, covariance = curve_fit(
                        partial(
                            _chirped_cos_fit,
                            V0,
                            n_a,
                            n_b,
                            n_psi,
                        ),
                        df_filt.voltage_V_source,
                        df_filt.optical_power_mW,
                        p0=p0,
                    )
                    fitted_try = _chirped_cos_fit(V0, n_a, n_b, n_psi, df_filt.voltage_V_source, *params)
                    mean_sq_diff = np.mean((fitted_try - df_filt.optical_power_mW) ** 2)
                    sol_ctr = sol_ctr + 1
                except RuntimeError as e:
                    print(f"Fitting failed due to a runtime error: {e}")
                    mean_sq_diff = None
                except ValueError as e:
                    print(f"Fitting failed due to a value error: {e}")
                    mean_sq_diff = None

                if sol_ctr == 1 and mean_sq_diff is not None:
                    mean_sq_diff_best = mean_sq_diff
                    psi_guess_best = psi_guess
                    params_best = params
                if sol_ctr > 1 and mean_sq_diff is not None:
                    if mean_sq_diff < mean_sq_diff_best:
                        mean_sq_diff_best = mean_sq_diff
                        psi_guess_best = psi_guess
                        params_best = params
            if sol_ctr > 0:  # Fit was successful
                # Plot initial guess in supplementary plot, perhaps useful for debugging
                sup_axs[0].plot(
                    fit_V,
                    _chirped_cos_fit(V0, n_a, n_b, n_psi, fit_V, *np.array(a_guess + b_guess + psi_guess_best)),
                    alpha=0.4,
                    color=f"C{out_ctr}",
                    label=f"output_port = {optical_out}, initial guess",
                )

                fit_power_mW = _chirped_cos_fit(V0, n_a, n_b, n_psi, fit_V, *params_best)
                sup_axs[0].plot(fit_V, fit_power_mW, color=f"C{out_ctr}", label=f"output_port = {optical_out}, fit")

                psi = params_best[-n_psi:]

                # Convert to definition used by System Validation
                chirp = psi[2]
                efficiency = psi[1] - 2 * V0 * psi[2]
                V0_new = -(psi[0] - psi[1] * V0 + psi[2] * V0**2) / efficiency

                def psi_func(V):
                    return efficiency * (V - V0_new) + chirp * V**2

                def vpi_func(V):
                    return np.pi / sum((i + 1) * psi_ * (V - V0) ** i for i, psi_ in enumerate(psi[1:]))

                def vpil_func(V):
                    return vpi_func(V) * total_ps_length * 100

                fit_psi = psi_func(fit_V)
                sup_axs[1].plot(fit_V, fit_psi, color=f"C{out_ctr}", label=f"output_port = {optical_out}, fit")

                # Plot and extract Vpi
                fit_Vpi = vpi_func(fit_V)
                sup_axs[2].plot(fit_V, fit_Vpi, color=f"C{out_ctr}", label=f"output_port = {optical_out}, fit")

                outputs_new = {
                    "sweep_number": sweep_number,
                    "input_port": optical_in,
                    "output_port": optical_out,
                    "direction": direction,
                    "sweep_V_min": df_filt.voltage_V_source.min(),
                    "sweep_V_max": df_filt.voltage_V_source.max(),
                    "V0": V0_new,
                    "tuning_efficiency": efficiency,
                    "chirp": chirp,
                }

                for v in output_voltages:
                    if v >= df_filt.voltage_V_source.min() and v <= df_filt.voltage_V_source.max():
                        outputs_new[f"dc_vpil_{v}V_Vcm"] = vpil_func(v)
                    else:
                        outputs_new[f"dc_vpil_{v}V_Vcm"] = None

                axs.scatter(
                    output_voltages,
                    [outputs_new[f"dc_vpil_{v}V_Vcm"] for v in output_voltages],
                    marker="^" if direction == "up" else "v",
                    alpha=0.4,
                    label="_nolegend_",
                )

            else:
                outputs_new = {
                    "sweep_number": sweep_number,
                    "input_port": optical_in,
                    "output_port": optical_out,
                    "direction": direction,
                    "sweep_V_min": df_filt.voltage_V_source.min(),
                    "sweep_V_max": df_filt.voltage_V_source.max(),
                    "V0": None,
                    "tuning_efficiency": None,
                    "chirp": None,
                }
                for v in output_voltages:
                    outputs_new[f"dc_vpil_{v}V_Vcm"] = None
            outputs.append(outputs_new)

        sup_axs[0].legend()
        sup_axs[0].set_ylabel("Power (mW)")
        sup_axs[0].set_xlabel("Voltage (V)")
        sup_axs[0].grid(True)
        sup_axs[1].legend()
        sup_axs[1].set_ylabel("Phase (rad)")
        sup_axs[1].set_xlabel("Voltage (V)")
        sup_axs[1].grid(True)
        sup_axs[2].legend()
        sup_axs[2].set_ylabel("Vpi (V)")
        sup_axs[2].set_xlabel("Voltage (V)")
        sup_axs[2].grid(True)
        sup_fig.suptitle(f"Sweep {sweep_number}, {direction}")
        sup_fig.tight_layout()
        supplementary_figs[f"power_vs_voltage_sweep{sweep_number}"] = sup_fig

    outputs = pd.DataFrame(outputs)
    output = {col: outputs[col].to_list() for col in outputs.columns}

    # Add averages to output + plot averages
    for v in output_voltages:
        output[f"mean_dc_vpil_{v}V_Vcm"] = outputs[f"dc_vpil_{v}V_Vcm"].mean()
        output[f"mean_up_dc_vpil_{v}V_Vcm"] = outputs[outputs["direction"] == "up"][f"dc_vpil_{v}V_Vcm"].mean()
        output[f"mean_down_dc_vpil_{v}V_Vcm"] = outputs[outputs["direction"] == "down"][f"dc_vpil_{v}V_Vcm"].mean()
        if np.isnan(output[f"mean_dc_vpil_{v}V_Vcm"]):
            output[f"mean_dc_vpil_{v}V_Vcm"] = None
        if np.isnan(output[f"mean_up_dc_vpil_{v}V_Vcm"]):
            output[f"mean_up_dc_vpil_{v}V_Vcm"] = None
        if np.isnan(output[f"mean_down_dc_vpil_{v}V_Vcm"]):
            output[f"mean_down_dc_vpil_{v}V_Vcm"] = None

    axs.scatter(
        output_voltages, [output[f"mean_up_dc_vpil_{v}V_Vcm"] for v in output_voltages], c="k", marker="^", alpha=0.6, label="mean, up only"
    )
    axs.scatter(
        output_voltages,
        [output[f"mean_down_dc_vpil_{v}V_Vcm"] for v in output_voltages],
        c="k",
        marker="v",
        alpha=0.6,
        label="mean, down only",
    )
    axs.scatter(output_voltages, [output[f"mean_dc_vpil_{v}V_Vcm"] for v in output_voltages], c="r", marker="x", alpha=1, label="mean, all")
    axs.legend()
    axs.set_ylabel("VpiL (Vcm)")
    axs.set_xlabel("Voltage (V)")
    axs.grid(True)

    # Replace "-" in output columns by "m"
    output = {key.replace("-", "m"): value for key, value in output.items()}

    return AnalysisFunctionOutput(
        output=output,
        summary_plot=matplotlib_fig_to_png(fig),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supplementary_figs),
        meta=meta,
    )


def _chirped_cos(
    V,
    V0,
    a,
    b,
    psi,
):
    a_scalar = sum(a_ * (V - V0) ** i for i, a_ in enumerate(a))
    b_scalar = sum(b_ * (V - V0) ** i for i, b_ in enumerate(b))
    psi_scalar = sum(psi_ * (V - V0) ** i for i, psi_ in enumerate(psi))
    return a_scalar * np.cos(psi_scalar) + b_scalar


def _chirped_cos_fit(V0, n_a, n_b, n_psi, V, *args):
    a = args[0:n_a]
    b = args[n_a : n_a + n_b]
    psi = args[n_a + n_b : n_a + n_b + n_psi]
    return _chirped_cos(
        V,
        V0,
        a,
        b,
        psi,
    )


def _opticaliv_dataprep(df):
    # Add some columns to dataframe
    # 1. Round voltage_V_source
    df["voltage_V_source"] = df["voltage_V_source"].round(1)
    # 2. Add optical power in mW
    if "optical_power_dBm" in df.columns:
        df["optical_power_mW"] = 10 ** (df.optical_power_dBm / 10)
    elif "optical_power_W" in df.columns:
        if np.mean(df.optical_power_W) < 0:
            # This is to deal with an error on T&Ms side, some powers are reported as W, but should be dBm...
            df["optical_power_mW"] = 10 ** (df.optical_power_W / 10)
        else:
            df["optical_power_mW"] = df.optical_power_W * 1000

    # 3. Identify upward and downward sweeps
    # Step 1: Identify the direction changes
    df["direction"] = df["voltage_V_source"].diff().fillna(0).apply(lambda x: "up" if x > 0 else ("down" if x < 0 else "same"))
    df.loc[0, "direction"] = "down"
    for i in range((len(df))):
        if df.loc[i, "direction"] == "same":
            df.loc[i, "direction"] = df.loc[i - 1, "direction"]

    # Step 2: Identify inflection points (where direction changes)
    inflection_points = df[(df["direction"] != df["direction"].shift(-1)) & (df["direction"] != "same")].index
    # Step 3: Duplicate inflection points
    for setp in df.loc[inflection_points].setpoint_num:
        inflection_points_df = df.loc[df.setpoint_num == setp].copy()
        end_idx = inflection_points_df.index.max()
        inflection_points_df["direction"] = "up" if list(inflection_points_df["direction"])[0] == "down" else "down"
        df_before_block = df.iloc[: end_idx + 1]
        df_after_block = df.iloc[end_idx + 1 :]
        df = pd.concat([df_before_block, inflection_points_df, df_after_block], ignore_index=True)

    # Step 4: Assign sweep numbers
    sweep_number = 0
    sweep_numbers = []
    direction = None
    voltage_V_source_sequence = df["voltage_V_source"][df["voltage_V_source"].shift(1) != df["voltage_V_source"]].tolist()

    for i in range(len(df)):
        if i == 0:
            direction = df.loc[i, "direction"]
            sweep_numbers.append(sweep_number)
        else:
            if df.loc[i, "direction"] != direction and df.loc[i, "direction"] != "same":
                direction = df.loc[i, "direction"]
                sweep_number += 1
            # Identify sudden jumps in voltage
            elif abs(df.loc[i, "voltage_V_source"] - df.loc[i - 1, "voltage_V_source"]) > 10 * np.mean(
                abs(np.array(voltage_V_source_sequence)[:-1] - np.array(voltage_V_source_sequence)[1:])
            ):
                sweep_number += 1
            sweep_numbers.append(sweep_number)

    df["sweep_number"] = sweep_numbers
    df = df[df["sweep_number"] != df["sweep_number"].max()]
    return df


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


class _MeasurementTypeError(Exception):
    pass
