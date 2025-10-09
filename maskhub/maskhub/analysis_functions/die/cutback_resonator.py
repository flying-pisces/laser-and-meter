# IMPORT NECESSARY MODULES FOR LOCAL
from maskhub.analysis_functions.die.utils import die_data_and_models, die_meta
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
    C_MPS
)
from maskhub.analysis_functions.utils.xarray import (
    total_power,
    smoothen,
    polyfit,
    select_wavelength,
)
from maskhub.analysis_functions.utils.xarray_plotting import (
    plot_spectrum,
)
from maskhub.analysis_functions.utils.queries import die_title
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput

import xarray as xr
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import find_peaks, peak_widths
from scipy.interpolate import interp1d


def get_loss(
    power: xr.DataArray,
    num_samples: int = 21,
    confidence_interval_percentage: float = 90.0,
    loss_unit_mdb: bool = True,
):
    """Copy-pasted from loss.py"""
    factor = 1000 if loss_unit_mdb else 1
    loss_unit = "mdB" if loss_unit_mdb else "dB"

    linfit = polyfit(
        power * factor, degree=1, confidence_interval=confidence_interval_percentage / 100,
    )

    loss_cutback = xr.Dataset(
        {
            "loss": -linfit["coeffs"].sel(degree=1),
            "intercept": linfit["coeffs"].sel(degree=0) / factor,
            "coeff_sigma": linfit["coeff_sigma"],
            "conf_interval": linfit["coeff_conf_interval"],
            "r2": linfit["r2"],
            "rmse": linfit["rmse"]
        }
    )

    wavelengths = loss_cutback["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )
    loss_title = f"Loss ({loss_unit} / {power.dims[-2]})"

    return loss_cutback, linfit['coeffs'] / factor, loss_title


def _select_cutback(loss_cutback: xr.Dataset, name: str, wavelength: float):
    """Copy-pasted from loss.py"""
    return {
        f"{name}_value": select_wavelength(loss_cutback["loss"], wavelength),
        f"{name}_wavelength_nm": wavelength,
        f"{name}_1sigma": select_wavelength(loss_cutback["coeff_sigma"], wavelength)[0],
        f"{name}_conf_interval": select_wavelength(
            loss_cutback["conf_interval"], wavelength
        )[0],
        f"{name}_r2": select_wavelength(loss_cutback["r2"], wavelength),
    }


def _get_baseline_and_peaks(
        data: xr.Dataset,
        peak_prominence: float = 5.0,
        rel_height: float = 0.5,
        distance_nm: float = 1.0,
        factor: float = 3.0,
        smooth_window: float = 0.04,
        smooth_polyfit_degree: int = 4,
):
    """
    Args:
        data:                   loss cutback result of (smoothed) data
        noiseQuantile:          quantile to determine noise floor
        smooth_window:          window size for smoothening
        smooth_polyfit_degree:  degree of polynomial fit for smoothening

    Returns:
        baseline: xr.DataArray  baseline of the data
    """
    x = data["wavelength_nm"]
    dx = np.diff(x.data).mean()
    distance = int(distance_nm / dx)

    _loss = data["loss"]

    ips, _ = find_peaks(_loss, prominence=peak_prominence, distance=distance)
    widths, _, _, _ = peak_widths(_loss, ips, rel_height=rel_height)

    _lips = ips - factor * widths
    _rips = ips + factor * widths

    mask = np.array([True] * len(x))
    for lip, rip in zip(_lips, _rips):
        mask = mask & [False if ix >= lip and ix <= rip else True for ix in range(len(x))]

    lips = np.clip(_lips, 0, len(x)-1).astype(int)
    rips = np.clip(_rips, 0, len(x)-1).astype(int)

    masked_data = _loss.sel(wavelength_nm=mask)
    masked_ci = data["conf_interval"].sel(wavelength_nm=mask)

    baseline = smoothen(masked_data.interp(wavelength_nm=x),
                        smooth_window=smooth_window*np.ptp(x.data),
                        polyfit_degree=smooth_polyfit_degree,
                        )
    conf_interval = smoothen(masked_ci[0].interp(wavelength_nm=x),
                             smooth_window=smooth_window*np.ptp(x.data),
                             polyfit_degree=smooth_polyfit_degree,
                             )

    return baseline, conf_interval, ips, lips, rips


def cutback_resonator(
        die_id: int,
        run_id: int = None,
        device_ids: list = None,
        device_group_id: str = None,
        mask_name: str = None,
        variable: str = "n_elements",
        nan_threshold_dbm: float = -190,
        noise_floor_dbm: float = -70,
        average_input_port: bool = True,
        smooth_polyfit_degree: int = 3,
        loss_unit_mdb: bool = True,
        loss_polyfit_degree: int = 3,
        polyfit_window: list = None,
        confidence_interval_percentage: float = 90.0,
        peak_prominence: float = 5.0,
        fsr_min_nm: float = 5.0,
        ng: float = 2.0,
):
    """
        Cutback analysis on resonator arrays.

        Parameters:
            die_id: Die ID
            run_id: Run ID
            device_ids: List of device IDs
            device_group_id: Device group ID
            mask_name: Mask name
            variable: Variable to be analyzed (defaults to "n_elements")
            nan_threshold_dbm: Returns NaN if the power is below this threshold
            noise_floor_dbm: Noise floor in dBm
            average_input_port: If True, average measured power over input ports
            smooth_polyfit_degree: Degree of polynomial fit for smoothening (Sav-Gol filter)
            loss_unit_mdb: If True, loss is in mdB, otherwise in dB
            loss_polyfit_degree: Degree of polynomial fit for baseline loss cutback
            polyfit_window: Wavelength range for polynomial fit
            confidence_interval_percentage: Confidence interval percentage
            peak_prominence: Minimum prominence of peaks for peak detection and removal
            fsr_min_nm: Minimum FSR in nm for peak detection and removal
            ng: Group index (defaults to 2.0)

        Returns:
            Baseline cutback results and the polynomial fit parameters
            Resonant loss in the resonators
            Intrinsic Q-factors of the resonances
            The :code:'output' field is formatted as follows:
            ::
                {
                    'optimal_value': float,         # optimal loss value
                    'optimal_wavelength_nm': float, # wavelength at the optimal loss,
                    'optimal_1sigma': float,        # 1-sigma at the optimal wavelength,
                    'optimal_conf_interval': float, # confidence interval at the optimal wavelength,
                    'optimal_r2': float,            # r^2 value at the optimal wavelength,
                    'signal_value': float,          # signal loss value
                    'signal_wavelength_nm': float,  # wavelength at the signal loss
                    'signal_1sigma': float,         # 1-sigma at the signal wavelength
                    'signal_conf_interval': float,  # confidence interval at the signal wavelength
                    'signal_r2': float,             # r^2 value at the signal wavelength
                    'herald_value': float,          # herald loss value
                    'herald_wavelength_nm': float,  # wavelength at the herald loss
                    'herald_1sigma': float,         # 1-sigma at the herald wavelength
                    'herald_conf_interval': float,  # confidence interval at the herald wavelength
                    'herald_r2': float,             # r^2 value at the herald wavelength
                    'pump_value': float,            # pump loss value
                    'pump_wavelength_nm': float,    # wavelength at the pump loss
                    'pump_1sigma': float,           # 1-sigma at the pump wavelength
                    'pump_conf_interval': float,    # confidence interval at the pump wavelength
                    'pump_r2': float,               # r^2 value at the pump wavelength
                    'gc_peak_value': float,         # grating coupler peak loss value
                    'gc_peak_wavelength_nm': float, # wavelength at the grating coupler peak loss
                    'gc_peak_1sigma': float,        # 1-sigma at the grating coupler peak wavelength
                    'gc_peak_conf_interval': float, # confidence interval at the grating coupler peak wavelength
                    'gc_peak_r2': float,            # r^2 value at the grating coupler peak wavelength
                    'loss_mean': float,             # mean loss value
                    'rmse_mean': float,             # mean RMSE value
                    'r2_mean': float,               # mean r^2 value
                    '1sigma_mean': float,           # mean 1-sigma value
                    'polyfit_coeffs': list[float],  # polynomial fit coefficients
                    'run_id': int,                  # run ID
                    'input': list[int],             # input port(s)
                    'output': list[int]             # output port(s)
                }

        Owner:
            Jagang Park (jpark@psiquantum.com)
    """

    # import data
    dataset, die, good_measurements, good_measurement_devices = die_data_and_models(
            die_id, device_ids, device_group_id, mask_name, run_id, variable
        )
    dataarray = dataset["optical_power_dBm"]
    dataarray = dataarray.where(dataarray > nan_threshold_dbm).interpolate_na("wavelength_nm")

    # sum over outputs, average over inputs, if not specified
    power = total_power(dataarray,
                        noise_floor_dbm,
                        input_port=None if average_input_port else dataset.input,
                        )
    power_sm = smoothen(power,
                        smooth_window=0.005*np.ptp(power["wavelength_nm"].data),
                        polyfit_degree=smooth_polyfit_degree,
                        )

    # BASELINE ANALYSIS
    # cutback on measured data
    cutback, _, loss_title = get_loss(
        power,
        confidence_interval_percentage=confidence_interval_percentage,
        loss_unit_mdb=loss_unit_mdb,
    )
    cutback_sm, _, _ = get_loss(
        power_sm,
        confidence_interval_percentage=confidence_interval_percentage,
        loss_unit_mdb=loss_unit_mdb,
    )

    loss = cutback["loss"]
    loss_sm = cutback_sm["loss"]

    baseline, conf_interval, ips, lips, rips = _get_baseline_and_peaks(
        cutback_sm,
        peak_prominence=peak_prominence,
        distance_nm=fsr_min_nm,
        factor=4,
    )

    if polyfit_window is None:
        polyfit_window = [power["wavelength_nm"][0], power["wavelength_nm"][-1]]
    wl1, wl2 = polyfit_window
    ppoly = baseline.sel(
        wavelength_nm=slice(wl1, wl2)
        ).polyfit(dim="wavelength_nm", deg=loss_polyfit_degree).polyfit_coefficients
    loss_polyfit = xr.polyval(baseline["wavelength_nm"].sel(wavelength_nm=slice(wl1, wl2)), ppoly).T

    # PEAK ANALYSIS
    x = loss["wavelength_nm"]

    loss_eff = []
    for lip, rip in zip(lips, rips):
        xi = x[lip:rip]
        yi = loss[lip:rip] - baseline[lip:rip]
        yi = yi.assign_coords({"frequency_Hz": C_MPS / xi * 1e9}).sortby("frequency_Hz")
        loss_eff.append(yi.integrate("frequency_Hz") * ng / C_MPS / 1e3)  # effective propagation loss in dB/m

    Qfactor = 2 * np.pi / (x[ips] * 1e-9) * 2 * np.pi * 30e-6 / (1 - 10 ** (-np.array(loss_eff) * 2 * np.pi * 30e-6 / 10))
    interpolator = interp1d(x[ips], Qfactor, kind='linear', fill_value='extrapolate')
    q_at_signal_wavelength = float(interpolator(SIGNAL_WAVELENGTH_NM))

    # PLOT RESULTS
    run_id = good_measurements[0].run_id
    gc_peak_idx = power_sm[..., 0, :].argmax("wavelength_nm")
    gc_peak_wavelength = power_sm["wavelength_nm"][gc_peak_idx].data.tolist()

    optimal_wavelength = loss_polyfit["wavelength_nm"][
        loss_polyfit.argmin("wavelength_nm")
    ].data.tolist()

    name_to_wavelength = {
        "optimal": optimal_wavelength,
        "signal": SIGNAL_WAVELENGTH_NM,
        "herald": HERALD_WAVELENGTH_NM,
        "pump": PUMP_WAVELENGTH_NM,
        "gc_peak": gc_peak_wavelength,
    }
    output = {}
    for name, wvl in name_to_wavelength.items():
        output.update(_select_cutback(cutback, name, wvl))

    fig_baseline = plot_spectrum(
        raw=baseline.rename(loss_title),
        processed=loss_polyfit.rename(baseline.name),
        plot_title=die_title(
            "Loss (excluding peaks)",
            die, good_measurement_devices, device_group_id, run_id
        ),
        confidence_interval=(
            baseline + conf_interval,
            baseline - conf_interval,
        ),
        conf_percentage=confidence_interval_percentage,
        figsize=(10, 6),
        markers={
            "signal": (SIGNAL_WAVELENGTH_NM, select_wavelength(loss_polyfit, SIGNAL_WAVELENGTH_NM)),
            "herald": (HERALD_WAVELENGTH_NM, select_wavelength(loss_polyfit, HERALD_WAVELENGTH_NM)),
        }
    )
    fig_peak = _plot_resonant_loss(
        x_peaks=x[ips],
        loss_eff=loss_eff,
        plot_title=die_title(
            "Loss (peaks)",
            die, good_measurement_devices, device_group_id, run_id
        ),
        raw=loss,
        baseline=baseline,
        lips=lips,
        rips=rips,
        figsize=(10, 6),
    )
    fig_cutback_raw = _plot_cutback_raw(
        raw=loss,
        smoothed=loss_sm,
        baseline=baseline,
        lips=lips,
        rips=rips,
        polyfit=loss_polyfit,
        plot_title=die_title(
            "Raw cutback result",
            die, good_measurement_devices, device_group_id, run_id
            ),
        figsize=(10, 6),
    )
    fig_qfactor, axs = plt.subplots(figsize=(10, 6))
    axs.plot(x[ips], Qfactor / 1e6, 'o', color='k', alpha=0.75)
    axs.set_title(die_title(
        "Q-factor",
        die, good_measurement_devices, device_group_id, run_id
    ))
    axs.set_xlabel("Wavelength_nm")
    axs.set_ylabel("Q-factor / Million")
    plt.close()

    fig_baseline.tight_layout()
    fig_peak.tight_layout()
    fig_cutback_raw.tight_layout()
    fig_qfactor.tight_layout()

    return AnalysisFunctionOutput(
        output={
            **output,
            "Q_factor_at_signal_wavelength": q_at_signal_wavelength,
            "loss_mean": cutback['loss'].mean().data.tolist(),
            "rmse_mean": cutback["rmse"].mean().data.tolist(),
            "r2_mean": cutback["r2"].mean().data.tolist(),
            "1sigma_mean": cutback["coeff_sigma"].mean().data.tolist(),
            "polyfit_coeffs": ppoly.data.tolist(),
            "run_id": run_id,
            "input": dataset.input.data.tolist(),
            "output": dataset.output.data.tolist(),
        },
        meta={
            **die_meta(die),
            "measurement_ids": [measurement.id for measurement in good_measurements],
        },
        summary_plot=matplotlib_fig_to_png(fig_baseline),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(
            {
                "cutback_raw": fig_cutback_raw,
                "resonant_loss": fig_peak,
                "q_factor": fig_qfactor,
            }
        ),
        die_id=die.id,
    )


def _plot_resonant_loss(
        x_peaks: xr.DataArray,
        loss_eff: list[xr.DataArray],
        plot_title: str,
        raw: xr.DataArray = None,
        baseline: xr.DataArray = None,
        lips: np.ndarray = None,
        rips: np.ndarray = None,
        fig: plt.Figure = None,
        figsize: tuple[float, float] = (6.4, 4.8),
):
    if fig is not None:
        ax_t = fig.get_axes()[0]
        ax_b = fig.get_axes()[-1]
    else:
        fig, axs = plt.subplots(2, 1, sharex=True, figsize=figsize)
        ax_t = axs[0]
        ax_b = axs[-1]

    if raw is not None:
        i = 0
        for lip, rip in zip(lips, rips):
            ax_b.fill_between(raw["wavelength_nm"][lip:rip],
                              raw[lip:rip] - baseline[lip:rip],
                              color=f'C{i}', alpha=0.25)
            ax_b.plot(raw["wavelength_nm"][lip:rip], raw[lip:rip] - baseline[lip:rip],
                      color=f'C{i}', alpha=0.75, label="Loss (cutback - baseline)" if lip == lips[0] else None)
            i += 1
        ax_b.set_ylabel("Loss (mdB / element)")
        ax_b.legend()
        ax_b.grid()

    ax_t.plot(x_peaks, loss_eff, 'o', color='k', alpha=0.75, label="Effective propagation loss")
    ax_t.set_title(plot_title)
    ax_t.set_xlabel("Wavelength_nm")
    ax_t.set_ylabel("Effective propagation loss (dB/m)")
    ax_t.grid()
    ax_t.legend()
    plt.close()

    return fig


def _plot_cutback_raw(
        raw: xr.DataArray,
        smoothed: xr.DataArray = None,
        baseline: xr.DataArray = None,
        lips: np.ndarray = None,
        rips: np.ndarray = None,
        polyfit: xr.DataArray = None,
        plot_title: str = "Raw cutback result",
        figsize: tuple[float, float] = (6.4, 4.8),
):
    fig, ax = plt.subplots(figsize=figsize)

    ax.plot(raw["wavelength_nm"], raw, label="raw", color='k', alpha=0.35, zorder=1)
    if smoothed is not None:
        ax.plot(smoothed["wavelength_nm"], smoothed, label="smoothed", color='k', alpha=0.75, zorder=2)
    if baseline is not None:
        ax.plot(baseline["wavelength_nm"], baseline, label="baseline", color="C1", zorder=3)
    if lips is not None and rips is not None:
        ymin, ymax = ax.get_ylim()
        for lip, rip in zip(lips, rips):
            ax.fill_betweenx([ymin, ymax], raw["wavelength_nm"][lip], raw["wavelength_nm"][rip],
                             color='C1', alpha=0.15, zorder=0)
    if polyfit is not None:
        ax.plot(polyfit["wavelength_nm"], polyfit, label="Polyfit", color="g", zorder=4)
    ax.set_title(plot_title)
    ax.set_xlabel("Wavelength_nm")
    ax.set_ylabel("Loss (mdB / element)")
    ax.legend()
    ax.grid()
    plt.close()

    return fig
