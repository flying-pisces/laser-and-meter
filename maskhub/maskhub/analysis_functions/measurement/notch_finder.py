from maskhub import models
from maskhub.analysis_functions.utils.conversion import dnm_to_dTHz
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.constants import C_MPS, SIGNAL_WAVELENGTH_NM
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.resonances import (
    check_resonance_periodicity,
    find_missing_resonances,
    fsr_from_resonances,
)

import pandas as pd
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.signal import find_peaks
import matplotlib.pyplot as plt
import colorcet as cc


def notch_finder(
        measurement_id: int,
        min_wavelength_m: float = None,
        max_wavelength_m: float = None,
        noise_floor_dBm: float = -100,
        io_of_interest: list[tuple[int, int]] = None,
        peak_finding_method: str = None,
        smoothing_nm: list[float] = [0.02, 0.1],
        peak_noise_ratio_threshold: float = 15,
        prominence_factor: float = 3.0,
        height_factor: float = 2.0,
        width_nm_lim: tuple[int, int] = (0.02, 4),
        min_fsr_THz: float = 0.2,
        target_wl_nm: float = SIGNAL_WAVELENGTH_NM,
        cryo_shift_nm: float = 2.3,
        side: str = 'blue',
):
    """
    Find notches in the spectrum from its 2nd derivatives (curvature).

    Args:
        measurement_id: Measurement id.
        min_wavelength_m: Minimum wavelength domain in meters.
        max_wavelength_m: Maximum wavelength domain in meters.
        noise_floor_dBm: Noise floor in dBm. Remove datapoints below this value and interpolate.
        io_of_interest: List of input and output port combinations to analyze. If None, analyze all.
        peak_finding_method: Method to use for peak finding. If None, determine based on 2nd derivative. (not implemented)
        smoothing_nm: Smoothing factor in nm (gaussian sigma).
        peak_noise_ratio_threshold: Threshold of peak/noise ratio to determine which peak finding method to use.
        prominence_factor: Prominence factor for peak detection.
        height_factor: Height factor for peak detection.
        width_nm_lim: Width limit in nm for peak detection.
        min_fsr_THz: Minimum FSR in THz to filter out peaks.
        target_wl_nm: Target wavelength in nm.
        cryo_shift_nm: Cryogenic shift in nm.
        side: Which side of the target wavelength to find the nearest peak. Options are 'blue', 'red', or 'closest'. Default is 'blue'.

    Returns:
        The analysis output of the measurement id.
        Metadata of the analyzed spectra.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'optical_in': list[int],                                # Optical input port
                'optical_out': list[int],                               # Optical output port
                'wavelength_m': list[float],                            # Peak wavelengths in meters
                'optical_power_dBm': list[float],                       # Peak optical powers in dBm
                'fsr_m': list[float],                                   # Free spectral range in meters
                'fsr_THz_at_signal_wl': list[float],                    # Free spectral range in THz at signal wavelength
                'is_periodic': list[int],                               # Whether the peaks are periodic (True/False)
                'fsr_iqr_norm': list[float],                            # normalized IQR of FSR ((q3 - q1) / q2)
                'wavelength_polyfit_r2': list[float],                   # R-squared of resonance polyfit
                'number_of_missing_resonances': list[int],              # Number of missing resonances
                'missing_resonances_wavelength_m': list[list[float]],   # Wavelengths of missing resonances
                'peakfind_wavelength_m': list[float],                   # Closest peak to the target wavelength in meters
                'peakfind_wavelength_m_wrapped': list[float],           # Wrapped closest peak to the target wavelength in meters
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """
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

    method = _choose_peak_finding_method(
        df_grouped,
        smoothing_nm=smoothing_nm,
        peak_noise_ratio_threshold=peak_noise_ratio_threshold,
    ) if peak_finding_method is None else peak_finding_method

    if io_of_interest is None:
        io_of_interest = list(df_grouped.groups.keys())

    results = {o_io: {} for o_io in io_of_interest}
    for o_io in io_of_interest:
        df = df_grouped.get_group(o_io).copy()

        result = _run_peak_finder(
            df,
            method,
            smoothing_nm=smoothing_nm,
            prominence_factor=prominence_factor,
            height_factor=height_factor,
            width_nm_lim=width_nm_lim,
            min_fsr_THz=min_fsr_THz,
        )
        freq = result.get('freq')
        wlen_m = C_MPS / freq * 1e-12
        resonances_m = wlen_m[result['peaks_selected']][::-1]
        result['iqr_norm'], result['r_squared'], result['is_periodic'] = check_resonance_periodicity(resonances_m)
        result['resonances_m'] = resonances_m
        result['missing_resonances_m'] = (
            find_missing_resonances(resonances_m) if result['is_periodic'] else np.array([np.nan])
        )
        result['fsr_m'] = np.insert(np.diff(result['resonances_m']).astype(object), 0, None) if len(result['resonances_m']) else []
        result['nearest_nm'], result['nearest_wrapped_nm'] = _find_peak_of_interest(
            result,
            target_wl_nm=target_wl_nm+cryo_shift_nm,
            side=side,
        )

        results[o_io] = result

    info = {
        'measurement_id': measurement_id,
        'target_wl_nm': target_wl_nm,
        'cryo_shift_nm': cryo_shift_nm,
    }

    fom = _format_fom(results)
    fig_summary = _plot_summary(results, info)
    figs_individual = _plot_individual(results, info)

    # return results, fom
    return AnalysisFunctionOutput(
        output=fom,
        summary_plot=matplotlib_fig_to_png(fig_summary),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(figs_individual),
        measurement_id=measurement_id,
    )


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
    # 1. limit wavelength range
    df = df[df['wavelength_m'] >= min_wavelength_m] if min_wavelength_m is not None else df
    df = df[df['wavelength_m'] <= max_wavelength_m] if max_wavelength_m is not None else df
    df = df.reset_index(drop=True)

    # 2. drop points below noise floor and interpolate
    df['optical_power_dBm'] = (
        df['optical_power_dBm'].where(df['optical_power_dBm'] > noise_floor_dBm)
        .interpolate(method='linear', limit_direction='both')
    ) if noise_floor_dBm is not None else df['optical_power_dBm']

    # 3. add optical_power_mW
    df['optical_power_mW'] = 10 ** (df['optical_power_dBm'] / 10)
    df['wavelength_nm'] = df['wavelength_m'] * 1e9
    df['frequency_Hz'] = C_MPS / df['wavelength_m']
    df['frequency_THz'] = df['frequency_Hz'] * 1e-12

    return df


def _calculate_curvature(
        df: pd.DataFrame,
        smoothing_nm: list[float] = [0.02, 0.1],
) -> np.ndarray:
    """
    Calculate the curvature.
    Define uniform frequency grid and interpolate optical power on it to ensure accuracy.
    - * Note that the curvature is defined on the new frequency grid * -
    """
    df = df.sort_values(by='frequency_THz', ascending=True).reset_index(drop=True)
    freq_raw = df['frequency_THz']
    pwr_raw = df['optical_power_mW']

    # interpolate optical power on equally spaced frequency grid
    freq = np.linspace(freq_raw.min(), freq_raw.max(), len(freq_raw))
    pwr = np.interp(freq, freq_raw, pwr_raw)

    # calculate curvature
    smoothing_pts = dnm_to_dTHz(np.array(smoothing_nm)) / np.median(np.diff(freq))
    grad = np.gradient(gaussian_filter(pwr, sigma=smoothing_pts[0]), freq)
    curv = np.gradient(gaussian_filter(grad, sigma=smoothing_pts[1]), freq)

    return curv / np.max(np.abs(curv))


def _get_noise_level_ratio(
        y: np.ndarray,
        min_rank: float = 10,
        max_rank: float = 90,
) -> float:
    """
    Get the peak/noise-level ratio.
    """
    tallest = np.max(y)
    noise_level = np.std(y[
        (y > np.percentile(y, min_rank)) &
        (y < np.percentile(y, max_rank))
    ])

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
            if method == 'curvature':
                return 'curvature'  # if any of the group has prominent peaks, return 'curvature'
        return 'min'  # if all methods are not 'curvature', return 'min'

    elif type(df).__name__ == "DataFrame":
        curv = _calculate_curvature(df, smoothing_nm=smoothing_nm)
        _, peak_noise_ratio = _get_noise_level_ratio(curv)

        if peak_noise_ratio > peak_noise_ratio_threshold:
            return 'curvature'
        else:
            return 'min'


def _run_peak_finder(
        df: pd.DataFrame,
        method: str,
        smoothing_nm: list[float],
        min_fsr_THz: float,
        prominence_factor: float = 3.0,
        height_factor: float = 1.5,
        width_nm_lim: tuple[int, int] = (0.02, 2),
) -> dict:
    """
    Run the peak finder based on the specified method.
    """
    if method == 'curvature':
        return _find_peaks_by_curvature(
            df,
            smoothing_nm=smoothing_nm,
            prominence_factor=prominence_factor,
            min_fsr_THz=min_fsr_THz,
            height_factor=height_factor,
            width_nm_lim=width_nm_lim,
        )
    elif method == 'min':
        return _find_peaks_by_min_value(df)
    else:
        raise ValueError(f"Invalid peak finding method: {method}. Please choose from 'curvature' or 'min'.")


def _find_peaks_by_curvature(
        df: pd.DataFrame,
        smoothing_nm: list[float],
        min_fsr_THz: float,
        prominence_factor: float,
        height_factor: float,
        width_nm_lim: tuple[int, int],
) -> dict:
    """
    Find peaks by curvature.
    """
    # ------------------------------------------------------------
    # 0. Helper function
    # ------------------------------------------------------------
    def _estimate_fsr(x, y) -> float:
        """
        Estimate FSR.
        * Protocol:
            1. Calculate autocorrelation of y
            2. Find n-tallest peaks in autocorrelation
            3. Estimate FSR as the median of the differences between the tallest peaks
        """
        autocorr = np.correlate(y, y, mode='full')
        autocorr = autocorr[autocorr.size // 2:]
        distance = min_fsr_THz / np.median(np.diff(x))
        peaks, _ = find_peaks(autocorr, distance=distance)
        tallest_peaks = [0]
        tallest_peaks.extend(peaks[np.argsort(autocorr[peaks])[-7:]])
        tallest_peaks.sort()

        estimated_fsr = np.median(np.diff(x[tallest_peaks]))

        return estimated_fsr

    def _refine_peaks(peaks, y, pts: tuple[int, int] = (10, 50)):
        """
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
                    dp += 5

        return new_peaks

    # ------------------------------------------------------------
    # 1. Find all peaks in curvature
    # ------------------------------------------------------------
    freq = np.linspace(df['frequency_THz'].min(), df['frequency_THz'].max(), len(df['frequency_THz']))
    pwr = np.interp(freq, df['frequency_THz'][::-1], df['optical_power_mW'][::-1])
    curv = _calculate_curvature(df, smoothing_nm=smoothing_nm)
    noise_level, _ = _get_noise_level_ratio(curv)
    # width_lim = dnm_to_dTHz(np.array(width_nm_lim)) / np.median(np.diff(freq))

    peaks, _ = find_peaks(
        curv,
        height=height_factor * noise_level,
        prominence=prominence_factor * noise_level,
        # width=width_lim,
    )  # all peaks in curvature
    smoothing_pts = dnm_to_dTHz(np.array(smoothing_nm)) / np.median(np.diff(freq))
    peaks = _refine_peaks(peaks, pwr, pts=(1, int(2 * smoothing_pts[1])))

    # ------------------------------------------------------------
    # 2. Estimate FSR and select peaks with the estimated FSR
    # ------------------------------------------------------------
    estimated_fsr_THz = _estimate_fsr(freq, curv)
    peaks_selected = _select_peaks_with_known_fsr(freq, curv, peaks, fsr=estimated_fsr_THz)

    return {
        'freq': freq,  # equally spaced frequency grid
        'pwr': pwr,  # interpolated optical power
        'curv': curv,  # curvature
        'peaks': peaks,  # all peaks in curvature
        'peaks_selected': peaks_selected,  # peaks selected by FSR
    }


def _select_peaks_with_known_fsr(
    x: np.ndarray,
    y: np.ndarray,
    peaks0: np.ndarray,
    fsr: float = 0.79,
) -> np.ndarray:
    """
    Filter out peaks by known FSR.
    """
    if len(peaks0) == 0:
        return []

    peaks_selected = []
    for p in peaks0:
        neighbors = [n for n in peaks0 if x[p] - 0.9*fsr < x[n] < x[p] + 0.9*fsr]
        if p == neighbors[np.argmax(y[neighbors])]:
            peaks_selected.append(p)

    return np.sort(np.array(peaks_selected))


def _find_peaks_by_min_value(
        df: pd.DataFrame,
) -> dict:
    """
    Find peaks by minimum value.
    """
    raise NotImplementedError("Method 'min' is not implemented yet.")


def _find_peak_of_interest(
        result: dict,
        target_wl_nm: float = SIGNAL_WAVELENGTH_NM,
        side: str = 'blue',
) -> tuple[float, float]:
    """
    Find the peak of interest, which is the closest peak to the target wavelength.
    """
    if not result.get('is_periodic'):
        return None, None

    target_THz = C_MPS / target_wl_nm * 1e-3
    peaks_THz = C_MPS / result.get('resonances_m')[::-1] * 1e-12
    fsr_THz = np.median(np.diff(peaks_THz))

    candidates = (
        np.where(peaks_THz >= target_THz)[0] if side == 'blue'
        else np.where(peaks_THz <= target_THz)[0] if side == 'red'
        else np.arange(len(peaks_THz))
    )

    closest_THz_side = peaks_THz[candidates[np.argmin(abs(peaks_THz[candidates] - target_THz))]]
    closest_THz_wrapped = (
        closest_THz_side
        - np.sign(closest_THz_side - target_THz) * (abs(closest_THz_side - target_THz) // fsr_THz) * fsr_THz
    )

    return C_MPS / closest_THz_side * 1e-3, C_MPS / closest_THz_wrapped * 1e-3


def _format_fom(
    results: dict,
) -> dict:
    """
    Format the FOM (AnalysisFunctionOutput.output).
    """
    fom = {
        # individual peak level
        'optical_in': [],
        'optical_out': [],
        'wavelength_m': [],
        'optical_power_dBm': [],
        'fsr_m': [],
        # optical io level
        'fsr_THz_at_signal_wl': [],
        'is_periodic': [],
        'fsr_iqr_norm': [],
        'wavelength_polyfit_r2': [],
        'number_of_missing_resonances': [],
        'missing_resonances_wavelength_m': [],
        'peakfind_wavelength_m': [],
        'peakfind_wavelength_m_wrapped': [],
    }

    for io, result in results.items():
        # individual peak level
        fom['optical_in'].append([io[0]] * len(result.get('resonances_m')))
        fom['optical_out'].append([io[1]] * len(result.get('resonances_m')))
        fom['wavelength_m'].append(result.get('resonances_m').tolist())
        fom['optical_power_dBm'].append((10 * np.log10(result.get('pwr')[result.get('peaks_selected')])).tolist())
        # fom['fsr_m'].append(result.get('fsr_m').tolist() if len(result.get('fsr_m')) else None)
        fom['fsr_m'].append(result.get('fsr_m').tolist())
        # optical io level
        fom['fsr_THz_at_signal_wl'].append([fsr_from_resonances(result.get('resonances_m'))] * len(result.get('resonances_m')))
        fom['is_periodic'].append(result.get('is_periodic'))
        fom['fsr_iqr_norm'].append(result.get('iqr_norm'))
        fom['wavelength_polyfit_r2'].append(result.get('r_squared'))
        # fom['number_of_missing_resonances'].append(len(result.get('missing_resonances_m')))
        missing_wavelength_m = result.get('missing_resonances_m')
        missing_wavelength_m = missing_wavelength_m[~np.isnan(missing_wavelength_m)]
        fom['missing_resonances_wavelength_m'].append(missing_wavelength_m.tolist())
        fom['number_of_missing_resonances'].append(len(missing_wavelength_m))
        fom['peakfind_wavelength_m'].append(
            result.get('nearest_nm') * 1e-9 if result.get('nearest_nm') is not None else None)
        fom['peakfind_wavelength_m_wrapped'].append(
            result.get('nearest_wrapped_nm') * 1e-9 if result.get('nearest_wrapped_nm') is not None else None)

    return fom


def _plot_summary(
    results: dict,
    info: dict,
) -> plt.figure:
    """
    Plot the summary of the peak finder.
    """
    fig, ax = plt.subplots(figsize=(9, 6))

    for i, (io, result) in enumerate(results.items()):
        freq = result.get('freq')
        wlen = C_MPS / freq * 1e-3  # wavelength in nm
        pwr_dBm = 10 * np.log10(result.get('pwr'))
        peaks_selected = result.get('peaks_selected')

        ax.plot(wlen, pwr_dBm, color=cc.glasbey_hv[i], label=f"{io}")
        ax.scatter(
            wlen[peaks_selected], pwr_dBm[peaks_selected],
            color=cc.glasbey_hv[i], edgecolor='k',
            marker='o', zorder=2
        )

    ax.set_xlabel("Wavelength (nm)")
    ax.set_ylabel("Optical Power (dBm)")
    ax.legend()
    ax.grid()
    plt.title(f"Notch finder\nMeasurement ID: {info['measurement_id']}")
    plt.tight_layout()
    plt.close()

    return fig


def _plot_individual(
    results: dict,
    info: dict,
) -> dict[plt.figure]:
    """
    Plot the individual spectra and return as a dictionary of figures.
    """
    figs = {}

    for i, (io, result) in enumerate(results.items()):
        fig, axs = plt.subplots(2, 1, figsize=(9, 6))

        freq = result.get('freq')
        wlen = C_MPS / freq * 1e-3  # wavelength in nm
        pwr_dBm = 10 * np.log10(result.get('pwr'))
        curv = result.get('curv')
        peaks = [peak for peak in result.get('peaks') if peak not in result.get('peaks_selected')]
        peaks_selected = result.get('peaks_selected')
        # inserted_peaks = result.get('inserted_peaks')
        is_periodic = True if result.get('is_periodic') else False

        axs[0].plot(wlen, pwr_dBm, color=cc.glasbey_hv[i])
        axs[0].scatter(
            wlen[peaks], pwr_dBm[peaks],
            color=cc.glasbey_hv[i], marker='o', alpha=0.7, edgecolor='gray', zorder=2, label='false peaks'
        )
        axs[0].scatter(
            wlen[peaks_selected], pwr_dBm[peaks_selected] - 3,
            color=cc.glasbey_hv[i], edgecolor='k', marker='^', zorder=2, label='selected peaks'
        )
        # axs[0].scatter(
        #     wlen[inserted_peaks], pwr_dBm[inserted_peaks] - 3,
        #     color=cc.glasbey_hv[i], edgecolor='k', marker='^', zorder=2, alpha=0.5, label='inserted peaks'
        # )
        axs[0].set_xlabel("Wavelength (nm)")
        axs[0].set_ylabel("Optical Power (dBm)")

        axs[1].plot(wlen, curv, color=cc.glasbey_hv[i])
        axs[1].scatter(
            wlen[peaks], curv[peaks],
            color=cc.glasbey_hv[i], marker='o', alpha=0.7, edgecolor='gray', zorder=2, label='false peaks'
        )
        axs[1].scatter(
            wlen[peaks_selected], curv[peaks_selected] + 0.1,
            color=cc.glasbey_hv[i], edgecolor='k', marker='v', zorder=2, label='selected peaks'
        )
        # axs[1].scatter(
        #     wlen[inserted_peaks], curv[inserted_peaks] + 0.1,
        #     color=cc.glasbey_hv[i], edgecolor='k', marker='v', zorder=2, alpha=0.5, label='inserted peaks'
        # )
        axs[1].set_xlabel("Wavelength (nm)")
        axs[1].set_ylabel("Curvature")
        for ax in axs:
            if is_periodic:
                ax.axvline(x=info['target_wl_nm'], color='k', linestyle='--', alpha=0.5, label='target')
                ax.axvline(x=info['target_wl_nm'] + info['cryo_shift_nm'], color='k', linestyle='--', alpha=0.8, label='target (cryo)')
                ax.axvline(x=result.get('nearest_nm'), color='b', linestyle='--', alpha=0.5, label='nearest')
                ax.axvline(x=result.get('nearest_wrapped_nm'), color='b', linestyle='--', alpha=0.8, label='nearest (wrapped)')
            ax.grid()
            ax.legend()

        fig.suptitle(f"Measurement ID: {info['measurement_id']}\nOptical I/O: {io} (is periodic: {is_periodic})")

        figs[f"spectrum_{io[0]}_{io[1]}"] = fig
        fig.tight_layout()
        plt.close()

    return figs


if __name__ == "__main__":
    measurement_id = 12663996
    results = notch_finder(measurement_id)
    print(results.output)
