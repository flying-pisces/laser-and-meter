import numpy as np
import pandas as pd
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from scipy.interpolate import interp1d


def noise_ratio_check(
    measurement: int,
    wavelength_sample_percentile: list[float],
    smooth_window_m: float = 2e-9,
    stdev_window_m: float = 5e-9,
    threshold_fail_percentage: float = 20,
    ratio_threshold: float = 1,
):
    """
    Checks if the signal to noise ratio is high enough and the stdev/mean at each window is reasonable.
    If its percentage is larger than ratio_threshold, then the window fails.
    If the number of the failed windows is greater than threshold_fail_percentage, then the heuristic fails.
    """
    raw_data = measurement_to_dataframe(measurement)

    raw_data["opt_in_out"] = (
        raw_data["optical_in"]
        .astype(str)
        .str.cat(raw_data["optical_out"].astype(str), sep=",")
    )

    success = {}
    meta = {}

    for opt_io in raw_data["opt_in_out"].unique():
        spectrum_single = raw_data[raw_data["opt_in_out"] == opt_io]
        wavelength_m, power_dB_raw, power_dB_smooth = _smooth_spectra(
            spectrum_single, smooth_window_m
        )
        power_dB_noise = power_dB_raw - power_dB_smooth

        wavelength_sample_m = []
        for pc in wavelength_sample_percentile:
            sample_m = (max(wavelength_m) - min(wavelength_m)) * pc + min(wavelength_m)
            wavelength_sample_m.append(sample_m)

        noise_ratio_spectrum = _calculate_envelope_ripple_ratio(
            wavelength_m,
            power_dB_noise,
            power_dB_raw,
            wavelength_sample_m,
            stdev_window_m,
        )

        noisy_flag = []
        for item in noise_ratio_spectrum["noise_ratio_pct"]:
            if item >= ratio_threshold:
                noisy_flag.append(1)
            else:
                noisy_flag.append(0)

        noise_ratio_spectrum["noisy_flag"] = noisy_flag
        noisy_factor = (sum(noisy_flag) / len(noisy_flag)) * 100
        success_spectrum = True if noisy_factor < threshold_fail_percentage else False
        meta[opt_io] = noise_ratio_spectrum
        success[opt_io] = success_spectrum

    success_evaluation = all([v for v in success.values()])

    return dict(success=success_evaluation, meta=meta)


def _smooth_spectra(spectrum, smooth_window_m):
    wavelength_m = spectrum["wavelength_m"].to_numpy()
    power_dB_raw = spectrum["optical_power_dBm"].to_numpy()

    if smooth_window_m:
        interpolated_power_dB = _interpolate_power(
            wavelength_m, power_dB_raw, smooth_window_m
        )
    else:
        interpolated_power_dB = power_dB_raw

    return wavelength_m, power_dB_raw, interpolated_power_dB


def _interpolate_power(wavelengths, power, smoothing_window):
    if not isinstance(smoothing_window, float) and smoothing_window < 0:
        raise ValueError("Smoothing window must be a positive float")

    average_wavelength_difference = abs(np.mean(np.diff(wavelengths)))
    total_window_points = int(smoothing_window / average_wavelength_difference)
    rolling_avg_power = (
        pd.Series(power).rolling(window=total_window_points).mean().dropna()
    )

    half_window_points = total_window_points // 2

    if total_window_points % 2 != 0:
        interpolated_wavelengths = wavelengths[half_window_points:][:-1]
    else:
        interpolated_wavelengths = wavelengths[
            half_window_points : -half_window_points + 1
        ]

    interp_func = interp1d(
        interpolated_wavelengths,
        rolling_avg_power,
        kind="linear",
        fill_value="extrapolate",
    )

    return interp_func(wavelengths)


def _calculate_envelope_ripple_ratio(
    wavelength_m, power_dB_noise, power_dB_raw, wavelength_sample_m, stdev_window_m
):
    if isinstance(wavelength_sample_m, (int, float)):
        wavelength_sample_m = [wavelength_sample_m]

    foms = {"avg": [], "stdev": [], "noise_ratio_pct": []}

    for xi in wavelength_sample_m:
        wavelength_left_sigma = xi - stdev_window_m / 2
        wavelength_right_sigma = xi + stdev_window_m / 2

        y_window_noise = _trim_data(
            [wavelength_m, power_dB_noise],
            wavelength_left_sigma,
            wavelength_right_sigma,
        )[1]

        stdev = np.std(y_window_noise)
        foms["stdev"].append(stdev)

        y_window_signal = _trim_data(
            [wavelength_m, power_dB_raw], wavelength_left_sigma, wavelength_right_sigma
        )[1]
        avg = np.mean(y_window_signal)
        foms["avg"].append(avg)

        noise_ratio = abs(stdev / avg * 100)
        foms["noise_ratio_pct"].append(noise_ratio)

    return foms


def _trim_data(data, min_val, max_val):
    df = pd.DataFrame(dict((i, v) for i, v in enumerate(data)))
    df = df.loc[(df.iloc[:, 0] >= min_val) & (df.iloc[:, 0] <= max_val)]

    return df.values.transpose().tolist()
