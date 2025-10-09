from dataclasses import dataclass
from typing import Literal

import numpy as np
import scipy.signal

from .localfunctions import next_odd


@dataclass
class NoiseEst:
    std: float
    std_prev: float | None
    window_size: int
    polyorder: int
    num_iters: int
    reason: str


def estimate_noise(
    y: np.ndarray,
    window: int,
    polyorder: int = 2,
    mode: Literal["mirror", "constant", "nearest", "wrap", "interp"] = "interp",
) -> float:
    """
    Estimate the noise level in a 1D signal by comparing it to a smoothed version.

    Calculates std(y - smooth(y)).

    Parameters:
        y: 1D input signal array.
        window: Odd-length window size for the Savitzky-Golay filter.
        polyorder: Polynomial order for smoothing. Default is 2.
        mode: Signal extension mode used by the filter.
            Must be one of: "mirror", "constant", "nearest", "wrap", or "interp".
            Default is "interp".

    Returns:
        float: Estimated noise standard deviation, computed as the standard deviation
               of the difference between the original and smoothed signals.
    """
    if window % 2 == 0:
        raise ValueError("Window must be an odd integer; got {window}.")
    y_smooth = scipy.signal.savgol_filter(y, window, polyorder, mode=str(mode))
    return float(np.std(y - y_smooth))


def adaptive_noise_est(
    y: np.ndarray,
    max_window: int | None = None,
    min_window: int | None = None,
    rtol=1e-2,
    polyorder=2,
    mode: Literal["mirror", "constant", "nearest", "wrap", "interp"] = "interp",
) -> NoiseEst:
    """
    Estimate the noise amplitude of a signal by smoothing the signal
    with progressively smaller windows until the standard deviation of
    the residual converges.

    Reports std(y - savgol_filt(y)) for some automatically determined
    smoothing parameters.

    Args:
        y: signal to smooth
        max_window: largest smoothing window (samples)
        min_window: smallest smoothing window (samples)
        rtol: relative change in noise level at which algorithm will terminate
        polyorder: savgol_filter parameter
        mode: savgol_filter parameter ("mirror", "constant", "nearest", "wrap", "interp")
    Returns:
        NoiseEst object; the std field is the noise estimate
    """

    # The fallacy is, the standard deviation of the residual never converges, it just gets smaller
    # without bound.

    if y.ndim != 1:
        raise ValueError(f"Input signal y must be 1D; got ndim = {y.ndim}.")

    if max_window is None:
        max_window = next_odd(len(y) / 4)
        # max_window = 2 * (len(y) // 8) + 1  # old way, smaller window, smaller noise estimates
    if min_window is None:
        min_window = 5

    shrink_factor = 0.7

    window = max_window
    std = estimate_noise(y, window, polyorder, mode)
    std_prev: float | None = None

    num_iters = 0

    while True:
        previous_window = window
        window = min(next_odd(window * shrink_factor), window - 2)

        # these are the old way, which shrinks faster and makes smaller noise estimates
        # window = window * shrink_factor
        # window = int(2 * (window // 2) + 1)

        assert window % 2 == 1

        if window <= min_window:
            result = NoiseEst(std, std_prev, previous_window, polyorder, num_iters, f"Window less than min window size ({min_window})")
            return result

        num_iters += 1

        std_prev = std
        std = estimate_noise(y, window, polyorder, mode)

        symm_rel_err = 2 * np.abs(std - std_prev) / (std + std_prev)

        if symm_rel_err < rtol:
            result = NoiseEst(std, std_prev, window, polyorder, num_iters, f"Change in noise estimate below rtol={rtol}")
            return result


def adaptive_noise_est_old(
    y: np.ndarray,
    max_window: int | None = None,
    min_window: int | None = None,
    rtol=1e-2,
    polyorder=2,
    mode="interp",
):
    """
    Estimate the noise amplitude of a signal by smoothing the signal
    with progressively smaller windows until the standard deviation of
    the residual converges.

    Reports std(y - savgol_filt(y)) for some automatically determined
    smoothing parameters.

    Args:
        y: signal to smooth
        max_window: largest smoothing window (samples)
        min_window: smallest smoothing window (samples)
        rtol: relative change in noise level at which algorithm will terminate
        polyorder: savgol_filter parameter
        mode: savgol_filter parameter ("mirror", "constant", "nearest", "wrap", "interp")
    Returns:
        NoiseEst object; the std field is the noise estimate
    """

    if max_window is None:
        max_window = 2 * (len(y) // 8) + 1
    if min_window is None:
        min_window = 5

    shrink_factor = 0.7

    w = int(2 * (max_window // 2) + 1)
    y_smooth = scipy.signal.savgol_filter(y, w, polyorder, mode=mode)
    std_prev = None
    std = np.std(y - y_smooth)

    while True:
        w_prev = w
        w = w * shrink_factor
        w = int(2 * (w // 2) + 1)

        # print("Window", w, "std", std)

        if w <= min_window:
            result = NoiseEst(std, std_prev, w_prev, polyorder, -1, "Window less than min window size")
            return result

        y_smooth = scipy.signal.savgol_filter(y, w, polyorder, mode=mode)
        std_prev = std
        std = np.std(y - y_smooth)

        symm_rel_err = 2 * np.abs(std - std_prev) / (std + std_prev)

        if symm_rel_err < rtol:
            result = NoiseEst(std, std_prev, w, polyorder, f"Change in noise estimate below {rtol}")
            # plt.plot(y - y_smooth, '.', markersize=0.5, alpha=0.5)
            # plt.axhline(std, color="r")
            # plt.axhline(-std, color="r")
            return result
