from maskhub import models
from maskhub.analysis_functions.utils.conversion import dnm_to_dTHz, dTHz_to_dnm
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe, measurement_query
from maskhub.analysis_functions.utils.constants import C_MPS, SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.resonances import (
    check_resonance_periodicity,
    find_missing_resonances,
    fsr_from_resonances,
    estimate_fsr_from_spectrum,
    peak_detect,
    find_outliers,
)

import pandas as pd
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.signal import find_peaks
import matplotlib.pyplot as plt
import colorcet as cc
from typing import Optional


def peak_finder_v2(
    measurement_id: int,
    cell_name: Optional[str] = None,
    min_wavelength_m: float = None,
    max_wavelength_m: float = None,
    noise_floor_dBm: float = -100,
    io_of_interest: list[tuple[int, int]] = None,
    peak_finding_method: str = None,
    refine_method: str = "quadratic",
    smoothing_nm: float = 0.05,
    peak_noise_ratio_threshold: float = 15,
    std_factor: float = 0.5,
    min_fsr_THz: float = 0.4,
    # min_fsr_THz: float = 0.0005,
    min_fsr_nm: float = 0.0,
    min_ER_dB: float = 3,
    target_wl_m: float = SIGNAL_WAVELENGTH_NM * 1e-9,
    cryo_shift_nm: float = 2.3,
    side: str = "blue",
):
    """
    Find notches in the spectrum.

    Take 2nd derivative of spectrum in linear scale and determine which method to use when not specified.
    - for sharp peaks (rings, ...), use `curvature` method: use 2nd derivative to find peaks.
    - for smooth peaks (AMZIs, ...), use `min` method: use minimum values in overlapping windows to find peaks (original peak_finder).

    Check if detected peaks are periodic, if so, interpolate missing resonances and find outliers.
    If not periodic, all the peaks might be outliers.

    Args:
        measurement_id: Measurement id.
        cell_name: Device name.
        min_wavelength_m: Minimum wavelength domain in meters.
        max_wavelength_m: Maximum wavelength domain in meters.
        noise_floor_dBm: Noise floor in dBm. Remove datapoints below this value and interpolate.
        io_of_interest: List of input and output port combinations to analyze. If None, analyze all.
        peak_finding_method: Method to use for peak finding. If None, determine based on 2nd derivative.
        refine_method: Method to use for peak refinement for peaks hitting the noise floor. Defaults to 'quadratic'.
        smoothing_nm: Smoothing factor in nm (gaussian sigma).
        peak_noise_ratio_threshold: Threshold of peak/noise ratio to determine which peak finding method to use.
        std_factor: Standard deviation factor for peak detection using `min` method
        min_fsr_THz: Minimum FSR in THz to filter out peaks. Compare with `min_fsr_nm` and use the larger one.
        min_fsr_nm: Minimum FSR in nm to filter out peaks. Compare with `min_fsr_THz` and use the larger one.
        min_ER_dB: Minimum extinction ratio in dB to filter out peaks by ER.
        target_wl_m: Target wavelength in meters. Default is signal wavelength.
        cryo_shift_nm: Cryogenic shift in nm. Default is 2.3 nm.
        side: Which side of the target wavelength to find the nearest peak. Options are 'blue', 'red', or 'closest'. Default is 'blue'.

    Returns:
        The analysis output of the measurement id.
        Metadata of the analyzed spectra.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'optical_in': list[int],                      # Optical input port
                'optical_out': list[int],                     # Optical output port
                'wavelength_m': list[float],                  # Peak wavelengths in meters
                'optical_power_dBm': list[float],             # Peak optical powers in dBm
                'fsr_m': list[float],                         # Free spectral range in meters
                'er_dB': list[float],                         # Extinction ratio in dB
                'er_at_bandwidth_dB': list[float],            # Extinction ratio at bandwidth in dB
                'bandwidth_m': list[float],                   # Bandwidth of peaks in meters
                'er_dB': list[float],                         # Extinction ratio of peaks in dB
                'er_at_bandwidth_dB': list[float],            # Extinction ratio at bandwidth in dB
                'fsr_THz_at_signal_wl': list[float],          # Free spectral range in THz at signal wavelength
                'is_periodic': list[int],                     # Whether the peaks are periodic (True/False)
                'fsr_iqr_norm': list[float],                  # normalized IQR of FSR ((q3 - q1) / q2)
                'wavelength_polyfit_r2': list[float],         # R-squared of resonance polyfit
                'missing_wavelength_m': list[list[float]],    # Wavelengths of missing resonances
                'outlier_wavelength_m': list[list[float]],    # Wavelengths of outliers
                'peakfind_wavelength_m': float,               # Closest peak to the target wavelength in meters
                'peakfind_wavelength_m_wrapped': float,       # Wrapped closest peak to the target wavelength in meters
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'method': str,  # Method used for peak finding
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """
    # ensure the measurement is of a valid type or cell
    if not _matches_type_and_cell(measurement_id, cell_name):
        raise LookupError("No measurement of type Spectrum in the specified cell names.")

    # load measurement
    measurement = models.Measurement.query.get(measurement_id)
    df_all = measurement_to_dataframe(measurement)

    df_all = _preprocess(
        df_all,
        min_wavelength_m=min_wavelength_m,
        max_wavelength_m=max_wavelength_m,
        noise_floor_dBm=noise_floor_dBm,
    )

    df_grouped = df_all.groupby(["optical_in", "optical_out"])

    if io_of_interest is None:
        io_of_interest = list(df_grouped.groups.keys())

    results = {o_io: {} for o_io in io_of_interest}
    for o_io in io_of_interest:
        df = df_grouped.get_group(o_io).copy()

        method = (
            _choose_peak_finding_method(
                df,
                smoothing_nm=smoothing_nm,
                peak_noise_ratio_threshold=peak_noise_ratio_threshold,
            )
            if peak_finding_method is None
            else peak_finding_method
        )

        result = _run_peak_finder(
            df,
            method,
            smoothing_nm=smoothing_nm,
            min_fsr_THz=np.max([min_fsr_THz, dnm_to_dTHz(min_fsr_nm)]),
            prominence_factor=std_factor,
            height_factor=std_factor,
            std_factor=std_factor,
            min_ER_dB=min_ER_dB,
            refine_method=refine_method,
        )
        wp = result["wavelength_m"]
        iqr_norm, r_squared, is_periodic = check_resonance_periodicity(wp)
        result["iqr_norm"] = float(iqr_norm)
        result["r_squared"] = r_squared
        result["is_periodic"] = is_periodic
        if is_periodic:  # if peaks are periodic, find outliers and missing resonances
            # result['outlier_wavelength_m'], result['peak_outlier'] = find_outliers(wp, threshold_factor=3.0)
            result["outlier_wavelength_m"] = find_outliers(wp)
            result["missing_wavelength_m"] = find_missing_resonances(wp)
        else:  # if peaks are not periodic, all the peaks might be outliers
            result["outlier_wavelength_m"] = result["wavelength_m"]
            # result['peak_outlier'] = np.arange(len(result['peaks']))
            result["missing_wavelength_m"] = np.asarray([np.nan])
        result["fsr_m"] = np.insert(np.diff(wp).astype(object), 0, None) if len(wp) else np.array([])
        result["fsr_THz_at_signal_wl"] = [float(fsr_from_resonances(wp))] * len(wp)
        result["optical_in"] = [o_io[0]] * len(wp)
        result["optical_out"] = [o_io[1]] * len(wp)
        closest_m, closest_wrapped_m = _find_peak_of_interest(
            result,
            target_wl_m=target_wl_m + cryo_shift_nm * 1e-9,
            side=side,
        )
        result["peakfind_wavelength_m"] = closest_m
        result["peakfind_wavelength_m_wrapped"] = closest_wrapped_m

        results[o_io] = result

    info = {
        "measurement_id": measurement_id,
        "target_wl_m": target_wl_m,
        "cryo_shift_nm": cryo_shift_nm,
        "peak_finding_method": result["method"],
        "side": side,
    }

    fom = _format_fom(results, info)
    fig_summary = _plot_summary(results, info)
    figs_individual = _plot_supplementary(results, info)

    return AnalysisFunctionOutput(
        output=fom,
        meta={"method": result["method"]},
        summary_plot=matplotlib_fig_to_png(fig_summary),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(figs_individual),
        measurement_id=measurement_id,
    )


def _matches_type_and_cell(measurement_id: int, cell_name: Optional[str]) -> bool:
    query = measurement_query(measurement_id=measurement_id, cell_name=cell_name, measurement_type="Spectrum")
    return True if query.one() else False


def _preprocess(
    df: pd.DataFrame,
    min_wavelength_m: float = None,
    max_wavelength_m: float = None,
    noise_floor_dBm: float = None,
) -> pd.DataFrame:
    """
    Preprocess the dataframe.

    1. Trim wavelength range if min/max wavelength is provided
    2. Drop points below noise floor, noise floor is -100 dBm by default
    3. Add necessary columns
        - optical_power_mW
        - wavelength_nm
        - frequency_Hz
        - frequency_THz

    Returns:
        df: pd.DataFrame, preprocessed dataframe
    """
    # 0. ensure optical in and optical out are integers
    df["optical_in"] = df["optical_in"].astype(int)
    df["optical_out"] = df["optical_out"].astype(int)

    # 1. limit wavelength range
    df = df[df["wavelength_m"] >= min_wavelength_m] if min_wavelength_m is not None else df
    df = df[df["wavelength_m"] <= max_wavelength_m] if max_wavelength_m is not None else df
    df = df.reset_index(drop=True)

    # 2. drop points below noise floor and interpolate
    df["optical_power_dBm"] = (
        (df["optical_power_dBm"].where(df["optical_power_dBm"] > noise_floor_dBm).interpolate(method="linear", limit_direction="both"))
        if noise_floor_dBm is not None
        else df["optical_power_dBm"]
    )

    # 3. add optical_power_mW
    df["optical_power_mW"] = 10 ** (df["optical_power_dBm"] / 10)
    df["wavelength_nm"] = df["wavelength_m"] * 1e9
    df["frequency_Hz"] = C_MPS / df["wavelength_m"]
    df["frequency_THz"] = df["frequency_Hz"] * 1e-12

    return df


def _calculate_curvature(
    df: pd.DataFrame,
    smoothing_nm: float = 0.05,
) -> np.ndarray:
    """
    Calculate the curvature.
    Define uniform frequency grid and interpolate optical power on it to ensure accuracy.
    - * Note that the curvature is defined on the new frequency grid * -
    """
    df = df.sort_values(by="frequency_THz", ascending=True).reset_index(drop=True)
    freq_raw = df["frequency_THz"]
    pwr_raw = df["optical_power_mW"]

    # interpolate optical power on equally spaced frequency grid
    freq = np.linspace(freq_raw.min(), freq_raw.max(), len(freq_raw))
    pwr = np.interp(freq, freq_raw, pwr_raw)

    # calculate curvature
    smoothing_pts = dnm_to_dTHz(np.array(smoothing_nm)) / np.median(np.diff(freq))
    curv = gaussian_filter(np.gradient(np.gradient(pwr, freq), freq), sigma=smoothing_pts)

    return curv / np.max(np.abs(curv))


def _get_noise_level_ratio(
    y: np.ndarray,
    min_rank: float = 5,
    max_rank: float = 95,
    trim: float = 0.02,
) -> float:
    """
    Get the peak/noise-level ratio.
    """
    trim_pts = int(trim * len(y))
    y = y[trim_pts:-trim_pts]
    tallest = np.max(np.abs(y))
    noise_level = np.std(y[(y > np.percentile(y, min_rank)) & (y < np.percentile(y, max_rank))])

    return noise_level, tallest / noise_level


def _choose_peak_finding_method(
    df: pd.DataFrame | pd.core.groupby.generic.DataFrameGroupBy,
    smoothing_nm: list[float],
    peak_noise_ratio_threshold: float,
) -> str:
    """
    Choose the peak finding method based on 2nd derivatives.
    If grouped dataframe is given, check each group by key and return 'curvature' if any of the group has prominent peaks.
        - Prominent peaks -> large peak/noise_level ratio -> 'curvature'
        - No prominent peaks -> small peak/noise_level ratio -> 'min'
    """
    if type(df).__name__ == "DataFrameGroupBy":
        for _, group_df in df:
            method = _choose_peak_finding_method(
                group_df,
                smoothing_nm=smoothing_nm,
                peak_noise_ratio_threshold=peak_noise_ratio_threshold,
            )
            if method == "curvature":
                # pass
                return "curvature"  # if any of the group has prominent peaks, return 'curvature'
        return "min"  # if all methods are not 'curvature', return 'min'

    elif type(df).__name__ == "DataFrame":
        curv = _calculate_curvature(df, smoothing_nm=smoothing_nm)
        _, peak_noise_ratio = _get_noise_level_ratio(curv)

        if peak_noise_ratio > peak_noise_ratio_threshold:
            return "curvature"
        else:
            return "min"


def _run_peak_finder(
    df: pd.DataFrame,
    method: str,
    smoothing_nm: list[float],
    min_fsr_THz: float,
    prominence_factor: float = 0.5,
    height_factor: float = 0.5,
    std_factor: float = 0.5,
    min_ER_dB: float = 3,
    refine_method: str = None,
) -> dict:
    """
    Run the peak finder based on the specified method.
    """
    if method == "curvature":
        return _find_peaks_by_curvature(
            df,
            smoothing_nm=smoothing_nm,
            min_fsr_THz=min_fsr_THz,
            prominence_factor=prominence_factor,  # threshold for curvature peaks
            height_factor=height_factor,  # threshold for curvature peaks
        )
    elif method == "min":
        return _find_peaks_by_min_value(
            df,
            min_fsr_THz=min_fsr_THz,
            std_factor=std_factor,
            min_ER_dB=min_ER_dB,
            refine_method=refine_method,
        )
    else:
        raise ValueError(f"Invalid peak finding method: {method}. Please choose from 'curvature' or 'min'.")


def _find_peaks_by_curvature(
    df: pd.DataFrame,
    smoothing_nm: list[float],
    min_fsr_THz: float,
    prominence_factor: float,
    height_factor: float,
    dip_bdw_m: float = 6e-9,  # bandwidth at which ER will be obtained
) -> dict:
    """
    Find peaks by curvature.
    """

    # ------------------------------------------------------------
    # 0. Helper function
    # ------------------------------------------------------------
    def _refine_peaks(peaks, y, pts: tuple[int, int] = (100, 1000)):
        """
        Sometimes curv peak is not a exact peak in the original spectrum.
        Refine peak indices by comparing y values with its neighbors.
        If refined peak is within the range, it is considered as a valid peak.
        If not, increase the range and try again.
        """
        new_peaks = peaks.copy()
        for i, p in enumerate(peaks):
            dp = pts[0]
            while dp <= pts[1]:
                candidates = [p + n for n in range(-dp, dp + 1) if p + n >= 0 and p + n < len(y)]
                new_p = candidates[np.argmin(y[candidates])]
                new_peaks[i] = new_p
                if abs(new_p - p) < dp:
                    break
                else:
                    dp += 50

        return new_peaks

    # ------------------------------------------------------------
    # 1. Find all peaks in curvature
    # ------------------------------------------------------------
    freq = np.linspace(df["frequency_THz"].min(), df["frequency_THz"].max(), len(df["frequency_THz"]))
    pwr = np.interp(freq, df["frequency_THz"][::-1], df["optical_power_mW"][::-1])
    curv = _calculate_curvature(df, smoothing_nm=smoothing_nm)
    noise_level, _ = _get_noise_level_ratio(curv)

    peaks, _ = find_peaks(
        curv,
        height=height_factor * noise_level,
        prominence=prominence_factor * noise_level,
    )  # all peaks in curvature
    smoothing_pts = dnm_to_dTHz(np.array(smoothing_nm)) / np.median(np.diff(freq))

    # ------------------------------------------------------------
    # 2. Estimate FSR and select peaks with the estimated FSR
    # ------------------------------------------------------------
    estimated_fsr_THz = estimate_fsr_from_spectrum(freq, curv, min_fsr=min_fsr_THz)
    peaks_selected = _select_peaks_with_known_fsr(freq, curv, peaks, fsr=estimated_fsr_THz)
    peaks_selected = _refine_peaks(peaks_selected, pwr, pts=(int(smoothing_pts / 2), int(2 * smoothing_pts)))

    return {
        "x": C_MPS / freq[::-1] * 1e-12,  # wavelength domain in meters
        "y": 10 * np.log10(pwr[::-1]),  # optical power in dBm
        "curv": curv[::-1],  # curvature in normalized units
        "wavelength_m": C_MPS / freq[peaks_selected][::-1] * 1e-12,  # peak wavelengths in meters
        "optical_power_dBm": 10 * np.log10(pwr[peaks_selected][::-1]),  # peak optical power in dBm
        "peaks": np.asarray([len(freq) - 1 - p for p in peaks_selected[::-1]]),  # peak indices in x
        "method": "curvature",  # method used for peak finding
        "bandwidth_m": [dip_bdw_m] * len(peaks_selected),
        "er_dB": [None],
        "er_at_bandwidth_dB": [None],
    }


def _find_peaks_by_min_value(
    df: pd.DataFrame,
    min_fsr_THz: float = 0.4,
    std_factor: float = 0.5,
    min_ER_dB: float = 3,
    dip_bdw_m: float = 6e-9,  # bandwidth at which ER will be obtained
    refine_method: str = None,
) -> dict:
    """
    Find peaks by minimum value.
    """
    wlen = df["wavelength_m"].to_numpy()
    pwr_dBm = df["optical_power_dBm"].to_numpy()
    window_size_m = dTHz_to_dnm(min_fsr_THz) * 1e-9
    lookahead_pts = int(window_size_m / abs(np.median(np.diff(wlen))))
    peaks = peak_detect(pwr_dBm, "min", lookahead_pts, std_factor)

    if len(peaks) != 0:  # if no peaks are found, move on
        envelope, _, _, _ = _envelope_and_antipeaks(peaks, wlen, pwr_dBm)
        peaks_selected, xp, _, erp_dB = _filter_by_er(envelope, peaks, wlen[peaks], pwr_dBm[peaks], min_ER_dB)
        if refine_method == "quadratic":
            refined_xp = []
            refined_p = []
            for idx, er in zip(peaks_selected, erp_dB):
                wl_ref, wl_ref_idx = _quadratic_fit(
                    wlen,
                    pwr_dBm,
                    envelope,
                    idx,
                    er_dB=er,
                )
                refined_xp.append(wl_ref)
                refined_p.append(wl_ref_idx)

            xp = np.array(refined_xp)
            peaks_selected = np.array(refined_p)
        er_bdw = _mzi_er_at_bandwidth(wlen, pwr_dBm, envelope, peaks_selected, xp, dip_bdw_m=dip_bdw_m)
    else:
        print("No peaks found in the spectrum.")
        envelope = None
        erp_dB = None
        er_bdw = None

    return {
        "x": wlen,  # wavelength domain in meters
        "y": pwr_dBm,  # optical power in dBm
        "y_env": envelope,  # spectral envelope in dBm
        "wavelength_m": wlen[peaks_selected],  # peak wavelengths in meters
        "optical_power_dBm": pwr_dBm[peaks_selected],  # peak optical power in dBm
        "peaks": peaks_selected,  # peak indices in x
        "method": "min",  # method used for peak finding
        "er_dB": [float(er) for er in erp_dB],  # extinction ratio in dB
        "er_at_bandwidth_dB": [float(er) for er in er_bdw],  # extinction ratio at bandwidth in dB
        "bandwidth_m": [dip_bdw_m] * len(peaks_selected),  # bandwidth at which ER is calculated
    }


def _envelope_and_antipeaks(idx_p, wavelength_m, power_s):
    """
    Gets spectral envelope and anti-peaks (idx, x, y)
    """
    # index, power and wavelength at anti-peaks
    idx_ap, xap, yap = _antipeaks(wavelength_m, power_s, idx_p)

    # envelope
    order = np.min([4, len(idx_ap) - 1])  # order of polynomial fit
    fit = np.polyfit(xap, yap, order)
    envelope = np.polyval(fit, wavelength_m)

    return envelope, idx_ap, xap, yap


def _antipeaks(x, y, idx_p):
    """
    Gets points between `peaks` indicated by the index array idx_p
    Args:
        x (numpy.ndarray): x-array
        y (numpy.ndarray): y-array
        idx_p (numpy.ndarray): index of peak points

    Returns:
        idx_ap, xap, yap: index, x and y of anti-peaks
    """
    # TODO: handle case when len(idx_p) == 1
    # Indices of spectral points between peaks (anti-peaks)
    d = np.diff(idx_p / 2).astype(int)
    d = np.append(d, d[-1])
    idx_ap = idx_p + d
    idx_ap = np.insert(idx_ap, 0, idx_p[0] - d[0])
    idx_ap = idx_ap[np.logical_and(idx_ap > 0, idx_ap < len(x) - 1)]

    # Anti-peaks
    yap = y[idx_ap]
    xap = x[idx_ap]

    return idx_ap, xap, yap


def _filter_by_er(envelope_dB, idx_p, xp, yp_dB, min_ER_dB):
    """
    Filter peak candidates based on their extinction ratio.
    ER (in dB) must be larger than `min_ER_dB`.
    """
    # Extinction ratio
    er_dB = abs(yp_dB - envelope_dB[idx_p])
    er_mask = er_dB > min_ER_dB

    # Filter out peak candidates by er_mask
    idx_p = np.asarray(idx_p)[er_mask]
    xp = np.asarray(xp)[er_mask]
    yp_dB = np.asarray(yp_dB)[er_mask]
    er_dB = np.asarray(er_dB)[er_mask]

    return idx_p, xp, yp_dB, er_dB


def _quadratic_fit(
    wl: np.ndarray,
    power_dB: np.ndarray,
    envelope: np.ndarray,
    peak_idx: int,
    er_dB: float,
):
    """
    Refine a dip position by fitting a parabola to all points around peak_idx
    whose normalized power ≤ (–ER/2).  Fit is done in dB scale, then plotted.

    Args:
        wl:        1D array of wavelengths [m]
        power_dB:  1D array of power [dB]
        envelope:  1D array of envelope [dB]
        peak_idx:  index of the detected dip
        er_dB:     extinction ratio at this dip [dB]

    Returns:
        wl_vertex: wavelength of the vertex of the parabola [m]
    """
    # normalize and threshold
    norm_power_dB = power_dB - envelope
    power_lin = 10 ** (power_dB / 10)
    threshold_dB = -er_dB / 3

    # select all indices where normalized power ≤ threshold
    all_idxs = np.where(norm_power_dB <= threshold_dB)[0]
    if peak_idx not in all_idxs:
        return wl[peak_idx]
    else:
        pos = np.where(all_idxs == peak_idx)[0][0]
        left = pos
        while left > 0 and all_idxs[left - 1] == all_idxs[left] - 1:
            left -= 1
        right = pos
        while right < len(all_idxs) - 1 and all_idxs[right + 1] == all_idxs[right] + 1:
            right += 1
        sel = all_idxs[left : right + 1]

    x = wl[sel]
    y = power_lin[sel]

    # polynomial fit in dB
    a, b, c = np.polyfit(x, y, 2)
    wl_vertex = -b / (2 * a)

    return wl_vertex, np.argmin(np.abs(wl_vertex - wl))


def _mzi_er_at_bandwidth(wavelength_m, power_dB, envelope_dB, idx_p, xp, dip_bdw_m=1e-9):
    """
    For each dip, calculate the extinction ratio (ER) at a given bandwidth (
    dip_bdw-m)
    Args:
        wavelength_m (numpy.ndarray): wavelength array in meters
        power_dB (numpy.ndarray): spectral power in dB
        envelope_dB (numpy.ndarray): spectral envelope in dB
        idx_p (numpy.ndarray): dip array indices
        xp (numpy.ndarray): dip wavelengths
        dip_bdw_m (float): bandwidth at which ER will be obtained

    Returns:
        er_bdw (numpy.ndarray): ER at the specified bandwidth
    """
    if len(idx_p) == 0:
        print("No peaks found in the spectrum.")
        return []

    # get wavelength points @ dip_bdw
    idx1 = [_get_nearest_value(wavelength_m, v)[0] for v in xp - dip_bdw_m / 2]
    idx2 = [_get_nearest_value(wavelength_m, v)[0] for v in xp + dip_bdw_m / 2]

    # get power points @ dip_bdw and mean value
    p1 = power_dB[np.asarray(idx1)]
    p2 = power_dB[np.asarray(idx2)]
    pm = (p1 + p2) / 2

    # get ER @ dip_bdw
    er_bdw = list(np.abs(pm - envelope_dB[idx_p]))

    return er_bdw


def _get_nearest_value(array, value):
    """
    index and value of `array` closest to `value`.
    Removes nan from array before finding nearest value

    Args:
        array (list, tuple, numpy.ndarray): Input array
        value (float): Specified value

    Returns:
        tuple:
            idx, array[idx]
    """
    array = np.asarray(array)
    array = array[~np.isnan(array)]
    if not len(array):
        idx = 0
        value = np.nan
    else:
        idx = (abs(array - value)).argmin()
        value = array[idx]

    return idx, value


def _select_peaks_with_known_fsr(
    x: np.ndarray,
    y: np.ndarray,
    peaks0: np.ndarray,
    fsr: float = 0.79,
) -> np.ndarray:
    """
    Choose the tallest peak in +/- 0.9 * FSR interval
    """
    if (len(peaks0) == 0) or (np.isnan(fsr)):
        return np.array([])

    tall_peaks = []
    for p in peaks0:
        neighbors = [n for n in peaks0 if x[p] - 0.9 * fsr < x[n] < x[p] + 0.9 * fsr]
        if p == neighbors[np.argmax(y[neighbors])]:
            tall_peaks.append(p)

    return np.sort(tall_peaks)


def _select_peaks_with_polyfit(
    x: np.ndarray,
    peaks0: np.ndarray,
    selected_peaks: np.ndarray,
):
    """
    Select closest peaks to the 2nd-order polynomial fit.
    """
    x_tall = x[selected_peaks]  # tall peak frequencies
    diffs = np.diff(x_tall)
    spacings = np.round(diffs / np.median(diffs)).astype(int)
    orders = np.insert(np.cumsum(spacings), 0, 0)  # estimated mode order of the tall peaks
    coeffs = np.polyfit(orders, x_tall, 2)

    new_selected_peaks = [peaks0[np.argmin(np.abs(x[peaks0] - np.polyval(coeffs, order)))] for order in np.arange(orders[-1] + 1)]

    if np.array_equal(new_selected_peaks, selected_peaks):
        return new_selected_peaks
    else:
        return _select_peaks_with_polyfit(x, peaks0, new_selected_peaks)


def _find_peak_of_interest(
    result: dict,
    target_wl_m: float = SIGNAL_WAVELENGTH_NM * 1e-9,
    side: str = "blue",
) -> tuple[float, float]:
    """
    Find the peak of interest, which is the closest peak to the target wavelength.
    """
    target_Hz = C_MPS / target_wl_m
    peaks_Hz = C_MPS / result.get("wavelength_m")[::-1]

    candidates = (
        np.where(peaks_Hz >= target_Hz)[0]
        if side == "blue"
        else np.where(peaks_Hz <= target_Hz)[0]
        if side == "red"
        else np.arange(len(peaks_Hz))
    )

    if len(candidates) == 0:
        print(f"No peaks found in the {side} side of the target wavelength {target_wl_m * 1e9} nm.")
        return np.nan, np.nan
    elif len(candidates) == 1:
        return C_MPS / peaks_Hz[candidates[0]], np.nan

    fsrs_THz = result.get("fsr_THz_at_signal_wl")
    closest_Hz = peaks_Hz[np.argmin(abs(peaks_Hz - target_Hz))]
    closest_Hz_side = peaks_Hz[candidates[np.argmin(abs(peaks_Hz[candidates] - target_Hz))]]
    fsr_Hz = fsrs_THz[candidates[np.argmin(abs(peaks_Hz[candidates] - target_Hz))]] * 1e12
    closest_Hz_wrapped = closest_Hz_side - np.sign(closest_Hz_side - target_Hz) * (abs(closest_Hz_side - target_Hz) // fsr_Hz) * fsr_Hz

    return C_MPS / closest_Hz, C_MPS / closest_Hz_wrapped


# TODO: fix 'bandwidth_m', 'er_dB', 'er_at_bandwidth_dB' for mid=18316386
def _format_fom(
    results: dict,
    info: dict,
) -> dict:
    """
    Format the FOM (AnalysisFunctionOutput.output).
    """
    fom = {
        # individual peak level
        "optical_in": [],
        "optical_out": [],
        "wavelength_m": [],
        "optical_power_dBm": [],
        "fsr_m": [],
        "bandwidth_m": [],
        "er_dB": [],
        "er_at_bandwidth_dB": [],
        # optical io level
        "fsr_THz_at_signal_wl": [],
        "is_periodic": [],
        "fsr_iqr_norm": [],
        "wavelength_polyfit_r2": [],
        "missing_wavelength_m": [],
        "outlier_wavelength_m": [],
        # measurement level
        "peakfind_wavelength_m": [],
        "peakfind_wavelength_m_wrapped": [],
    }
    peak_find_wavelength_m_all = []
    peak_find_wavelength_m_wrapped_all = []
    for io, result in results.items():
        # individual peak level
        fom["optical_in"].extend(result.get("optical_in"))
        fom["optical_out"].extend(result.get("optical_out"))
        fom["wavelength_m"].extend(result.get("wavelength_m").tolist())
        fom["optical_power_dBm"].extend(result.get("optical_power_dBm").tolist())
        fom["fsr_m"].extend(result.get("fsr_m").tolist())
        fom["bandwidth_m"].extend(result.get("bandwidth_m", []))
        fom["er_dB"].extend(result.get("er_dB", []))
        fom["er_at_bandwidth_dB"].extend(result.get("er_at_bandwidth_dB", []))
        # optical io level
        fom["fsr_THz_at_signal_wl"].extend(result.get("fsr_THz_at_signal_wl"))
        fom["is_periodic"].append(result.get("is_periodic"))
        fom["fsr_iqr_norm"].append(result.get("iqr_norm"))
        fom["wavelength_polyfit_r2"].append(result.get("r_squared"))
        missing_wavelength_m = result.get("missing_wavelength_m")
        missing_wavelength_m = missing_wavelength_m[~np.isnan(missing_wavelength_m)]
        fom["missing_wavelength_m"].append(missing_wavelength_m.tolist())
        fom["outlier_wavelength_m"].append(result.get("outlier_wavelength_m").tolist())
        peak_find_wavelength_m_all.append(result.get("peakfind_wavelength_m"))
        peak_find_wavelength_m_wrapped_all.append(result.get("peakfind_wavelength_m_wrapped"))

    side = info.get("side")
    target_wl_m = info.get("target_wl_m") + info.get("cryo_shift_nm") * 1e-9
    fom["peakfind_wavelength_m"] = float(peak_find_wavelength_m_all[np.argmin(abs(np.asarray(peak_find_wavelength_m_all) - target_wl_m))])
    fom["peakfind_wavelength_m_wrapped"] = float(
        max(peak_find_wavelength_m_wrapped_all)
        if side == "blue"
        else min(peak_find_wavelength_m_wrapped_all)
        if side == "red"
        else peak_find_wavelength_m_wrapped_all[np.argmin(abs(np.asarray(peak_find_wavelength_m_wrapped_all) - target_wl_m))]
    )

    return fom


def _plot_summary(
    results: dict,
    info: dict,
) -> plt.figure:
    """
    Plot the summary of the peak finder.
    Spectrum (dBm), peaks, missing peaks, outliers, envelope, antipeaks
    """
    fig, _ = plt.subplots(figsize=(9, 6))
    markersize = 50

    for i, (io, result) in enumerate(results.items()):
        wlen = result.get("x") * 1e9
        pwr_dBm = result.get("y")
        peaks = result.get("peaks")
        # peaks_outlier = peaks[result.get('peak_outlier')]
        outliers = result.get("outlier_wavelength_m")
        peaks_outlier = [np.argmin(np.abs(wlen - outlier * 1e9)) for outlier in outliers]
        peaks_good = peaks[~np.isin(peaks, peaks_outlier)]

        # plot spectrum and mark peaks
        plt.plot(wlen, pwr_dBm, color=cc.glasbey_hv[i], zorder=1, label=io)
        plt.scatter(wlen[peaks_good], pwr_dBm[peaks_good], color=cc.glasbey_hv[i], marker="o", s=markersize, edgecolor="k", zorder=2)

        # mark outliers
        # plt.scatter(wlen[peaks_outlier], pwr_dBm[peaks_outlier],
        #             color=cc.glasbey_hv[i], edgecolor='gray', marker='o', s=markersize, zorder=2, alpha=0.5)

        # mark missing peaks
        # x_missing = result.get('missing_wavelength_m', np.asarray([np.nan])) * 1e9
        # y_missing = np.asarray([pwr_dBm[_get_nearest_value(wlen, xm)[0]] for xm in x_missing])
        # plt.scatter(x_missing, y_missing, color=cc.glasbey_hv[i], marker='o', edgecolor='gray', s=markersize, alpha=0.5, zorder=2)

        # mark anti-peaks
        if result.get("y_env") is not None:
            y_env = result.get("y_env")
            plt.scatter(wlen[peaks_good], y_env[peaks_good], color=cc.glasbey_hv[i], marker="x", s=markersize, zorder=1)

    plt.title(f"Notch finder\nMeasurement ID: {info['measurement_id']}")
    plt.xlabel("Wavelength (nm)")
    plt.ylabel("Optical Power (dBm)")
    plt.grid()
    plt.legend(loc="lower left")
    # plt.legend(loc="upper right")
    plt.tight_layout()
    plt.close()

    return fig


def _plot_supplementary(
    results: dict,
    info: dict,
) -> dict[plt.figure]:
    """
    Plot the individual spectra and return as a dictionary of figures.
    """
    figs = {}

    for i, (io, result) in enumerate(results.items()):
        wlen = result.get("x") * 1e9
        pwr_dBm = result.get("y")
        peaks = result.get("peaks")
        # peaks_outlier = peaks[result.get('peak_outlier')]
        outliers = result.get("outlier_wavelength_m")
        peaks_outlier = [np.argmin(np.abs(wlen - outlier * 1e9)) for outlier in outliers]
        peaks_good = peaks[~np.isin(peaks, peaks_outlier)]

        if result.get("method") == "min":
            fig, ax = plt.subplots(figsize=(12, 6))

            # plot spectrum and mark peaks
            plt.plot(wlen, pwr_dBm, color=cc.glasbey_hv[i], zorder=1)
            plt.scatter(
                wlen[peaks_good], pwr_dBm[peaks_good] - 2, color=cc.glasbey_hv[i], marker="^", edgecolor="k", zorder=2, label="peaks"
            )
            plt.scatter(
                wlen[peaks_outlier],
                pwr_dBm[peaks_outlier] - 2,
                color=cc.glasbey_hv[i],
                edgecolor="gray",
                marker="^",
                zorder=2,
                alpha=0.5,
                label="outliers",
            )

            # mark missing peaks
            x_missing = result.get("missing_wavelength_m", np.asarray([np.nan])) * 1e9
            y_missing = np.asarray([pwr_dBm[_get_nearest_value(wlen, xm)[0]] for xm in x_missing])
            plt.scatter(
                x_missing, y_missing - 2, color=cc.glasbey_hv[i], marker="o", edgecolor="gray", alpha=0.5, zorder=2, label="missing peaks"
            )

            # mark anti-peaks
            if result.get("y_env") is not None:
                y_env = result.get("y_env")
                plt.plot(wlen, y_env, color=cc.glasbey_hv[i], linestyle="--", zorder=1, label="envelope")
                plt.scatter(wlen[peaks_good], y_env[peaks_good], color=cc.glasbey_hv[i], marker="x", zorder=1, label="ER")
                plt.scatter(wlen[peaks_outlier], y_env[peaks_outlier], color=cc.glasbey_hv[i], marker="x", zorder=1, alpha=0.5, label="ER")

            plt.title(f"Notch finder on ID: {info['measurement_id']}\nOptical I/O: {io} (method: {result.get('method')})")
            plt.ylabel("Optical Power (dBm)")

        elif result.get("method") == "curvature":
            fig, axs = plt.subplots(2, 1, figsize=(12, 6))
            plt.suptitle(f"Notch finder on ID: {info['measurement_id']}\nOptical I/O: {io} (method: {result.get('method')})")

            curv = result.get("curv")

            # plot spectrum and mark peaks
            axs[0].plot(wlen, pwr_dBm, color=cc.glasbey_hv[i], zorder=1, label=io)
            axs[0].scatter(
                wlen[peaks_good], pwr_dBm[peaks_good] - 2, color=cc.glasbey_hv[i], marker="^", edgecolor="k", zorder=2, label="peaks"
            )
            axs[0].scatter(
                wlen[peaks_outlier],
                pwr_dBm[peaks_outlier] - 2,
                color=cc.glasbey_hv[i],
                edgecolor="gray",
                marker="^",
                zorder=2,
                alpha=0.5,
                label="outliers",
            )
            # mark missing peaks
            x_missing = result.get("missing_wavelength_m", np.asarray([np.nan])) * 1e9
            y_missing = np.asarray([pwr_dBm[_get_nearest_value(wlen, xm)[0]] for xm in x_missing])
            y_missing_curv = np.asarray([curv[_get_nearest_value(wlen, xm)[0]] for xm in x_missing])
            axs[0].scatter(
                x_missing, y_missing - 2, color=cc.glasbey_hv[i], marker="o", edgecolor="gray", alpha=0.5, zorder=2, label="missing peaks"
            )
            axs[0].set_ylabel("Optical Power (dBm)")

            # plot curvature and mark peaks
            axs[1].plot(wlen, curv, color=cc.glasbey_hv[i], zorder=1, label=io)
            axs[1].scatter(
                wlen[peaks_good], curv[peaks_good] + 0.2, color=cc.glasbey_hv[i], marker="v", edgecolor="k", zorder=2, label="peaks"
            )
            axs[1].scatter(
                wlen[peaks_outlier],
                curv[peaks_outlier] + 0.2,
                color=cc.glasbey_hv[i],
                edgecolor="gray",
                marker="v",
                zorder=2,
                alpha=0.5,
                label="outliers",
            )
            axs[1].scatter(
                x_missing,
                y_missing_curv + 0.2,
                color=cc.glasbey_hv[i],
                marker="o",
                edgecolor="gray",
                alpha=0.5,
                zorder=2,
                label="missing peaks",
            )
            axs[1].set_ylabel("Optical Power (dBm)")
            axs[1].set_ylabel("Curvature")

        for ax in fig.axes:
            # mark target wavelength and nearest peak
            ax.axvline(info["target_wl_m"] * 1e9, color="k", linestyle="--", alpha=0.5, label="target")
            ax.axvline(info["target_wl_m"] * 1e9 + info["cryo_shift_nm"], color="k", linestyle="--", label="target (cryo)")
            ax.axvline(result.get("peakfind_wavelength_m") * 1e9, color="b", linestyle="--", alpha=0.5, label="nearest")
            ax.axvline(result.get("peakfind_wavelength_m_wrapped") * 1e9, color="b", linestyle="--", label="nearest (wrapped)")
            ax.legend(loc="lower left")
            # ax.legend(loc='upper right')
            ax.grid()
            ax.set_xlabel("Wavelength (nm)")
            # ax.set_xlim(1560.2, 1560.8)

        plt.tight_layout()
        plt.close()
        figs[f"Optical_IO_{io}"] = fig

    return figs


if __name__ == "__main__":
    measurement_id = 12663996
    results = peak_finder_v2(measurement_id)
    print(results.output)
