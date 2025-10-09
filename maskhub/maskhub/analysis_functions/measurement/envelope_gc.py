import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.interpolate import interp1d

from flask import current_app
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub import models
from scipy.fft import fft, fftfreq
from maskhub.analysis_functions.utils.peak import remove_gc_envelope_dB


def _smoothen(x, y, window_m=None, window_pts=None):
    yi = y

    if (not window_pts) and (not window_m):
        current_app.logger.warning(
            "Either window_pts or window_m must be specified... ignoring smoothing."
        )
    else:
        if window_pts and window_m:
            current_app.logger.warning(
                "`window_m` will be ignored since `window_pts` has been specified"
            )
        if not window_pts:
            window_pts = int(window_m / abs(np.mean(np.diff(x))))
        if window_pts <= 1:
            current_app.logger.warning(
                "window_m must be such that window_pts > 1... ignoring smoothing"
            )
        else:
            ys = pd.Series(y).rolling(window=window_pts).mean().to_numpy()
            ys = ys[window_pts - 1 :]

            if -int(window_pts / 2) + 1 == 0:
                xs = x[int(window_pts / 2) :]
            else:
                xs = x[int(window_pts / 2) : -int(window_pts / 2) + 1]

            xs = xs[:-1] if window_pts % 2 != 0 else xs

            # interpolation to put values at missing ends removed points
            interpfunc = interp1d(xs, ys, kind="linear", fill_value="extrapolate")
            yi = interpfunc(x)

    return yi


def get_wlg_and_power(spectrum, smooth_window_m):
    wavelength_m = spectrum["wavelength_m"].to_numpy()
    power_dB = spectrum["optical_power_dBm"].to_numpy()

    ys = power_dB
    if smooth_window_m:
        ys = _smoothen(wavelength_m, power_dB, smooth_window_m)

    return wavelength_m, power_dB, ys


def _polynomial_fit(x, y, fit_order, x_unit=1):
    fit = []
    if not isinstance(x, np.ndarray):
        x = np.asarray(x)
    if not isinstance(y, np.ndarray):
        y = np.asarray(y)
    x = x.astype("float64")
    y = y.astype("float64")

    # fit coefficients
    try:
        fit.append(np.polyfit(np.asarray(x) * x_unit, y, fit_order, full=False))

        # goodness-of-fit parameters
        fit.append(_fit_gof(y, np.polyval(fit[0], np.asarray(x) * x_unit)))

    except np.linalg.LinAlgError:
        current_app.logger.warning(
            f"np.polyfit did not converge.\nfit_order={fit_order}\nx={x}\ny={y}"
        )
        fit = [None, None]

    return fit


def _get_nearest_value(array, value):
    array = np.asarray(array)
    array = array[~np.isnan(array)]
    if not len(array):
        idx = 0
        value = np.nan
    else:
        idx = (abs(array - value)).argmin()
        value = array[idx]

    return idx, value


def _fit_gof(y, yfit):
    residuals = y - yfit

    rss = np.sum(residuals**2)

    ss_tot = np.sum((y - np.mean(y)) ** 2)
    r_squared = 1 - (rss / ss_tot)

    rmse = np.sqrt(rss / len(y))

    return r_squared, rss, rmse


def _gc_peak(wavelength_m, power_dB, peak_fit_window_m=20e-9, fit_order=2):
    # Envelope maximum (peak)
    peak_fit_window_pts = int(peak_fit_window_m / np.mean(np.diff(wavelength_m)))

    # Reduce data range
    idmax = power_dB.argmax()

    id0 = 0
    if idmax - peak_fit_window_pts > 0:
        id0 = idmax - peak_fit_window_pts

    idf = power_dB.size - 1
    if idmax + peak_fit_window_pts < power_dB.size - 1:
        idf = idmax + peak_fit_window_pts

    xf = wavelength_m[id0:idf]
    yf = power_dB[id0:idf]

    # Fit polynomial
    env_fit = _polynomial_fit(xf, yf, fit_order=fit_order)
    env_fit_coeff, _, _ = env_fit[0], env_fit[1][0], env_fit[1][1]

    # find maximum
    ymax = np.polyval(env_fit_coeff, xf).max()
    xmax = xf[np.polyval(env_fit_coeff, xf).argmax()]

    return xmax, ymax, env_fit_coeff


def _gc_bandwidth(wavelength_m, power_dB, xmax, ymax, bandwidth_dB=3):
    in_out_bandwidth_dB = bandwidth_dB

    # y value at xdB_bdw
    yb = ymax - in_out_bandwidth_dB

    # peak index
    p_idx = np.where(np.asarray(wavelength_m) == xmax)[0][0]

    # left from peak
    yleft = power_dB[:p_idx]
    idx, y_bdw1 = _get_nearest_value(yleft, yb)
    x_bdw1 = wavelength_m[idx]

    # right from peak
    yright = power_dB[p_idx:]
    idx, y_bdw2 = _get_nearest_value(yright, yb)
    x_bdw2 = wavelength_m[idx + p_idx]

    # bandwidth
    bdw = x_bdw2 - x_bdw1

    return bdw


def _gc_foms(
    wavelength_m, power_dB, peak_fit_window_m=20e-9, bandwidth_dB=3, fit_order=2
):
    # Envelope maximum (peak)
    xmax, ymax, poly_coeff = _gc_peak(
        wavelength_m, power_dB, peak_fit_window_m=peak_fit_window_m, fit_order=fit_order
    )

    # Bandwidth
    bdw = np.nan
    if not ((xmax == wavelength_m[0]) or (xmax == wavelength_m[-1])):
        bdw = _gc_bandwidth(
            wavelength_m, power_dB, xmax, ymax, bandwidth_dB=bandwidth_dB
        )

    return xmax, ymax, bdw, poly_coeff


def _gc_fft(wavelength_m, power_dB):
    power_dB_nogc = remove_gc_envelope_dB(power_dB)
    yf0 = fft(power_dB_nogc)
    N = len(wavelength_m)
    T = wavelength_m[1] - wavelength_m[0]
    xf = fftfreq(N, T)[: N // 2]
    yf = 2.0 / N * np.abs(yf0[0 : N // 2])
    xfr = xf[xf > 0.3e9]
    yfr = yf[xf > 0.3e9]
    return xfr, yfr


class _MinimumPowerNoiseThresholdError(Exception):
    pass


def envelope_gc(
    measurement_id: int,
    fit_order: int = 2,
    bandwidth_dB: int = 3,
    peak_fit_window_m: float = 20e-9,
    noise_floor_dBm: int = -60,
):
    """Envelope grating coupler (GC). This function has an associated analysis view (analysis_envelope_gc).

    Args:
        measurement_id: Measurement ID.
        fit_order: Polynomial fit order. Defaults to 2.
        bandwidth_dB: Bandwidth definition based on dB relative to peak height. Defaults to 3.
        peak_fit_window_m: Peak fit window in m. Defaults to 20e-9.
        noise_floor_dBm: Noise floor in dBm to threshold including optical IO GC curves. Defaults to -60.

    Returns:
        The Analysis output for envelope GC.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
            }

        :code:`output`: ::

            {
                'optical_in': list[float]        # Optical input port list.
                'optical_out': list[float]       # Optical output port list.
                'max_wavelength_m': list[float]  # Max wavelength in m.
                'bandwidth_m': list[float]       # Bandwidth in m.
                'max_power_dbm': list[float]     # Max power in dbm
                'poly_coeff': list[float]        # Polyfit coeffs to represent behavior near peak.
            }

    Owner:
        Mehdi Jadidi (mjadidi@psiquantum.com)
    """
    measurement = models.Measurement.query.get(measurement_id)
    raw_df = measurement_to_dataframe(measurement)
    groups = raw_df.groupby(["optical_in", "optical_out"])

    foms = {
        "optical_in": [],
        "optical_out": [],
        "max_wavelength_m": [],
        "max_power_dbm": [],
        "bandwidth_m": [],
        "poly_coeffs": [],
    }
    fig1 = plt.figure(1, figsize=(6.4, 4.8))
    fig2 = plt.figure(2, figsize=(6.4, 4.8))
    colors = iter(plt.cm.jet(np.linspace(0, 1, len(groups))))

    for (optical_in, optical_out), group_df in groups:
        key_ = str((optical_in, optical_out))
        wavelength_m = group_df["wavelength_m"].values
        power_dB = group_df["optical_power_dBm"].values
        color = next(colors)
        plt.figure(1)
        plt.plot(wavelength_m, power_dB, label=key_, color=color)
        if np.mean(power_dB) > noise_floor_dBm:
            xmax, ymax, bdw, poly_coeff = _gc_foms(
                wavelength_m,
                power_dB,
                fit_order=fit_order,
                bandwidth_dB=bandwidth_dB,
                peak_fit_window_m=peak_fit_window_m,
            )
            foms["optical_in"].append(int(optical_in))
            foms["optical_out"].append(int(optical_out))
            foms["max_wavelength_m"].append(xmax)
            foms["max_power_dbm"].append(ymax)
            foms["bandwidth_m"].append(None if np.isnan(bdw) else bdw)
            foms["poly_coeffs"].append(poly_coeff.tolist())
            plt.scatter(
                xmax, ymax, label=f"({xmax:.4e}, {ymax:.2f})", marker="o", color=color
            )
            polyval_curve = np.polyval(poly_coeff, wavelength_m)

            plt.plot(wavelength_m, polyval_curve, linestyle="--", color=color)

            xf, yf = _gc_fft(wavelength_m, power_dB)
            plt.figure(2)
            plt.plot(xf, yf, label=key_)
            peak_ind = np.argmax(yf)
            plt.scatter(xf[peak_ind], yf[peak_ind])
            fp_period = 1 / xf[peak_ind]
            ng = 2  # very rough number for now
            L = np.median(wavelength_m) ** 2 / (2 * ng * fp_period)
            plt.text(xf[peak_ind], yf[peak_ind], f"Cavity L = {np.round(L*1e6,2)}um")
            #

    if not foms["optical_in"]:
        raise _MinimumPowerNoiseThresholdError(
            "No port combos were found that meet the min noise threshold."
        )

    # Customize plot
    plt.figure(1)
    plt.xlabel("Wavelength (m)")
    plt.ylabel("Power (dBm)")
    plt.legend()
    plt.title("GC Analysis")
    plt.close()

    plt.figure(2)
    plt.xlabel("fft freq(1/nm)")
    plt.ylabel("fft amplitude")
    plt.legend()
    plt.title("GC fft")
    plt.close()

    # calculate fft to estimate noise sources

    return AnalysisFunctionOutput(
        output=foms,
        summary_plot=matplotlib_fig_to_png(fig1),
        supplementary_plots=matplotlib_fig_dict_to_png_dict({"noise": fig2}),
        measurement_id=measurement_id,
    )
