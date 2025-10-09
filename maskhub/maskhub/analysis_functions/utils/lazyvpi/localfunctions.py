import numpy as np
import scipy.signal

from .exceptions import FitterException

# def bin_signal(y, window_size):
#     out_len = tuple(len(y) / window_size)
#     out = y.reshape((out_len, window_size)).mean(axis=1)
#     return out


def folded_average(yy: np.ndarray, period: int) -> np.ndarray:
    """
    Calculate the average of a periodic function over a possibly non-integer number of periods.

    For example, if yy = [0, 1, 2, 3, 4] and period = 3, first wrap yy to a jagged array of width
    three,

        [0, 1, 2,
         3, 4]

    then take the average over all three columns,

        [1.5, 2.5, 2].

    Args:
        yy: a one dimensional array
        period: le period!

    Examples:
        # Integer number of periods
        >>> folded_average(np.array([0, 1, 2, 3, 4, 5]), period=3)
        array([1.5, 2.5, 3.5])

        # Non-integer number of periods
        >>> folded_average(np.array([0, 1, 2, 3, 4]), period=3)
        array([1.5, 2.5, 2. ])

        # Fewer than one whole period
        >>> folded_average(np.array([0, 1, 2]), period=4)
        Traceback (most recent call last):
        ...
        ValueError: Length of array (3) is less than one whole period (4)
    """
    num_full_periods, remainder = np.divmod(len(yy), period)
    if num_full_periods < 1:
        raise ValueError(f"Length of array ({len(yy)}) is less than one whole period ({period})")

    num_periods_padded = num_full_periods + (remainder > 0)
    len_padded = num_periods_padded * period

    y_padded = np.zeros(len_padded)
    y_padded[: len(yy)] = yy
    y_padded.shape = (-1, period)

    y_sum = y_padded.sum(axis=0)
    y_sum[:remainder] /= num_periods_padded
    y_sum[remainder:] /= num_full_periods

    return y_sum


def circular_convolve(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """
    Circular convolution implemented with FFT.

    Args:
        x (array): first 1d array to convolve
        y (array): second 1d array to convolve
    Returns:
        array: convolution of x and y
    """
    out = np.fft.ifft(np.fft.fft(x) * np.fft.fft(y))
    return out


def binned_mean(y: np.ndarray, window_size: int) -> np.ndarray:
    """
    Args:
        y (array): signal to bin, length a multiple of window_size
        window_size (int): bin size
    Returns:
        array: average of y in bins

    Example:
        >>> binned_mean(np.array([0, 1, 2, 3]), 2)
        array([0.5, 2.5])

        >>> binned_mean(np.array([0, 1, 2]), 2)
        Traceback (most recent call last):
        ...
        lazyvpi.exceptions.FitterException: ...
    """
    if len(y) % window_size != 0:
        raise FitterException(f"binned_mean needs the length of y ({len(y)}) to be an integer multiple of window size ({window_size}).")
    out_len = len(y) // window_size
    out = y.reshape((out_len, window_size)).mean(axis=1)
    return out


def find_even_symmetry_point(yy: np.ndarray) -> float:
    """
    Find a point of even symmetry of a periodic function.

    Args:
        yy: a periodic signal with even symmetry about some index i0
    Returns:
        i0 % (len(y)/2), a symmetry point of least index

    Example:
        # Periodic function of length 10 with symmetry about i0 = 2.
        # Since 2 is the least symmetry point in the interval, it is
        # returned.

        >>> ii = np.arange(10)
        >>> i0 = 2
        >>> yy = np.cos(4*np.pi*(ii-i0)/len(ii)) + np.cos(2*np.pi*(ii-i0)/ len(ii))
        >>> assert find_even_symmetry_point(yy) in (2.0, 7.0)

        # Now use a symmetry point i0 = -1 (out of bounds).
        # The least symmetry point in the interval is at i0 + N/2 = 4.

        >>> i0 = -1
        >>> yy = np.cos(4*np.pi*(ii-i0)/len(ii)) + np.cos(2*np.pi*(ii-i0)/len(ii))
        >>> assert find_even_symmetry_point(yy) in (4.0, 1.5)

    Note about even, symmetric functions:
    If yy is periodic with period T, and even about t = t0, then it is
    also even about t0 + N*T/2 for integer N.

    To show that yy is even about t0 + N*T:
        yy(t0 + N*T + d) = yy(t0 + d)        by periodicity
                         = yy(t0 - d)        by symmetry about t0
                         = yy(t0 + N*T - d)  by periodicity

    To show that yy is even about t0 + T/2:
        yy(t0 + T/2 + d) = yy(t0 - T/2 - d)  by symmetry about t0
                         = yy(t0 + T/2 - d)  by periodicity
    """
    period = len(yy)

    self_conv = circular_convolve(yy, yy)

    # i_shift is how far yy's symmetry point is shifted to the right.
    i_shift = np.argmax(self_conv.real) / 2.0

    # If yy is symmetric about i0, it is also symmetric about any
    # i0 + N*len(y)/2. Find the smallest nonnegative symmetry point.
    least_i_shift = float(np.mod(i_shift, period / 2.0))

    return least_i_shift


def next_odd(z: int | float) -> int:
    """
    Return the next largest odd integer.

    Example:
        >>> next_odd(0.5)
        1
        >>> next_odd(1.0)
        1
        >>> next_odd(1.01)
        3
        >>> next_odd(2.9)
        3
        >>> next_odd(11.0)
        11
    """
    return int(2 * np.ceil((z - 1) / 2) + 1)


def proper_floor(x):
    return np.ceil(x) - 1


def proper_ceil(x):
    return np.floor(x) + 1


def mzi_observed_peaks(mu, nu):
    """
    Predict the number and character of the peaks.  Every peak
    and every valley will be unique.

    Args:
        mu (float)
        nu (float)
    Returns:
        array: peak voltages
        array: peak values
        array: valley voltages
        array: valley values
    """

    if nu <= 0:
        raise Exception("nu must be positive")

    vmin = mu - nu
    vmax = mu + nu

    ymin = np.cos(0.5 * np.pi * vmin) ** 2
    ymax = np.cos(0.5 * np.pi * vmax) ** 2

    # These are the true peaks and true valleys,
    # that is, the ones that come from the MZI
    # interference pattern.

    v_peak0 = 2 * proper_ceil(vmin / 2)
    v_peak1 = 2 * proper_floor(vmax / 2)
    v_valley0 = -1 + 2 * proper_ceil((vmin + 1) / 2)
    v_valley1 = -1 + 2 * proper_floor((vmax + 1) / 2)

    # The endpoint peaks are always at
    # vmin and vmax.  We can predict their
    # character.

    # If ceil(Vmin) is an even number, it creates a
    # local minimum.
    #
    # If ceil(Vmax) is an even number, it creates a
    # local maximum.

    v_peaks = np.arange(v_peak0, v_peak1 + 1, 2)
    v_valleys = np.arange(v_valley0, v_valley1 + 1, 2)

    y_peaks = np.ones_like(v_peaks)
    y_valleys = np.zeros_like(v_valleys)

    if np.mod(proper_ceil(vmin), 2) == 0:
        # ceil(vmin) is even, so it's a local minimum
        v_valleys = np.concatenate(([vmin], v_valleys))
        y_valleys = np.concatenate(([ymin], y_valleys))
    else:
        v_peaks = np.concatenate(([vmin], v_peaks))
        y_peaks = np.concatenate(([ymin], y_peaks))

    if np.mod(np.ceil(vmax), 2) == 0:
        v_peaks = np.concatenate((v_peaks, [vmax]))
        y_peaks = np.concatenate((y_peaks, [ymax]))
    else:
        v_valleys = np.concatenate((v_valleys, [vmax]))
        y_valleys = np.concatenate((y_valleys, [ymax]))

    assert len(v_peaks) == len(np.unique(v_peaks))
    assert len(v_valleys) == len(np.unique(v_valleys))

    return v_peaks, y_peaks, v_valleys, y_valleys


v_peak, y_peak, v_valley, y_valley = mzi_observed_peaks(0, 0.5)
np.testing.assert_allclose(v_peak, [0.0], atol=1e-9)
np.testing.assert_allclose(v_valley, [-0.5, 0.5], atol=1e-9)

v_peak, y_peak, v_valley, y_valley = mzi_observed_peaks(0, 1)
np.testing.assert_allclose(v_peak, [0.0], atol=1e-9)
np.testing.assert_allclose(v_valley, [-1.0, 1.0], atol=1e-9)

v_peak, y_peak, v_valley, y_valley = mzi_observed_peaks(0, 1.1)
np.testing.assert_allclose(v_peak, [-1.1, 0.0, 1.1], atol=1e-9)
np.testing.assert_allclose(v_valley, [-1.0, 1.0], atol=1e-9)

v_peak, y_peak, v_valley, y_valley = mzi_observed_peaks(0, 0.9)
np.testing.assert_allclose(v_peak, [0.0], atol=1e-9)
np.testing.assert_allclose(v_valley, [-0.9, 0.9], atol=1e-9)


def optical_peaks(mu, nu, phi=0.0, ampl=1.0):
    """
    Calculate expected locations of optical peaks and valleys
    for given AC Vpi parameters mu, nu, phi.

    Args:
        mu (float)
        nu (float)
        phi (float)
        ampl (float): multiplicative factor for the whole signal

    Returns:
        array: peak times in [0, 2*pi)
        array: peak values
        array: valley times in [0, 2*pi)
        array: valley values
    """
    # Find all the voltages between mu-nu and mu+nu at which
    # the MZI will have a global or local transmission max or min.
    v_peaks, y_peaks, v_valleys, y_valleys = mzi_observed_peaks(mu, nu)

    # Put all the maxima and minima into one list
    is_peak = np.concatenate((np.ones_like(v_peaks), np.zeros_like(v_valleys)))
    v_extrema = np.concatenate((v_peaks, v_valleys))
    y_extrema = np.concatenate((y_peaks, y_valleys))

    # Find the times at which transmission extrema will occur
    # when sweeping v = cos(t + phi)**2.  These will lie between
    # 0 and pi.

    angle_cosine = (v_extrema - mu) / nu
    angle_cosine = np.clip(angle_cosine, -1, 1)  # had to: was seeing 1.00000002
    if np.any(np.abs(angle_cosine) > 1):
        raise Exception("Angle cosine is greater than 1")
    t_extrema = np.arccos(angle_cosine)

    # Mirror the times at which extrema occur to cover all times
    # from 0 to 2*pi.  This is the duration of a full cycle,
    # from V = mu-nu to V = mu+nu and back to V = mu-nu.
    #
    # To do the mirroring correctly, we have to make sure the
    # extremum at V = mu+nu is only present once.  The peaks are
    # not in chronological order at this point, so first we
    # sort them.

    ii = np.argsort(t_extrema)

    t_extrema = t_extrema[ii]
    y_extrema = y_extrema[ii]
    is_peak = is_peak[ii]

    # Now the mirroring:

    t_all_extrema = np.concatenate((t_extrema[:-1], 2 * np.pi - t_extrema[-1:0:-1]))
    y_all_extrema = np.concatenate((y_extrema[:-1], y_extrema[-1:0:-1]))
    is_peak_all = np.concatenate((is_peak[:-1], is_peak[-1:0:-1]))

    # After mirroring, add the phase in
    t_all_extrema = np.mod(t_all_extrema - phi, 2 * np.pi)

    # Multiply ampl since somehow I didn't get to it elsewhere
    y_all_extrema *= ampl

    # Separate into peaks and valleys

    return (
        t_all_extrema[is_peak_all > 0],
        y_all_extrema[is_peak_all > 0],
        t_all_extrema[is_peak_all == 0],
        y_all_extrema[is_peak_all == 0],
    )


def array_distance_periodic(x, y):
    """
    Measure the minimum distance from each x to any y.

    The distance is modulo 2*pi, so the greatest
    possible distance between any point of x and any point
    of y is pi.

    Args:
        x (array): a list of values
        y (array): a list of values
    Returns:
        array: x score, the smallest distance from each x to any y
    """

    raw_distance_matrix = x[:, None] - y[None, :]

    distance_matrix = np.abs(np.mod(raw_distance_matrix + np.pi, 2 * np.pi) - np.pi)

    x_score = np.min(distance_matrix, axis=1)
    # y_score = np.min(distance_matrix, axis=0)

    return x_score


# For a noisy, low-frequency wave, I want a wide window and a low order.
# For a high-frequency wave, I want a small window and a high order.


def adaptive_savgol_filter(
    y: np.ndarray,
    savgol_samples: list[tuple],
    savgol_orders: list[tuple],
    error_threshold: float,
    error_ord: int = 2,
) -> tuple[np.ndarray, tuple, tuple, float]:
    """
    Perform Savitsky-Golay smoothing using N different window sizes and polynomial
    orders until the RMS error falls below a threshold.

    The purpose is to find the smoothest signal that captures the shape of
    the original signal sufficiently accurately.

    Args:
        y (array): input signal
        savgol_samples: arguments to try with savgol_filter, length N
        savgol_orders: arguments to try with savgol filter, length N
        error_threshold: RMS error level for termination
        error_ord: 0, 1, 2, inf, etc. ("ord" argument for np.linalg.norm)
    Returns:
        smoothed signal
        number of samples in chosen savgol filter
        order of chosen savgol filter
        2-norm of error between smoothed and original signals
    """

    if len(savgol_samples) != len(savgol_orders):
        raise ValueError("savgol_samples and savgol_orders must be the same length")
    if error_ord < 0:
        raise ValueError(f"error_ord must be nonnegative; got {error_ord}")

    for _sample, _order in zip(savgol_samples, savgol_orders):
        y_smooth = scipy.signal.savgol_filter(y, _sample, _order, mode="wrap")
        err = np.linalg.norm(y - y_smooth, error_ord)

        if err < error_threshold:
            break
    else:
        assert len(savgol_samples) == 0
        raise ValueError("savgol_samples must not be empty")

    return y_smooth, _sample, _order, float(err)


def detect_optical_peaks(t, y, separation_samples, savgol_samples, savgol_order=4):
    """
    Find local minima and maxima of y.

    Args:
        t (array): abscissae
        y (array): values to find extrema in
        separation_samples (tuple): "order" argument for scipy.signal.argrelmax
    Returns:
        array: peak times in [0, 2*pi)
        array: peak values
        array: valley times in [0, 2*pi)
        array: valley values
    """

    y_smooth = scipy.signal.savgol_filter(y, window_length=savgol_samples, polyorder=savgol_order, mode="wrap")

    idx_peak = scipy.signal.argrelmax(y_smooth, order=separation_samples, mode="wrap")[0]
    idx_valley = scipy.signal.argrelmin(y_smooth, order=separation_samples, mode="wrap")[0]
    t_peak_meas = t[idx_peak]
    t_valley_meas = t[idx_valley]
    y_peak_meas = y[idx_peak]
    y_valley_meas = y[idx_valley]

    return t_peak_meas, y_peak_meas, t_valley_meas, y_valley_meas
