from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
)
from maskhub.analysis_functions.utils.queries import (
    measurement_query,
    analysis_query,
)
from maskhub.analysis_functions.utils.output_validation import ensure_json_serializable
import xarray as xr
import numpy as np
import pandas as pd
from itertools import product
from typing import Tuple, List
import matplotlib.pyplot as plt


def s21_extract(
    measurement_id: int,
    ref_run_id: int = None,
    filter_r2: float = 0.95,
    delay_removed: bool = True,
    *Args,
    **Kwargs,
):
    """
    Extract the S21 parameters from a measurement
    normalize the S21 parameters to the AC Vπ parameters.
    Args:
        measurement_id: The ID of the measurement to extract the S21 parameters from.
        ref_run_id: The ID of the reference run to use for the AC Vπ parameters.
        filter_r2: The minimum R-squared value to use for the S21 parameters.
        delay_removed: Whether to remove the delay from the S21 parameters.
    Returns:
        The fitted S21 parameters extracted from the measurement.
        The summary plot of the S21 parameters extracted from the measurement.
        :code:`output`: ::
            {
                "bias_voltage": list[float],
                "poly_fit_coefs_amp": list[float],
                "poly_fit_coefs_ang": list[float],
                "ref_analysis_id": int,
            }
        The meta fields are specified for the execution flags.
        :code:`meta`: ::
            {
                "execution_flags": list[str],
            }
    Owner:
        Jingwei Ling (jling@psiquantum.com)
    """
    # get the measurement and convert to dataframe/dataset
    output = {}
    mea = measurement_query(measurement_id).one_or_none()
    s_df = measurement_to_dataframe(mea)
    s_ds = _s_df_to_ds(s_df)
    # get the reference AC Vπ analysis
    ref_analysis, vpi_df, ref_analysis_id = _get_ref_analysis(
        mea, ref_run_id, filter_r2
    )
    output["ref_analysis_id"] = ref_analysis_id
    # only keep the matched bias voltages
    s_ds, vpi_df, matched_bias_V = _get_matched_bias_voltage(s_ds, vpi_df)
    if len(matched_bias_V) == 0:
        return AnalysisFunctionOutput(
            output=output,
            measurement_id=measurement_id,
            meta={"execution_flags": ["NO_MATCHED_BIAS_VOLTAGES"]},
            summary_plot=matplotlib_fig_to_png(_dummy_plot()),
        )
    s_ds_rescaled, vpi_df_rescaled = _rescale_eo(s_ds, vpi_df)
    poly_fit_df = _poly_fit_s31(matched_bias_V, s_ds_rescaled)
    if delay_removed:
        s_ds_rescaled, poly_fit_df = _remove_delay(s_ds_rescaled, poly_fit_df)
    summary_plot = _plot_summary_plot(s_ds_rescaled, vpi_df_rescaled, poly_fit_df)
    output.update(ensure_json_serializable(poly_fit_df.to_dict()))
    return AnalysisFunctionOutput(
        output={**output},
        meta={
            "execution_flags": ["S21_EXTRACTED"],
            #     **meta,
        },
        summary_plot=matplotlib_fig_to_png(summary_plot),
        # supplementary_plots=supplementary_plots,
        measurement_id=measurement_id,
    )


def _get_ref_analysis(measurement, ref_run_id: int = None, filter_r2=None):
    die_id = measurement.die.id
    device_id = measurement.device.id
    function_name = "time_domain_ac_vpi"
    if ref_run_id is None:
        ref_analysis = analysis_query(
            die_id=die_id, device_id=device_id, function_name=function_name
        ).first()
    else:
        ref_analysis = analysis_query(
            die_id=die_id,
            device_id=device_id,
            function_name=function_name,
            run_id=ref_run_id,
        ).first()
    print(f"Ref AC Vπ analysis: {ref_analysis}")
    df_vpi = pd.DataFrame(ref_analysis.output)
    df_vpi = df_vpi[
        [
            "vpi_V",
            "vpil_Vcm",
            "bias_voltage_V",
            "frequency_Hz",
            "r_squared",
            "ps_length_cm",
        ]
    ]
    df_vpi = df_vpi.sort_values(by="bias_voltage_V")
    if filter_r2 is not None:
        df_vpi = df_vpi[df_vpi["r_squared"] >= filter_r2]
    return ref_analysis, df_vpi, ref_analysis.id


def _dummy_plot(msg="No AC Vπ analysis or No matched bias voltages in AC Vπ output"):
    fig = plt.figure()
    plt.text(0.5, 0.5, msg, fontsize=12, ha="center", va="center")
    plt.axis("off")
    plt.close()
    return fig


def _s_df_to_ds(
    s_df: pd.DataFrame,
    ports: int = 3,
    logmag_col_template: str = "S{p_out}{p_in}_logmag_db",
    angle_col_template: str = "S{p_out}{p_in}_angle_deg",
) -> xr.Dataset:
    """
    Convert a DataFrame of S-parameters to an xarray Dataset containing the S-matrix.

    Conventions:
      - RF convention S_ij = wave OUT of port i / wave IN at port j (others matched).
      - Column templates must follow that convention: first index = out, second = in.
        e.g., S21 is output=2, input=1.

    Args:
        s_df: DataFrame containing columns like:
              'bias_voltage_ch_a_V', 'frequency_Hz',
              f"S{out}{in}_logmag_db", f"S{out}{in}_angle_deg"
        bias_voltage: Filter to this bias. If None, include all.
        ports: Number of ports in the network.
        logmag_col_template / angle_col_template:
              Templates with placeholders {out} and {in} (1-based).

    Returns:
        xr.Dataset with dims: (bias_voltage, frequency_Hz, port_out, port_in)
        Variable 'S' is complex (linear magnitude * exp(j*phase)).
        port indices in coords are 0-based.
    """
    bias_voltages = np.array(sorted(s_df["bias_voltage_ch_a_V"].unique()), dtype=float)
    freq = np.array(sorted(s_df["frequency_Hz"].unique()), dtype=float)
    S = np.zeros((len(bias_voltages), len(freq), ports, ports), dtype=np.complex128)

    for b_idx, bv in enumerate(bias_voltages):
        df_bv = (
            s_df[s_df["bias_voltage_ch_a_V"] == bv]
            .set_index("frequency_Hz")
            .reindex(freq)
        )
        for p_out, p_in in product(range(ports), range(ports)):
            logmag_col = logmag_col_template.format(p_out=p_out + 1, p_in=p_in + 1)
            angle_col = angle_col_template.format(p_out=p_out + 1, p_in=p_in + 1)
            logmag = df_bv[logmag_col].to_numpy()
            angle = df_bv[angle_col].to_numpy()
            S[b_idx, :, p_out, p_in] = 10 ** (logmag / 20.0) * np.exp(
                1j * np.deg2rad(angle)
            )

    ds = xr.Dataset(
        {"S": (("bias_voltage", "frequency_Hz", "port_out", "port_in"), S)},
        coords={
            "bias_voltage": bias_voltages,
            "frequency_Hz": freq,
            "port_out": np.arange(ports),  # 0-based
            "port_in": np.arange(ports),  # 0-based
        },
    )
    return ds


def _get_matched_bias_voltage(s_ds: xr.Dataset, vpi_df: pd.DataFrame):
    bias_V_from_s_ds = s_ds.bias_voltage.values
    bias_V_from_vpi_df = vpi_df.bias_voltage_V.unique()
    matched_bias_V = np.intersect1d(bias_V_from_s_ds, bias_V_from_vpi_df)
    # Filter s_ds and vpi_df to only include matched bias voltages
    s_ds_filtered = s_ds.sel(bias_voltage=matched_bias_V)
    vpi_df_filtered = vpi_df[vpi_df.bias_voltage_V.isin(matched_bias_V)]
    print(f"Matched bias voltages: {matched_bias_V}")
    return s_ds_filtered, vpi_df_filtered, matched_bias_V


def _rescale_eo(
    s_ds: xr.Dataset,
    vpi_df: pd.DataFrame,
    in_port: int = 0,
    term_port: int = 1,
    eo_port: int = 2,
) -> Tuple[xr.Dataset, List[Tuple[float, list]]]:
    """
    Rescale EO paths of a 3-port network measured with the second port terminated,
    using sparse Vpi*L calibration points provided in a DataFrame.

    Parameters
    ----------
    s_ds : xr.Dataset
        Must contain:
          - DataArray s_ds["S"] with dims (bias_voltage, frequency_Hz, port_out, port_in)
          - Coordinates "bias_voltage" and "frequency_Hz"
    vpi_df : pd.DataFrame
        Must contain columns:
          - "bias_voltage_V"
          - "frequency_Hz"
          - "vpil_Vcm"     (Vpi * L in V·cm at that frequency/bias)
          - "ps_length_cm" (phase shifter/device length in cm)
        Can include multiple rows per bias and frequency.
    in_port : int
        Drive/input port index (default 0).
    term_port : int
        Port index that was terminated in measurement (default 1).
    eo_port : int
        EO output port index (default 2).

    Returns
    -------
    (xr.Dataset, list[(bias_voltage, [(f_ref_Hz, VpiL_cmV), ...])])
        - The dataset with a new DataArray "S_rescaled" (same dims/coords as "S").
        -
    """
    # --- Pull coordinates and data handles
    biases = s_ds.bias_voltage.values
    # freqs = s_ds.frequency_Hz.values
    S_da = s_ds["S"]  # dims: (bias_voltage, frequency_Hz, port_out, port_in)

    # --- Assume constant device length across rows
    L_cm = float(vpi_df["ps_length_cm"].iloc[0])

    # --- Prepare outputs
    out_S = xr.zeros_like(S_da)
    vpi_df = vpi_df.copy()
    vpi_df[["vpi_term_V", "vpil_term_Vcm"]] = None
    vpi_df[["v+pi_term_V", "v+pil_term_Vcm"]] = None

    # --- Helper: compute S11(open), S31(open) after algebraically opening the terminated port (Γ=+1)
    def oc_S11_S31_at_freq(S_full_3x3: np.ndarray) -> Tuple[complex, complex]:
        keep = [p for p in range(3) if p != term_port]
        in_idx = keep.index(in_port)
        eo_idx = keep.index(eo_port)
        S_aa = S_full_3x3[np.ix_(keep, keep)]
        S_ab = S_full_3x3[np.ix_(keep, [term_port])]
        S_ba = S_full_3x3[np.ix_([term_port], keep)]
        S_bb = S_full_3x3[term_port, term_port]

        denom = 1 - S_bb
        if np.isclose(denom, 0.0):
            denom = 1e-12 + 0j  # guard near singularity

        S_open = S_aa + (S_ab @ S_ba) / denom
        return S_open[in_idx, in_idx], S_open[eo_idx, in_idx]

    # --- Process each bias separately
    for b in biases:
        # Extract S for this bias: shape (nf, 3, 3)
        S_bias = S_da.sel(bias_voltage=b)
        # Filter calibration points for this bias
        df_b = vpi_df[vpi_df["bias_voltage_V"] == b].sort_values("frequency_Hz")
        # Compute a single global scale for this bias from all its reference points
        rescales = []
        # Vpi_open = [[],[]]
        for f_ref, Vpi in zip(df_b["frequency_Hz"].values, df_b["vpi_V"].values):
            # Interpolate S at the exact reference frequency
            S_ref = S_bias.interp(frequency_Hz=float(f_ref))
            S_mat = np.asarray(S_ref.squeeze(drop=True).values)  # shape (3, 3)
            # get terminated (matched) equivalents directly from S_mat by dropping term_port
            keep = [p for p in range(3) if p != term_port]
            in_idx = keep.index(in_port)
            eo_idx = keep.index(eo_port)
            S_aa = S_mat[np.ix_(keep, keep)]  # effective 2-port for Γ=0 (matched)
            _, S31_term = S_aa[in_idx, in_idx], S_aa[eo_idx, in_idx]
            # calculate S11(open), S31(open) after algebraically opening port 1 (Γ=+1)
            S11_open, S31_open = oc_S11_S31_at_freq(S_mat)
            # compute term_over_open
            Vpluspi_open = Vpi / np.abs(1.0 + S11_open)
            Vpluspi_term = Vpluspi_open / np.abs(S31_term) * np.abs(S31_open)
            Vpi_term = Vpluspi_term * np.abs(1.0 + S11_open)
            mask = (vpi_df["frequency_Hz"] == f_ref) & (vpi_df["bias_voltage_V"] == b)

            vpi_df.loc[mask, "vpi_term_V"] = Vpi_term
            vpi_df.loc[mask, "vpil_term_Vcm"] = Vpi_term * L_cm
            vpi_df.loc[mask, "v+pi_term_V"] = Vpluspi_term
            vpi_df.loc[mask, "v+pil_term_Vcm"] = Vpluspi_term * L_cm
            # the rescale is to get the s31 abosolute efficiency relative to the V+
            # scale = (π ) / (|S31_term| * V+,pi)
            scale = np.pi / (np.abs(S31_term) * Vpluspi_term)
            rescales.append(scale)

        rescale_factor = float(np.mean(rescales))
        # Apply the single global scale to EO output row in the ORIGINAL network:
        # Scale S[eo_port, :] for all frequencies (i.e., S31 and S32 in a 3-port)
        S_scaled = S_bias.copy()
        S_scaled[:, eo_port, :] *= rescale_factor

        out_S.loc[dict(bias_voltage=b)] = S_scaled

    return s_ds.assign(S_rescaled=out_S), vpi_df


def _poly_fit_s31(matched_bias_V, s_ds_rescaled):

    df = pd.DataFrame(
        [], columns=["bias_voltage", "poly_fit_coefs_amp", "poly_fit_coefs_ang"]
    )
    for b in matched_bias_V:
        s31 = s_ds_rescaled.sel(bias_voltage=b, port_in=0, port_out=2).S_rescaled.values
        s31_amp = np.abs(s31)
        s31_ang = np.unwrap(np.angle(s31))
        f_hz = s_ds_rescaled.frequency_Hz.values
        poly_amp = np.polyfit(f_hz, s31_amp, deg=7)
        poly_ang = np.polyfit(f_hz, s31_ang, deg=7)
        df.loc[len(df)] = {
            "bias_voltage": b,
            "poly_fit_coefs_amp": poly_amp,
            "poly_fit_coefs_ang": poly_ang,
        }
    return df


def _remove_delay(s_ds_rescaled, poly_fit_df):
    s_ds_delay_removed = s_ds_rescaled.copy()
    poly_fit_df_delay_removed = poly_fit_df.copy()
    for b in s_ds_delay_removed.bias_voltage.values:
        s31 = s_ds_delay_removed.sel(
            bias_voltage=b, port_in=0, port_out=2
        ).S_rescaled.values
        s31_amp = np.abs(s31)
        s31_ang = np.unwrap(np.angle(s31))
        f_hz = s_ds_delay_removed.frequency_Hz.values
        poly_ang = poly_fit_df_delay_removed.loc[
            poly_fit_df["bias_voltage"] == b, "poly_fit_coefs_ang"
        ].values[0]
        s31_fit_ang_linear = np.polyval(poly_ang[-2:], f_hz)
        s31_ang_residuals = s31_ang - s31_fit_ang_linear
        S31_residuals = s31_amp * np.exp(1j * s31_ang_residuals)
        s_ds_delay_removed.S_rescaled.loc[
            dict(bias_voltage=b, port_in=0, port_out=2)
        ] = S31_residuals
        # Set the last two elements of the poly_fit_coefs_ang array to 0 for the current bias voltage
        mask = poly_fit_df_delay_removed["bias_voltage"] == b
        row_idx = poly_fit_df_delay_removed.index[mask]

        # take the linear terms of the poly_fit_coefs_ang array and set them to 0
        coefs = poly_fit_df_delay_removed.at[row_idx[0], "poly_fit_coefs_ang"]
        coefs = np.array(coefs, dtype=float)
        coefs[-2:] = 0
        poly_fit_df_delay_removed.at[row_idx[0], "poly_fit_coefs_ang"] = coefs
    return s_ds_delay_removed, poly_fit_df_delay_removed


def _plot_summary_plot(s_ds_rescaled, vpi_df_rescaled, poly_fit_df):
    bias_voltages = s_ds_rescaled.bias_voltage.values
    f_hz = s_ds_rescaled.frequency_Hz.values

    fig, axs = plt.subplots(1, 2, figsize=(14, 6))

    # Use a colormap for consistent colors
    cmap = plt.get_cmap("Set1")
    color_dict = {bias_V: cmap(i % cmap.N) for i, bias_V in enumerate(bias_voltages)}

    # --- Left: Amplitude (S31 + fit + scatter for Vpi) ---
    handles = []
    labels = []

    # Plot |S31| lines (original) for each bias voltage
    for i, bias_V in enumerate(bias_voltages):
        color = color_dict[bias_V]
        s31 = s_ds_rescaled.sel(
            bias_voltage=bias_V, port_in=0, port_out=2
        ).S_rescaled.values

        (line,) = axs[0].plot(
            f_hz, np.abs(s31), marker=".", label=f"S31, bias={bias_V}V", color=color
        )
        handles.append(line)
        labels.append(f"S31, bias={bias_V}V")

    # Plot fit for amplitude (if available) for each bias voltage
    for i, bias_V in enumerate(bias_voltages):
        color = color_dict[bias_V]
        row = poly_fit_df[poly_fit_df["bias_voltage"] == bias_V]
        if not row.empty:
            coefs_amp = row.iloc[0]["poly_fit_coefs_amp"]
            s31_fit_amp = np.polyval(coefs_amp, f_hz)
            (fit_line,) = axs[0].plot(
                f_hz,
                s31_fit_amp,
                linestyle="--",
                color=color,
                alpha=0.7,
                label=f"Fit |S31|, bias={bias_V}V",
            )
            handles.append(fit_line)
            labels.append(f"Fit |S31|, bias={bias_V}V")

    # Scatter Vpi points
    for i, bias_V in enumerate(bias_voltages):
        color = color_dict[bias_V]
        vpi_df_b = vpi_df_rescaled[vpi_df_rescaled["bias_voltage_V"] == bias_V]
        freq = vpi_df_b["frequency_Hz"].values
        vpluspi_term_V = vpi_df_b["v+pi_term_V"].values
        if len(freq) > 0:
            scatter = axs[0].scatter(
                freq,
                np.pi / vpluspi_term_V,
                label=rf"$V_{{+\pi}}$ (bias={bias_V}V)",
                zorder=10,
                s=40,
                color=color,
                edgecolor="black",
                linewidth=1.1,
                marker="o",
            )
            handles.append(scatter)
            labels.append(rf"$V_{{+\pi}}$ (bias={bias_V}V)")

    axs[0].set_xscale("log")
    axs[0].set_xlabel("Frequency (Hz)")
    axs[0].set_ylabel("EO S [rad/V]")
    axs[0].set_title("EO S Amplitude + $V_{+\pi}$ + Fit")
    axs[0].grid(True, which="both", ls="--")

    # Single legend with two columns, scatter legend style preserved
    axs[0].legend(
        handles=handles,
        labels=labels,
        fontsize=8,
        loc="best",
        ncol=3,
        title="S31 lines | Fit | $V_{+\\pi}$ points",
    )

    # --- Right: Phase (unwrap, force to 0 at start, plot fit) ---
    phase_handles = []
    phase_labels = []
    # Plot original phase data for each bias voltage
    for i, bias_V in enumerate(bias_voltages):
        color = color_dict[bias_V]
        s31 = s_ds_rescaled.sel(
            bias_voltage=bias_V, port_in=0, port_out=2
        ).S_rescaled.values
        phase_s31 = np.unwrap(np.angle(s31))
        (ph,) = axs[1].plot(
            f_hz, phase_s31, label=f"S31 phase, bias={bias_V}V", color=color
        )
        phase_handles.append(ph)
        phase_labels.append(f"S31 phase, bias={bias_V}V")

    # Plot fit for phase (if available) for each bias voltage
    for i, bias_V in enumerate(bias_voltages):
        color = color_dict[bias_V]
        row = poly_fit_df[poly_fit_df["bias_voltage"] == bias_V]
        if not row.empty:
            coefs_ang = row.iloc[0]["poly_fit_coefs_ang"]
            s31_fit_ang = np.polyval(coefs_ang, f_hz)
            s31_fit_ang = s31_fit_ang - s31_fit_ang[0]  # force to 0 at start
            (fit_ph,) = axs[1].plot(
                f_hz,
                s31_fit_ang,
                linestyle="--",
                color=color,
                alpha=0.7,
                label=f"Fit phase, bias={bias_V}V",
            )
            phase_handles.append(fit_ph)
            phase_labels.append(f"Fit phase, bias={bias_V}V")

    axs[1].set_xscale("log")
    axs[1].set_xlabel("Frequency (Hz)")
    axs[1].set_ylabel("Phase (rad, unwrapped, 0 at f[0])")
    axs[1].set_title("EO S Phase vs Frequency + Fit")
    axs[1].grid(True, which="both", ls="--")

    # Only lineplot legend on the left for phase
    axs[1].legend(
        handles=phase_handles, labels=phase_labels, fontsize=8, loc="best", ncol=2
    )

    plt.tight_layout()
    plt.close()
    return fig
