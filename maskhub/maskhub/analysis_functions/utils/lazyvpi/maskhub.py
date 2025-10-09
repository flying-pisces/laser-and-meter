import dataclasses
from collections.abc import Iterable
from typing import cast

import matplotlib.figure
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd

from .exceptions import FitterException
from .lazyvpi import (
    Error,
    FailedFit,
    FitConfig,
    SuccessfulFit,
    fit_ac_vpi,
    fit_ac_vpi_multi,
    mzi_model,
)


@dataclasses.dataclass
class MeasurementParams:
    frequency_Hz: float
    bias_voltage_V: float
    poling_duration_s: float
    rf_amp_Vpp: float
    wavelength_um: float
    ps_length_cm: float | None

    def __init__(
        self,
        frequency_Hz: float,
        bias_voltage_V: float,
        poling_duration_s: float,
        rf_amp_Vpp: float,
        wavelength_m: float | None = None,
        ps_length_cm: float | None = None,
        wavelength_um: float | None = None,
    ) -> None:
        if (wavelength_m is None) == (wavelength_um is None):
            raise ValueError("Must provide exactly one of wavelength_m or wavelength_um")

        if wavelength_um is None:
            assert isinstance(wavelength_m, float)
            wavelength_um = wavelength_m * 1e6
        assert isinstance(wavelength_um, float)

        self.frequency_Hz = frequency_Hz
        self.bias_voltage_V = bias_voltage_V
        self.poling_duration_s = poling_duration_s
        self.rf_amp_Vpp = rf_amp_Vpp
        self.wavelength_um = wavelength_um
        self.ps_length_cm = ps_length_cm

    def to_dict(self) -> dict[str, float]:
        return dataclasses.asdict(self)


@dataclasses.dataclass
class TimeDomainACVpiResult:
    fit: SuccessfulFit | FailedFit | Error
    params: MeasurementParams

    def to_dict(self) -> dict[str, float | bool | str]:
        d = {}
        d.update(self.params.to_dict())

        d["success"] = self.fit.success
        d["message"] = self.fit.message

        if isinstance(self.fit, SuccessfulFit):
            d.update(
                {
                    "r_squared": self.fit.r_squared,
                    "rel_err": self.fit.rel_err,
                    "rms_err": self.fit.rms_err,
                    "rms_noise": self.fit.rms_noise,
                }
            )
            d.update(self.fit.p_opt.to_dict(suffix="_opt"))

            if self.fit.has_error_bar:
                assert self.fit.p_error is not None
                d.update(self.fit.p_error.to_dict(suffix="_error"))

                if self.params.rf_amp_Vpp is not None:
                    d["vpi_error_V"] = self.fit.vpi_error_V(self.params.rf_amp_Vpp)
                if self.params.rf_amp_Vpp is not None and self.params.ps_length_cm is not None:
                    d["vpil_error_Vcm"] = self.fit.vpil_error_Vcm(self.params.rf_amp_Vpp, self.params.ps_length_cm)

            if self.params.rf_amp_Vpp is not None:
                d["vpi_V"] = self.fit.vpi_V(self.params.rf_amp_Vpp)
            if self.params.rf_amp_Vpp is not None and self.params.ps_length_cm is not None:
                d["vpil_Vcm"] = self.fit.vpil_Vcm(self.params.rf_amp_Vpp, self.params.ps_length_cm)
        else:
            assert isinstance(self.fit, (FailedFit, Error))

        return d


# The output columns should be sorted into a convenient order for viewing,
# since Maskhub will show a results table.
OUTPUT_COLS = [
    "vpi_V",
    "vpi_error_V",
    "vpil_Vcm",
    "vpil_error_Vcm",
    "r_squared",
    "mu_opt",
    "nu_opt",
    "phi_opt",
    "ampl_opt",
    "bias_opt",
    "mu_error",
    "nu_error",
    "phi_error",
    "ampl_error",
    "bias_error",
    "rel_err",
    "rms_err",
    "rms_noise",
    "bias_voltage_V",
    "frequency_Hz",
    "poling_duration_s",
    "rf_amp_Vpp",
    "wavelength_um",
    "ps_length_cm",
]

META_COLS = ["message", "success"]


def _get_interval_bounds(tt: npt.NDArray[np.float64]) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """
    Calculate the starting and ending indices of subarrays of tt with increasing
    values. This is for separating concatenated time traces.

    Args:
        tt: array of timesteps, piecewise monotonic increasing

    Example:
        >>> _get_interval_bounds([0, 1, 2, 0, 1, 0, 1, 2])
        (array([0, 3, 5]), array([3, 5, 8]))

        >>> _get_interval_bounds([-0.1, 0, 0.1])
        (array([0]), array([3]))
    """
    jumps = np.diff(tt, prepend=tt[0]) < 0
    idx_start = np.concatenate(([0], np.where(jumps)[0]))
    idx_end = np.concatenate((idx_start[1:], [len(tt)]))
    return idx_start, idx_end


def split_df_into_traces(df: pd.DataFrame) -> list[pd.DataFrame]:
    """
    Split a dataframe into sections with monotonic increasing "t_out_s" values.
    """
    starts, ends = _get_interval_bounds(df.t_out_s.to_numpy())
    return [df.iloc[i0:i1] for (i0, i1) in zip(starts, ends)]


def time_domain_ac_vpi(
    measurement_data: pd.DataFrame,
    ps_length_cm: float | list[float] | None,
    fit_segments_simultaneously: bool,
    title_postfix: str,
    fit_config: FitConfig,
) -> tuple[pd.DataFrame, matplotlib.figure.Figure, dict[str, matplotlib.figure.Figure]]:
    # --- group by test conditions
    fit_outputs = []
    supplementary_figs = {}

    groupby_cols = [
        "RF_freq_Hz",
        "bias_voltage_V",
        "t_poling_s",
        "RF_amp_Vpp",
        "wavelength",
    ]

    for _params, grp_meas in measurement_data.groupby(groupby_cols):
        _params = cast(Iterable, _params)

        trace_df_list: list[pd.DataFrame] = split_df_into_traces(grp_meas)

        if isinstance(ps_length_cm, list):
            ps_length_cm_list = ps_length_cm
        else:
            ps_length_cm_list = [ps_length_cm] * len(trace_df_list)

        params_list = [MeasurementParams(*_params, ps_length_cm=_ps_length_cm) for _ps_length_cm in ps_length_cm_list]

        if len(ps_length_cm_list) != len(trace_df_list):
            # Raising an exception is a bit blunt here, but there might be no value added in trying to exit
            # more gracefully.
            message = f"There are {len(trace_df_list)} concatenated time traces but {len(ps_length_cm_list)} ps lengths"
            raise FitterException(message)

        if len(trace_df_list) == 1 or not fit_segments_simultaneously:
            for trace_df, params in zip(trace_df_list, params_list):
                fit_result = fit_ac_vpi(
                    yy=trace_df["v_out_V"].to_numpy(),
                    tt=trace_df["t_out_s"].to_numpy(),
                    freq_Hz=params.frequency_Hz,
                    config=fit_config,
                )
                fit_outputs.append(TimeDomainACVpiResult(fit_result, params))

                if isinstance(fit_result, SuccessfulFit):
                    fig, title = plot_acvpi_fit(fit_result, params, trace_df, title_postfix)
                    supplementary_figs[title] = fig
                else:
                    assert isinstance(fit_result, (FailedFit, Error))
                    fig, title = plot_failed_fit(params, title_postfix)
                    supplementary_figs[title] = fig
        else:
            v_out_V_list = [_df.v_out_V.to_numpy() for _df in trace_df_list]
            t_out_s_list = [_df.t_out_s.to_numpy() for _df in trace_df_list]

            # Fit the data and plot the results
            fit_results = fit_ac_vpi_multi(v_out_V_list, t_out_s_list, params_list[0].frequency_Hz, config=fit_config)
            if isinstance(fit_results, Error):
                fit_outputs.extend([TimeDomainACVpiResult(fit_results, params) for params in params_list])
            else:
                assert len(fit_results) == len(params_list)
                fit_outputs.extend([TimeDomainACVpiResult(fit_result, params) for (fit_result, params) in zip(fit_results, params_list)])
                fig, title = plot_acvpi_fit(cast(list[SuccessfulFit], fit_results), params_list, trace_df_list, title_postfix)
                supplementary_figs[title] = fig

    combined_df = pd.DataFrame(data=[_output.to_dict() for _output in fit_outputs])

    if len(combined_df) and "vpi_V" in combined_df.columns:
        summary_plot = plot_acvpi_agg(combined_df, title_postfix)
    else:
        summary_plot = plot_acvpi_agg_failed(title_postfix)

    combined_df_with_nans = combined_df.reindex(columns=OUTPUT_COLS + META_COLS)
    return combined_df_with_nans, summary_plot, supplementary_figs


FIGSIZE_WIDE = (8, 5)
FIGSIZE_NORMAL = (7, 5)
DPI = 100


def plot_acvpi_agg_failed(title_postfix: str) -> matplotlib.figure.Figure:
    fig = plt.figure(figsize=FIGSIZE_NORMAL, dpi=DPI)
    ax = plt.gca()

    plt.title(f"Fit failed\n{title_postfix}")

    ax.text(
        0.025,
        0.95,
        "Fit failed",
        transform=ax.transAxes,
        fontsize=12,
        verticalalignment="top",
        color="w",
        bbox=dict(boxstyle="round", facecolor="r", alpha=1),
    )

    plt.close()

    return fig


def plot_acvpi_agg(output: pd.DataFrame, title_postfix: str) -> matplotlib.figure.Figure:
    """
    Make the summary plot, combining all the AC Vpi data as a scatter of all points.
    """
    assert len(output) > 0 and "vpi_V" in output.columns, "Call plot_acvpi_agg_failed instead"

    # Determine which variable varies the most to use as the x-axis
    abscissae = [
        "rf_amp_Vpp",
        "frequency_Hz",
        "bias_voltage_V",
        "poling_duration_s",
        "wavelength_um",
        "ps_length_cm",
    ]
    abscissa = abscissae[np.argmax([output[col].nunique() for col in abscissae])]  # type: ignore
    # Identify other varying parameters for the title
    non_abscissae = [a for a in abscissae if a != abscissa]
    non_abscissae_agg = [a for a in non_abscissae if output[a].nunique() > 1]

    # Choose Vpi or Vpi-L
    if "vpil_Vcm" in output.columns:
        assert not any(output["vpil_Vcm"].isna()), "Found NaNs in Vpi-L"
        vpi_name = "Vpi-L"
        vpi_unit = "V-cm"
        y_vals = output["vpil_Vcm"]
    else:
        vpi_name = "Vpi"
        vpi_unit = "V"
        y_vals = output["vpi_V"]

    # X-axis values for all measurements
    x_vals = output[abscissa]

    # ==== Plot all points ====
    fig = plt.figure(figsize=FIGSIZE_NORMAL, dpi=DPI)
    plt.scatter(x_vals, y_vals)
    plt.grid(which="both")
    plt.xlabel(abscissa)
    plt.ylabel(f"{vpi_name} ({vpi_unit})")
    if non_abscissae_agg:
        plt.title(f"Combined {vpi_name}\nScatter over {', '.join(non_abscissae_agg)}\n{title_postfix}")
    else:
        plt.title(f"{vpi_name}\n{title_postfix}")

    # Alert if some fits failed (single-trace Vpi only)
    if "vpi_V" in output.columns:
        num_nans = output["vpi_V"].isna().sum()
        if num_nans > 0:
            ax = plt.gca()
            ax.text(
                0.025,
                0.95,
                f"{num_nans} fits failed",
                transform=ax.transAxes,
                fontsize=12,
                verticalalignment="top",
                color="w",
                bbox=dict(boxstyle="round", facecolor="r", alpha=1),
            )

    plt.tight_layout()
    plt.close()

    return fig


def plot_acvpi_fit(
    fit_result_list: SuccessfulFit | list[SuccessfulFit],
    params: MeasurementParams | list[MeasurementParams],
    trace_df: pd.DataFrame | list[pd.DataFrame],
    title_postfix: str,
) -> tuple[matplotlib.figure.Figure, str]:
    if isinstance(fit_result_list, SuccessfulFit):
        fit_result_list = [fit_result_list]
    fit_result_list = cast(list[SuccessfulFit], fit_result_list)

    if isinstance(params, list):
        params_list = params
    else:
        params_list = [params]

    if isinstance(trace_df, list):
        trace_df_list = trace_df
    else:
        trace_df_list = [trace_df]

    title = (
        f"Freq: {params_list[0].frequency_Hz * 1e-6: .2f} MHz, "
        f"V bias: {params_list[0].bias_voltage_V} V, "
        f"Vpp: {params_list[0].rf_amp_Vpp} V"
    )
    if params_list[0].ps_length_cm is not None and len(params_list) == 1:
        title += f", PS length: {params_list[0].ps_length_cm: .2f} cm"

    fig = plt.figure(figsize=FIGSIZE_WIDE, dpi=DPI)
    ax = plt.gca()

    textcolor = "k"
    boxcolor = "w"

    box_texts: list[str] = []
    for idx, (fit_result, params, df) in enumerate(zip(fit_result_list, params_list, trace_df_list)):
        # --- words and things

        if (fit_result.has_error_bar and fit_result.vpi_rel_error() > 0.25) or fit_result.r_squared < 0.8:
            textcolor = "w"
            boxcolor = "r"

        if params.ps_length_cm is not None:
            vpi_name = "Vpi-L"
            vpi_unit = "V-cm"
            vpi_possibly_l = fit_result.vpil_Vcm(params.rf_amp_Vpp, params.ps_length_cm)

            if fit_result.has_error_bar:
                vpi_possibly_l_err = fit_result.vpil_error_Vcm(params.rf_amp_Vpp, params.ps_length_cm)
            else:
                vpi_possibly_l_err = float("nan")
        else:
            vpi_name = "Vpi"
            vpi_unit = "V"
            vpi_possibly_l = fit_result.vpi_V(params.rf_amp_Vpp)

            if fit_result.has_error_bar:
                vpi_possibly_l_err = fit_result.vpi_error_V(params.rf_amp_Vpp)
            else:
                vpi_possibly_l_err = float("nan")

        # --- actual plot

        tt = df["t_out_s"]
        yy = df["v_out_V"]

        t_rad = tt * 2 * np.pi * params.frequency_Hz
        y_fit = mzi_model(t_rad, *fit_result.p_opt)

        label_str = f"{vpi_name} = {vpi_possibly_l:0.3f} "
        if fit_result.has_error_bar:
            label_str += f"± {vpi_possibly_l_err:0.3f} "
        label_str += f"{vpi_unit}"
        if params.ps_length_cm is not None:
            label_str += f"\nL = {params.ps_length_cm: 0.3f} cm"

        plt.plot(tt * 1e6, yy, f"C{idx % 10}.", markersize=1)
        plt.plot(tt * 1e6, y_fit, f"C{idx % 10}", label=label_str)

    if len(fit_result_list) == 1:
        r2_txt = f"R-squared = {np.min([fit_result.r_squared for fit_result in fit_result_list]):0.2f}"
    else:
        r2_txt = f"Min R-squared = {np.min([fit_result.r_squared for fit_result in fit_result_list]):0.2f}"
    box_texts.append(r2_txt)

    # place a text box in upper left in axes coords
    ax.text(
        0.025,
        0.95,
        "\n".join(box_texts),
        transform=ax.transAxes,
        fontsize=12,
        verticalalignment="top",
        color=textcolor,
        bbox=dict(boxstyle="round", facecolor=boxcolor, alpha=1),
    )

    plt.legend(loc="upper left", bbox_to_anchor=(1, 1))
    plt.xlabel("Time (µs)")
    plt.ylabel("V out (V)")
    plt.title(f"Time-Domain AC Vpi fit\n{title}\n{title_postfix}")
    plt.close()

    return fig, title


def plot_failed_fit(params: MeasurementParams, title_postfix: str) -> tuple[matplotlib.figure.Figure, str]:
    fig = plt.figure(figsize=FIGSIZE_NORMAL, dpi=DPI)
    ax = plt.gca()

    title = f"Freq: {params.frequency_Hz * 1e-6: .2f} MHz, V bias: {params.bias_voltage_V} V, Vpp: {params.rf_amp_Vpp} V"
    plt.title(f"Time-Domain AC Vpi fit\n{title}\n{title_postfix}")

    ax.text(
        0.025,
        0.95,
        "Fit failed",
        transform=ax.transAxes,
        fontsize=12,
        verticalalignment="top",
        color="w",
        bbox=dict(boxstyle="round", facecolor="r", alpha=1),
    )

    plt.close()

    return fig, title


@dataclasses.dataclass
class DataFrameMaker:
    """
    Simulates AC Vpi measurement data in a Maskhub dataframe format, for testing.

    Example:

        # Concatenate two measurements with different bias_voltage_V

        t_out_s = np.linspace(0, 1 / 100_000, 1000, endpoint=False)
        dfm = DataFrameMaker(1560e-9, 1.0, 40.0, 10.0, 100_000, 2.0)
        dfm.append(t_out_s, 0.5, 0.25, 0.0, 1.0, 0.0, 0.1)
        dfm.bias_voltage_V = 20.0
        dfm.append(t_out_s, 0.25, 0.5, 0.0, 1.0, 0.0, 0.1)

        df = dfm.dataframe()
    """

    params: MeasurementParams
    data_list: list[dict[str, float | np.ndarray | None]] = dataclasses.field(default_factory=list)

    def make_timestamps(self, num_points: int, num_periods: int = 1) -> np.ndarray:
        period_s = 1.0 / self.params.frequency_Hz
        total_duration_s = num_periods * period_s
        t_out_s = np.linspace(0, total_duration_s, num_points, endpoint=False)
        return t_out_s

    def append_trace(
        self,
        num_points: int,
        num_periods: int,
        mu: float,
        nu: float,
        phi: float,
        ampl: float,
        bias: float,
        std: float | None = None,
    ):
        """
        Append AC Vpi trace using internal fitter parameters (mu, nu, phi, ampl, bias).
        """
        t_out_s = self.make_timestamps(num_points, num_periods)
        t_rad = 2 * np.pi * t_out_s * self.params.frequency_Hz

        v_out_V = mzi_model(t_rad, mu, nu, phi, ampl, bias, std)

        self.data_list.append(
            {
                "wavelength": self.params.wavelength_um * 1e-6,
                "t_out_s": t_out_s,
                "v_out_V": v_out_V,
                "bias_voltage_V": self.params.bias_voltage_V,
                "t_poling_s": self.params.poling_duration_s,
                "RF_freq_Hz": self.params.frequency_Hz,
                "RF_amp_Vpp": self.params.rf_amp_Vpp,
                "ps_length_cm": self.params.ps_length_cm,
            }
        )

    def append_from_vpi_l(
        self,
        num_points: int,
        num_periods: int,
        v0_V: float,
        vpil_Vcm: float,
        phi: float,
        ampl: float,
        bias: float,
        std: float | None = None,
    ):
        """
        Append AC Vpi trace for a given bias voltage v0_V and Vpi-L.
        Requires params.ps_length_cm to not be None.

        v_out_V(t) = ampl * cos^2 [ 0.5 * pi * ( nu*cos(t+phi) + mu )] + bias.

        Conversion to internal parameters:
            mu = v0_V / Vpi
            nu = 0.5*Vpp / Vpi
            Vpi = Vpil / ps_length_cm
        """
        assert self.params.ps_length_cm is not None, "ps_length_cm must be set"
        Vpp = self.params.rf_amp_Vpp
        vpi_V = vpil_Vcm / self.params.ps_length_cm
        mu = v0_V / vpi_V
        nu = Vpp * self.params.ps_length_cm / (2 * vpil_Vcm)
        self.append_trace(num_points, num_periods, mu, nu, phi, ampl, bias, std)

    def append_from_vpi(
        self,
        num_points: int,
        num_periods: int,
        v0_V: float,
        vpi_V: float,
        phi: float,
        ampl: float,
        bias: float,
        std: float | None = None,
    ):
        """
        Append a trace using Vpi.
        Calculates mu and nu based on v0_V and Vpi.
        mu = 0.5 * Vpp / v0_V
        nu = Vpp / (2 * vpi_V)
        """
        Vpp = self.params.rf_amp_Vpp
        mu = v0_V / vpi_V
        nu = Vpp / (2 * vpi_V)
        self.append_trace(num_points, num_periods, mu, nu, phi, ampl, bias, std)

    def dataframe(self) -> pd.DataFrame:
        return pd.concat(pd.DataFrame(data) for data in self.data_list)
