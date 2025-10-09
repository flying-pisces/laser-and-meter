import numpy as np
import pandas as pd

from maskhub.analysis_functions.utils.constants import C_MPS, SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.conversion import wavelength_m_to_frequency_THz
from sklearn.metrics import r2_score
from scipy.signal import correlate, find_peaks


def peak_detect(y, kind="min", window_pts=100, std_factor=5):
    """
    This function uses a Vernier effect to prevent peaks that fall in the edge of
    a window to be counted twice.

    Args:
        y (list, np.array):
        kind (str): type of peak, i.e., 'min', 'max'
        window_pts (int): window size to get standard deviation for
        comparison with peaks. Rule of thumb: FSR/2 to almost FSR.
        std_factor (float): to be considered a peak, the difference with
        respect to the window mean must be larger than std_factor*[standard
        dev in the window]. Rule of thumb: 3 to 5.

    Returns:
        pkidx (list): peak points indices

    """

    y = np.asarray(y)

    # normalization
    yn = (y - y.min()) / (y.max() - y.min())

    # slice spectrum in 'n' sections
    n = np.floor(len(yn) / window_pts)
    y_slices = np.array_split(yn, n)

    # index of first point for each slice
    length = [len(ys) for ys in y_slices]
    idx1 = np.insert(np.cumsum(length)[:-1], 0, 0)

    # Find peak indices
    pkidx1 = _inner_peakdetect(y_slices, idx1, kind, std_factor)

    # Repeat process with shifted window
    idx2_f = pd.Series(idx1).rolling(2).mean().fillna(0).to_numpy().astype(int)[1:]
    y_slices2 = np.array_split(yn, idx2_f)
    length = [len(ys) for ys in y_slices2]
    idx2_i = np.insert(np.cumsum(length)[:-1], 0, 0)
    pkidx2 = _inner_peakdetect(y_slices2, idx2_i, kind, std_factor)

    # Keep only peaks that were found using both windows
    pkidx_f = np.sort(np.intersect1d(pkidx1, pkidx2))

    # Remove peak if it's the first or last point
    if len(pkidx_f) != 0:
        pkidx_f = pkidx_f[1:] if pkidx_f[0] == 0 else pkidx_f
        pkidx_f = pkidx_f[:-1] if pkidx_f[-1] == len(y) - 1 else pkidx_f
        # pkidx_f = pkidx_f[(10 < pkidx_f) & (pkidx_f < len(y) - 10)]  # remove first and last few points

    return pkidx_f


def _inner_peakdetect(
    y_slices,
    idx0,
    kind="min",
    std_factor=5,
):
    """
    Args:
        y_slices (list): list of numpy.array with spectrum slices
        idx0 (list): list of indices for the first point of each slice
        kind (str): type of peak, i.e., 'min' or 'max'
        std_factor (float): to be considered a peak, the difference with
            respect to the window mean must be larger than std_factor*[standard
            dev in the window]. Rule of thumb: 3 to 5.
        debug_plot (bool):

    Returns:
        (numpy.array) list of peak indices.
    """

    # rms and mean value of each slice
    rms = std_factor * np.asarray([ys.std() for ys in y_slices])
    mean = np.asarray([ys.mean() for ys in y_slices])

    # Top and bottom peak thresholds
    m_up = mean + rms.mean()
    m_down = mean - rms.mean()

    if kind == "min":
        # gets minima for each slice
        pk = np.asarray([ys.min() for ys in y_slices])
        pkidx_slice = np.asarray([ys.argmin() for ys in y_slices])
        pkidx = np.add(pkidx_slice, idx0)
        mask = pk < m_down
    else:
        # gets maxima for each slice
        pk = np.asarray([ys.max() for ys in y_slices])
        pkidx_slice = np.asarray([ys.argmax() for ys in y_slices])
        pkidx = np.add(pkidx_slice, idx0)
        mask = pk > m_up

    # filter peaks, keeping minima < m_down and maxima > m_up
    pkidx_f = pkidx[mask]

    return pkidx_f


def label_resonance_orders(resonances_m, target_fsr=None, minimum_delta=0.7):
    """
    Sorts and labels resonance wavelengths with resonance order numbers.
    Filters false peaks < minimum_delta fsr apart from the previous.
    """
    resonances_m = sorted(resonances_m)

    if not target_fsr:
        target_fsr = np.median(np.diff(resonances_m))

    x0 = resonances_m.pop(0)

    resonances = [x0]
    orders = [0]
    for resonance in resonances_m:
        comparison = (resonance - x0) / target_fsr
        if comparison > minimum_delta:
            order = orders[-1] + np.round(comparison)
            orders.append(order)
            resonances.append(resonance)
        x0 = resonance

    return orders, resonances


def _fsr_model(resonances_m, deg=2):
    """
    Return an interpolation function of FSR as a function of frequency
    """
    resonance_orders, resonances_m = label_resonance_orders(resonances_m)
    resonance_freqs = wavelength_m_to_frequency_THz(np.array(resonances_m))

    popt = np.polyfit(resonance_freqs, resonance_orders, deg=deg)
    model = np.poly1d(popt)

    deriv = np.poly1d(model.deriv())  # Fit gradient as a function of frequency

    fsr_vs_freq_model = lambda x: -1 / deriv(x)  # noqa

    return fsr_vs_freq_model


def fsr_from_resonances(
    resonances_m, target_wl_m=SIGNAL_WAVELENGTH_NM * 1e-9, error_threshold=None
):
    """
    Interpolated FSR of a set of resonances evaluated at the target wavelength.
    Also returns the polynomial coefficients of the interpolation function.

    Args:
        resonances_m (list[float]): Resonance wavelengths in meters.
        target_wl_m (float): Target wavelength (meters) to evaluate the FSR at. Defaults to SIGNAL_WAVELENGTH_NM * 1e-9.
        error_threshold (float, optional): If the standard deviation of the FSRs is greater than threshold, return None.

    Returns:
        float: FSR in THz at the target wavelength
    """
    resonances_m = np.array(resonances_m)
    num_of_resonances = len(resonances_m)

    if num_of_resonances <= 1:
        return None
    elif len(resonances_m) > 3:
        deg = 2
    else:
        deg = 1

    fsr = _fsr_model(resonances_m, deg=deg)

    if error_threshold:
        fsrs = fsr(C_MPS / resonances_m)
        if (np.std(fsrs) / np.median(fsrs)) > error_threshold:
            return None

    return fsr(wavelength_m_to_frequency_THz(target_wl_m))


def estimate_fsr_from_spectrum(
    x: np.ndarray,
    y: np.ndarray,
    min_fsr: float,
    trim: float = 0.02,
) -> float:
    """
    Estimate FSR using highest peaks in autocorrelation.
    * Protocol:
        1. Calculate autocorrelation of y
        2. Find n-tallest peaks in autocorrelation
        3. Estimate FSR as the median of the differences between the tallest peaks
    """
    trim_pts = int(trim * len(x))
    x_trim = x[trim_pts:-trim_pts]
    distance = min_fsr / abs(np.median(np.diff(x_trim)))

    autocorr = correlate(y, y, mode='full', method='fft')
    autocorr = autocorr[(autocorr.size // 2) + trim_pts:-trim_pts]
    autocorr = autocorr / np.max(autocorr)

    # peaks, _ = find_peaks(autocorr, distance=distance, height=0.15)

    # peak_num = np.min([len(peaks), 9])
    # tallest_peaks = peaks[np.argsort(autocorr[peaks])[-peak_num:]]
    # tallest_peaks.sort()

    peaks1, _ = find_peaks(autocorr[:len(autocorr)//3], distance=distance, height=0.15)
    peaks2, _ = find_peaks(autocorr[len(autocorr)//3:2*len(autocorr)//3], distance=distance, height=0.125)
    peaks3, _ = find_peaks(autocorr[2*len(autocorr)//3:], distance=distance, height=0.1)
    peaks2 += len(autocorr)//3
    peaks3 += len(autocorr)//3 * 2

    peak_num = np.min([len(peaks1)+len(peaks2), 9])
    tallest_peaks1 = peaks1[np.argsort(autocorr[peaks1])[-peak_num//3:]]
    tallest_peaks2 = peaks2[np.argsort(autocorr[peaks2])[-peak_num//3:]]
    tallest_peaks3 = peaks3[np.argsort(autocorr[peaks3])[-peak_num//3:]]
    tallest_peaks = np.concatenate([tallest_peaks1, tallest_peaks2, tallest_peaks3])
    tallest_peaks.sort()

    estimated_fsr = estimate_fsr_from_resonances(x_trim[tallest_peaks])

    return estimated_fsr


def estimate_fsr_from_resonances(
    x: np.ndarray,
):
    """
    Estimate FSR from resonances.
    x: peak frequencies
    """
    x = np.sort(x)  # Ensure x is sorted

    diff = np.abs(x[:, None] - x[None, :])  # get all pairwise differences
    diff = diff[np.triu_indices(len(x), 1)]  # Get upper triangle of the matrix

    diff_median = np.median(np.diff(x))
    binsize = 10 ** (np.floor(np.log10(diff_median / 2)))  # largest 10^n below diff_median / 2
    bins = np.round(diff / binsize) * binsize

    delta_counts = pd.Series(bins).value_counts().sort_values(ascending=False)
    fsr0 = np.min(delta_counts.index[:2])
    in_bin = diff[np.isclose(bins, fsr0)]

    estimated_fsr = np.median(in_bin)

    # if estimated FSR is way too different from diff_median, discard it
    if (estimated_fsr > diff_median * 3) or (estimated_fsr < diff_median / 3):
        estimated_fsr = diff_median

    return estimated_fsr


def check_resonance_periodicity(resonances_m: np.array, method: str = 'any'):
    """
    Check if the resonances are periodic.

    Returns:
        iqr_norm (float): IQR of FSR normalized to the median
        is_periodic: 1 if periodic, 0 if not
    """
    if len(resonances_m) < 4:
        return np.nan, np.nan, 1

    iqr_norm = None
    r_squared = None
    is_periodic1 = False
    is_periodic2 = False

    peak_freqs = C_MPS / resonances_m[::-1] * 1e-12  # Convert to THz
    fsrs = np.diff(peak_freqs)
    estimated_fsr = estimate_fsr_from_resonances(peak_freqs)

    if method in ['iqr', 'any', 'all']:
        # Check periodicity by IQR
        q1, q2, q3 = np.percentile(fsrs, [25, 50, 75])
        iqr_norm = (q3 - q1) / q2

        is_periodic1 = 1 if (0 < iqr_norm < 0.01) else 0

    if method in ['lin', 'any', 'all']:
        # Check periodicity by linear fit on FSRs
        # spacings = np.round(fsrs / np.median(fsrs)).astype(int)
        spacings = np.round(fsrs / estimated_fsr).astype(int)
        orders = np.insert(np.cumsum(spacings), 0, 0)

        popt = np.polyfit(orders, peak_freqs, 2)
        r_squared = r2_score(peak_freqs, np.polyval(popt, orders))

        is_periodic2 = 1 if r_squared > 0.9995 else 0

    is_periodic = (is_periodic1 if method == 'iqr' else
                   is_periodic2 if method == 'lin' else
                   (is_periodic1 or is_periodic2) if method == 'any' else
                   (is_periodic1 and is_periodic2) if method == 'all' else False)

    # force non-periodic for extreme cases
    if iqr_norm > 0.5 or r_squared < 0.95:
        is_periodic = 0

    return iqr_norm, r_squared, is_periodic


# def check_resonance_periodicity(resonances_m: np.array):
#     """
#     Check if the resonances are periodic.
#     Cluster resonances into groups, and split them into multiple periodic groups with the similar FSR.
#     If number of groups are less than max_groups, perform 2nd order polyfit on the resonances and return the FSR.
#     """
#     # if len(resonances_m) < 4:
#     #     # Cannot define periodicity with less than 4 resonances
#     #     print("Not enough resonances to check periodicity.")
#     #     return np.nan, np.nan, 1

#     # resonances_m = np.sort(resonances_m)  # Ensure resonances are in ascending order
#     # x = C_MPS / resonances_m[::-1] * 1e-12  # Convert to THz, ensure ascending order
#     # diff = np.abs(x[:, None] - x[None, :])  # get all pairwise differences
#     # diff = diff[np.triu_indices(len(x), 1)]  # Get upper triangle of the matrix

#     # bins = np.round(diff / delta_tol_THz) * delta_tol_THz
#     # delta_counts = pd.Series(bins).value_counts().sort_values(ascending=False)

#     # if delta_counts.iloc[0] < len(x) / 2:
#     #     # If the most common delta is less than half of the resonances, we cannot cluster them
#     #     print("Most common d_freq is too small.")
#     #     return np.nan, np.nan, 0

#     # fsr = delta_counts.index[0]
#     # groups = []
#     # used = np.zeros(len(x), dtype=bool)  # Track used resonances
#     # for i in np.arange(len(x)):
#     #     if used[i]:
#     #         continue

#     #     idx = [i]
#     #     for j in np.arange(i+1, len(x)):
#     #         if (np.abs((x[j] - x[idx[-1]]) % fsr - fsr / 2) > fsr / 2 - 3 * delta_tol_THz) and not used[j]:
#     #             idx.append(j)
#     #     used[idx] = True
#     #     groups.append(x[idx])

#     # if len(groups) > max_groups:
#     #     # if resonances are clustered into more than max_groups, they are not periodic
#     #     return np.nan, np.nan, 0
#     groups, fsr = group_resonances(resonances_m)

#     if np.isnan(fsr):
#         return np.nan, np.nan, 1

#     # perform 2nd order polyfit on the resonance groups
#     r2_all = []
#     for xg in groups:
#         if len(groups) < 4:
#             r2_all.append(1)
#             continue

#         spacing = np.round(np.diff(xg) / fsr).astype(int)
#         orders = np.insert(np.cumsum(spacing), 0, 0)

#         popt = np.polyfit(orders, xg, 2)
#         r2 = r2_score(xg, np.polyval(popt, orders))
#         r2_all.append(r2)
#         print(f"R2: {r2}")

#     is_periodic = 1 if all(r2 > 0.9995 for r2 in r2_all) else 0

#     return 0, np.mean(r2_all), is_periodic


def group_resonances(resonances_m: np.array, delta_tol_THz: float = 0.01, max_groups: int = 2):
    """
    Group resonances into multiple periodic groups with the similar FSR.
    """
    resonances_m = np.sort(resonances_m)  # Ensure resonances are in ascending order
    x = C_MPS / resonances_m[::-1] * 1e-12  # Convert to THz, ensure ascending order

    if len(x) < 4:
        # Cannot define periodicity with less than 4 resonances
        print("Not enough resonances to group. Require >= 4 resonances.")
        # return [x], np.nan
        return [x], np.median(np.diff(x))

    diff = np.abs(x[:, None] - x[None, :])  # get all pairwise differences
    diff = diff[np.triu_indices(len(x), 1)]  # Get upper triangle of the matrix

    bins = np.round(diff / delta_tol_THz) * delta_tol_THz
    delta_counts = pd.Series(bins).value_counts().sort_values(ascending=False)

    # if delta_counts.iloc[0] < len(x) / 2:
    #     # If the most common delta is less than half of the resonances, we cannot cluster them
    #     print("Periodicity not found: Most common d_freq is too small.")
    #     return [x], np.nan

    fsr0 = delta_counts.index[0]
    groups = []
    fsrs = []
    used = np.zeros(len(x), dtype=bool)  # Track used resonances
    for i in np.arange(len(x)):
        if used[i]:
            continue
        idx = [i]
        for j in np.arange(i+1, len(x)):
            if (np.abs((x[j] - x[idx[-1]]) % fsr0 - fsr0 / 2) > fsr0 / 2 - 10 * delta_tol_THz) and not used[j]:
                idx.append(j)
        used[idx] = True
        groups.append(x[idx])
        # fsrs.append(np.median(np.diff(x[idx]))) if len(idx) > 1 else fsrs.append(np.nan)
        fsrs.append(np.median(np.diff(x[idx]))) if len(idx) > 1 else None

    if len(groups) > max_groups:
        # if resonances are clustered into more than max_groups, they are not periodic
        print(f"Periodicity not found: too many groups ({len(groups)}) found.")
        return [x], np.median(np.diff(x))

    # fsr = np.average(fsrs, weights=[len(g) for g in groups])
    fsr = np.mean(fsrs)

    return groups, fsr


def find_missing_resonances(resonances_m: np.array, grouping: bool = False):
    """
    Interpolate missing resonances by 2nd order polynomial fit.

    Returns:
        missing_resonances_m (np.array)
    """
    if len(resonances_m) < 3:  # cannot define missing resonances with one or two resonances
        return np.asarray([np.nan])

    # peak_freqs = C_MPS / resonances_m[::-1] * 1e-12
    # fsrs = np.diff(peak_freqs)
    # spacings = np.round(fsrs / np.median(fsrs)).astype(int)
    # orders = np.insert(np.cumsum(spacings), 0, 0)

    # missing_orders = np.setdiff1d(np.arange(orders[-1] + 1), orders)
    # missing_freqs = np.polyval(np.polyfit(orders, peak_freqs, 2), missing_orders)
    # missing_resonances_m = C_MPS / missing_freqs[::-1] * 1e-12

    # return np.sort(missing_resonances_m) if len(missing_resonances_m) > 0 else np.asarray([np.nan])
    missing_resonances_m_all = []
    if grouping:
        groups, fsr = group_resonances(resonances_m)
    else:
        groups = [C_MPS / resonances_m[::-1] * 1e-12]
        # fsr = np.median(np.diff(groups[0]))
        fsr = estimate_fsr_from_resonances(C_MPS / resonances_m[::-1] * 1e-12)

    for group in groups:
        if len(group) < 3 or np.isnan(fsr):
            missing_resonances_m_all.extend([np.nan])
            continue

        spacings = np.round(np.diff(group) / fsr).astype(int)
        orders = np.insert(np.cumsum(spacings), 0, 0)
        if np.all(orders == 0):
            return np.asarray([np.nan])

        missing_orders = np.setdiff1d(np.arange(orders[-1] + 1), orders)
        missing_freqs = np.polyval(np.polyfit(orders, group, 2), missing_orders)
        missing_resonances_m = C_MPS / missing_freqs[::-1] * 1e-12

        missing_resonances_m_all.extend(np.sort(missing_resonances_m) if len(missing_resonances_m) > 0 else [np.nan])

    return np.array(missing_resonances_m_all)


def find_outliers(resonances_m: np.array, threshold_factor: float = 1.0e-1, grouping: bool = False):
    """
    Assuming resonance frequencies are supposed to follow a 2nd order polynomial;
    almost periodic resonances (linear) with small dispersion (2nd order).
    Among given resonances, find outliers that deviate significantly from the expected polynomial fit.
    """
    if len(resonances_m) < 4:  # cannot define outliers with less than 4 resonances
        return np.array([])

    # peak_freqs = C_MPS / resonances_m[::-1] * 1e-12
    # spacings = np.round(np.diff(peak_freqs) / np.median(np.diff(peak_freqs))).astype(int)
    # orders = np.insert(np.cumsum(spacings), 0, 0)

    # popt = np.polyfit(orders, peak_freqs, 2)
    # residuals = np.abs(peak_freqs - np.polyval(popt, orders))

    # outlier_indices = np.where(residuals / peak_freqs > threshold_factor)[0]
    # ind = [len(orders) - 1 - i for i in outlier_indices]  # reverse index to match resonances_m

    # return resonances_m[ind], ind
    if grouping:
        groups, fsr = group_resonances(resonances_m)
    else:
        groups = [C_MPS / resonances_m[::-1] * 1e-12]
        # fsr = np.median(np.diff(groups[0]))
        fsr = estimate_fsr_from_resonances(C_MPS / resonances_m[::-1] * 1e-12)

    outliers_m_all = []
    for group in groups:
        if len(group) < 4 or np.isnan(fsr):
            outliers_m_all.extend(C_MPS / group[::-1] * 1e-12)
            continue

        spacings = np.round(np.diff(group) / fsr).astype(int)
        orders = np.insert(np.cumsum(spacings), 0, 0)

        popt = np.polyfit(orders, group, 2)
        residuals = np.abs(group - np.polyval(popt, orders))

        # outlier_indices = np.where((residuals / group > threshold_factor) | (residuals > fsr * threshold_factor))[0]
        outlier_indices = np.where(residuals / group > threshold_factor)[0]
        # outlier_indices = np.where(residuals > fsr * threshold_factor)[0]

        outliers_m_all.extend(C_MPS / group[outlier_indices][::-1] * 1e-12)

    return np.array(outliers_m_all)
