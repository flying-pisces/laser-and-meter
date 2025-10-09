from maskhub.analysis_functions.utils.constants import (
    C_MPS
)
import colorcet as cc
from typing import Optional
import numpy as np
import pandas as pd
from scipy.interpolate import interp1d
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    measurement_query,
)
from maskhub.analysis_functions.utils.resonances import fsr_from_resonances
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.resonances import (
    peak_detect,
    check_resonance_periodicity,
    # find_missing_resonances,
)
from matplotlib import pyplot as plt


def peak_finder(
    measurement_id: int,
    window_size_m: float = 3e-9,
    min_ER_dB: float = 3,
    std_factor: float = 0.5,
    dip_bdw_m: float = 6e-9,
    cell_name: Optional[str] = None,
    smooth_window_m: Optional[float] = None,
    min_wavelength_m: Optional[float] = None,
    max_wavelength_m: Optional[float] = None,
    noise_floor_dBm: Optional[float] = None,
    sampling_m: Optional[float] = None,
    target_wl_m: float = 1560.606e-9,
    cryo_shift: float = 2.3e-9,
    side: str = 'blue',
    refine_method: str = 'quadratic',
):
    """
    Find peaks in a spectrum using overlapping windows.

    Args:
        window_size_m (float): Window size in meters for peak detection. FSR/2 to near-FSR. Defaults to 3e-9.
        min_ER_dB (float): Minimum extinction ratio in dB. Defaults to 0.
        std_factor (float): Standard deviation factor for peak detection. Defaults to 0.5.
        dip_bdw_m (float): Bandwidth in meters for extinction ratio calculation. Defaults to 6e-9.
        cell_name (str, Optional): Cell name to run the analysis on. Defaults to None.
        smooth_window_m (float, optional): Smoothing window in meters. Defaults to None.
        min_wavelength_m (float, optional): Minimum wavelength in meters. Defaults to None.
        max_wavelength_m (float, optional): Maximum wavelength in meters. Defaults to None.
        noise_floor_dBm (float, optional): Noise floor in dBm below which data is replaced with nan. Defaults to None.
        sampling_m (float, optional): Sampling interval in meters to decimate data. Defaults to None.
        target_wl_m (float): wavelength where to find nearest peak for. Defaults to signal wavelength @ 1560.606e-9.
        cryo_shift (float): wavelength shift from RT to cryo in rings and AMZIs. Defaults to 2.3e-9.
        side (str): defines which side of the target_wl_m+cryo_shift to find the nearest peak for. Defaults to 'blue'.
        refine_method (str): method to refine the peak position. Options are 'quadratic' or None. Defaults to 'quadratic'.

    Returns:
        The analysis output of the measurement id.
        Metadata of the analyzed spectra.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'wavelength_m': list[float],            # Peak wavelengths in meters
                'optical_power_dBm': list[float],       # Peak optical powers in dBm
                'fsr_m': list[float],                   # Free spectral range in meters
                'er_dB': list[float],                   # Extinction ratio in dB
                'er_at_bandwidth_dB': list[float],      # Extinction ratio at bandwidth in dB
                'bandwidth_m': float,                   # Bandwidth in meters
                'fsr_THz_at_signal_wl': float           # Free spectral range in THz at signal wavelength
                'optical_in': int,                      # Optical input port
                'optical_out': int,                     # Optical output port
                'peakfind_wavelength_m': float,         # Closest peak to the target_wl_m+cryo_shift in m
                'peakfind_wavelength_m_wrapped': float, # Closest peak to the target_wl_m+cryo_shift depending on the
                 'side' condition. This value is wrapped so that it is within one FSR from target_wl_m+cryo_shift.
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'device_id': int,                       # Device ID
                'spectrum_foms': {
                    'optical_in': list[int],            # Optical input port
                    'optical_out': list[int],           # Optical output port
                    'average_power_dBm': list[float],   # Average power in dBm
                },
            }
    """
    # Ensure the measurement is of a valid type or cell
    if not _matches_type_and_cell(measurement_id, cell_name):
        raise LookupError(
            "No measurement of type Spectrum in the specified cell names."
        )

    measurement = models.Measurement.query.get(measurement_id)
    spectrum = measurement_to_dataframe(measurement)

    spectrum = _preprocess(
        spectrum,
        min_wavelength_m=min_wavelength_m,
        max_wavelength_m=max_wavelength_m,
        noise_floor_dBm=noise_floor_dBm,
        sampling_m=sampling_m,
    )

    # FOMs
    wavelength_m = []
    optical_power_dBm = []
    fsr_m = []
    er_dB = []
    er_at_bandwidth_dB = []
    bandwidth_m = []
    optical_in = []
    optical_out = []
    fsr_THz_at_signal_wl = []
    periodicity_check = []
    fsr_iqr_norm = []
    # number_of_peaks_inserted = []
    # inserted_peaks = []
    r2 = []

    # Meta
    average_power = (
        spectrum.groupby(["optical_in", "optical_out"])["optical_power_dBm"]
        .mean()
        .reset_index()
        .rename(columns={"optical_power_dBm": "average_power_dBm"})
        .to_dict(orient="list")
    )
    supplementary_plots = {}

    for i, (o_in, o_out) in enumerate(
        spectrum.groupby(["optical_in", "optical_out"]).groups.keys()
    ):
        io_spectrum = spectrum.query(
            "optical_in == @o_in and optical_out == @o_out"
        ).reset_index(drop=True)
        wl_m = io_spectrum["wavelength_m"].to_numpy()
        power_dB = io_spectrum["optical_power_dBm"].to_numpy()

        lookahead_pts = _verify_lookahead(wl_m, window_size_m)

        if smooth_window_m:
            # optional smoothening before detecting peaks
            power_s = _smoothen(wl_m, power_dB, smooth_window_m)
        else:
            power_s = np.copy(power_dB)

        # Find peak indices
        idx_p = peak_detect(power_s, "min", lookahead_pts, std_factor)

        # No peaks on this io
        if len(idx_p) == 0:
            continue
        else:
            # power and wavelength at peak
            yp_dB = power_s[idx_p]
            xp = wl_m[idx_p]

            # idx, pow and wlg at anti-peaks + envelope (before ER filter)
            envelope, _idx_ap, _xap, _yap = _envelope_and_antipeaks(
                idx_p, wl_m, power_s
            )

            # Filter peaks by Extinction Ratio
            idx_p, xp, yp_dB, erp_dB, envelope_dB = _filter_by_er(
                envelope, idx_p, xp, yp_dB, min_ER_dB
            )

            # refine peak positions by fitting a parabola
            if refine_method == 'quadratic':
                refined_xp = []
                for idx, er in zip(idx_p, erp_dB):
                    wl_ref = _quadratic_fit(
                        wl_m,
                        power_s,
                        envelope,
                        idx,
                        er_dB=er,
                    )
                    refined_xp.append(wl_ref)
                xp = np.array(refined_xp)

            # No peaks on this io above ER threshold
            if len(idx_p) == 0:
                continue

            er_bdw = _mzi_er_at_bandwidth(
                wl_m, power_s, envelope_dB, idx_p, xp, dip_bdw_m=dip_bdw_m
            )

            wavelength_m.extend(xp)
            optical_power_dBm.extend(yp_dB)
            fsr_m.extend(np.insert(np.diff(xp), 0, None) if len(xp) else [])
            er_dB.extend(erp_dB)
            fsr_THz_at_signal_wl.extend([fsr_from_resonances(xp)] * len(xp))
            er_at_bandwidth_dB.extend(er_bdw)
            bandwidth_m.extend([dip_bdw_m] * len(xp))
            optical_in.extend([o_in] * len(xp))
            optical_out.extend([o_out] * len(xp))

        # ------------------------------------------------------------
        # * Checklists
        # ------------------------------------------------------------
        iqr_norm, r_squared, is_periodic = check_resonance_periodicity(xp)
        # xp, inserted_wls = find_missing_resonances(xp)
        periodicity_check.append(is_periodic)
        fsr_iqr_norm.append(iqr_norm)
        # number_of_peaks_inserted.append(len(inserted_wls))
        # inserted_peaks.extend(inserted_wls if len(inserted_wls) > 0 else [None])
        r2.append(r_squared)

        supplementary_plots[f"spectrum_{o_in}_{o_out}"] = matplotlib_fig_to_png(
            _plot_individual_spectrum(
                spectrum,
                {
                    "wavelength_m": xp,
                    "optical_power_dBm": yp_dB,
                    "fsr_m": np.insert(np.diff(xp), 0, None) if len(xp) else [],
                    "er_dB": erp_dB,
                    "er_at_bandwidth_dB": er_bdw,
                    "bandwidth_m": [dip_bdw_m] * len(xp),
                    "fsr_THz_at_signal_wl": [fsr_from_resonances(xp)] * len(xp),
                    "optical_in": [o_in] * len(xp),
                    "optical_out": [o_out] * len(xp),
                },
                measurement_id,
                o_in,
                o_out,
                i,
                envelope,
                smooth_window_m,
                power_s,
            )
        )

    target_wl_cryo_m = target_wl_m + cryo_shift
    nearest = min(wavelength_m, key=lambda x: abs(x - target_wl_cryo_m))

    if side == 'None':
        adjusted_value = nearest
        nearest_index = wavelength_m.index(nearest)
        fsr_target_thz, _ = _find_nearest_non_none_value(fsr_THz_at_signal_wl, nearest_index)
        while abs(adjusted_value - target_wl_cryo_m) >= fsr_target_thz*1e12 * adjusted_value**2 / C_MPS:
            if adjusted_value > target_wl_cryo_m:
                adjusted_value -= fsr_target_thz*1e12 * adjusted_value**2 / C_MPS
            else:
                adjusted_value += fsr_target_thz*1e12 * adjusted_value**2 / C_MPS

    if side == 'blue':
        closest_smaller = None
        closest_smaller_index = -1
        for i, value in enumerate(wavelength_m):
            if value <= target_wl_cryo_m:
                if closest_smaller is None or target_wl_cryo_m - value < target_wl_cryo_m - closest_smaller:
                    closest_smaller = value
                    closest_smaller_index = i

        if closest_smaller is None:
            closest_smaller, adjusted_value, closest_smaller_index = None, None, -1  # No valid smaller value found

        adjusted_value = closest_smaller
        fsr_target_thz, _ = _find_nearest_non_none_value(fsr_THz_at_signal_wl, closest_smaller_index)
        while target_wl_cryo_m - adjusted_value >= fsr_target_thz*1e12 * adjusted_value ** 2 / C_MPS:
            adjusted_value += fsr_target_thz*1e12 * adjusted_value ** 2 / C_MPS
    if side == 'red':
        closest_larger = None
        closest_larger_index = -1
        for i, value in enumerate(wavelength_m):
            if value >= target_wl_cryo_m:
                if closest_larger is None or value - target_wl_cryo_m < closest_larger - target_wl_cryo_m:
                    closest_larger = value
                    closest_larger_index = i

        if closest_larger is None:
            closest_larger, adjusted_value, closest_larger_index = None, None, -1  # No valid smaller value found

        adjusted_value = closest_larger
        fsr_target_thz, _ = _find_nearest_non_none_value(fsr_THz_at_signal_wl, closest_larger_index)
        while adjusted_value - target_wl_cryo_m >= fsr_target_thz*1e12 * adjusted_value ** 2 / C_MPS:
            adjusted_value -= fsr_target_thz*1e12 * adjusted_value ** 2 / C_MPS

    peakfind_wavelength_m_wrapped = adjusted_value

    foms = {
        "wavelength_m": wavelength_m,
        "optical_power_dBm": optical_power_dBm,
        "fsr_m": [f if not np.isnan(f) else None for f in fsr_m],
        "er_dB": er_dB,
        "er_at_bandwidth_dB": er_at_bandwidth_dB,
        "bandwidth_m": bandwidth_m,
        "fsr_THz_at_signal_wl": fsr_THz_at_signal_wl,
        "optical_in": optical_in,
        "optical_out": optical_out,
        "peakfind_wavelength_m": nearest,
        "peakfind_wavelength_m_wrapped": peakfind_wavelength_m_wrapped,
    }

    summary_plot = matplotlib_fig_to_png(
        _plot_spectrum_peaks(
            spectrum,
            foms,
            measurement_id,
        )
    )

    return AnalysisFunctionOutput(
        output={
            **foms,
            "is_periodic": periodicity_check,
            "fsr_iqr_norm": fsr_iqr_norm,
            # "number_of_peaks_inserted": number_of_peaks_inserted,
            # "inserted_peak_wavelength_m": inserted_peaks,
            "wavelength_polyfit_r2": r2,
        },
        meta={
            "device_id": measurement.device.id,
            "spectrum_foms": average_power,
        },
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        measurement_id=measurement_id,
    )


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
        while left > 0 and all_idxs[left-1] == all_idxs[left]-1:
            left -= 1
        right = pos
        while right < len(all_idxs)-1 and all_idxs[right+1] == all_idxs[right]+1:
            right += 1
        sel = all_idxs[left:right+1]

    x = wl[sel]
    y = power_lin[sel]

    # polynomial fit in dB
    a, b, c = np.polyfit(x, y, 2)
    wl_vertex = -b / (2 * a)

    return wl_vertex


def _find_nearest_non_none_value(data, target_index):
    closest_index = None
    closest_distance = float('inf')  # Set to a large number

    for i, value in enumerate(data):
        # if value is not None:
        if not np.isnan(value):
            # Calculate the distance from the target index
            distance = abs(i - target_index)

            # Update if the distance is smaller than the previous closest distance
            if distance < closest_distance:
                closest_index = i
                closest_distance = distance

    # Return the closest value and its index
    return data[closest_index], closest_index if closest_index is not None else None


def _plot_spectrum_peaks(
    spectrum,
    foms,
    measurement_id,
):
    df = pd.DataFrame(foms)
    fig = plt.figure(figsize=(6.4, 4.8))
    io_pairs = spectrum.groupby(["optical_in", "optical_out"]).groups.keys()
    # Plot spectra
    for i, (o_in, o_out) in enumerate(io_pairs):
        io_spectrum = spectrum.query(
            "optical_in == @o_in and optical_out == @o_out"
        ).reset_index(drop=True)
        plt.plot(
            io_spectrum["wavelength_m"],
            io_spectrum["optical_power_dBm"],
            label=f"({o_in}, {o_out})",
            color=cc.glasbey_hv[i],
            zorder=1,
        )
    df["color"] = df.apply(
        lambda r: cc.glasbey_hv[
            list(io_pairs).index((r["optical_in"], r["optical_out"]))
        ],
        axis=1,
    )
    # Plot peaks
    plt.scatter(
        "wavelength_m",
        "optical_power_dBm",
        label="peak",
        c="color",
        marker="o",
        edgecolors="k",
        zorder=2,
        data=df,
    )
    df["er_optical_power_dBm"] = df["optical_power_dBm"] + df["er_dB"]
    # Plot ER
    plt.scatter(
        "wavelength_m",
        "er_optical_power_dBm",
        label="er",
        c="color",
        marker="x",
        zorder=2,
        data=df,
    )
    plt.title(f"Spectrum Peaks - {measurement_id}")
    plt.xlabel("Wavelength (m)")
    plt.ylabel("Optical Power (dBm)")
    plt.legend()
    plt.close()
    return fig


def _plot_individual_spectrum(
    spectrum,
    foms,
    measurement_id,
    optical_in,
    optical_out,
    i,
    envelope,
    smooth_window_m,
    power_s,
):
    df = pd.DataFrame(foms)
    fig = plt.figure(figsize=(6.4, 4.8))
    # Plot spectra
    io_spectrum = spectrum.query(
        "optical_in == @optical_in and optical_out == @optical_out"
    ).reset_index(drop=True)
    plt.plot(
        io_spectrum["wavelength_m"],
        io_spectrum["optical_power_dBm"],
        label=f"({optical_in}, {optical_out})",
        color=cc.glasbey_hv[i],
        zorder=1,
    )
    # Plot smoothed spectrum
    if smooth_window_m:
        plt.plot(
            io_spectrum["wavelength_m"],
            power_s,
            label="smoothed",
            color="k",
            linestyle="dashed",
            zorder=1.5,
        )
    # Plot envelope
    plt.plot(
        io_spectrum["wavelength_m"],
        envelope,
        label="envelope",
        color=cc.glasbey_hv[i],
        linestyle="dotted",
        zorder=1.75,
    )
    # Plot peaks
    plt.scatter(
        "wavelength_m",
        "optical_power_dBm",
        label="peak",
        color=cc.glasbey_hv[i],
        marker="o",
        edgecolors="k",
        zorder=2,
        data=df.query("optical_in == @optical_in and optical_out == @optical_out"),
    )
    df["er_optical_power_dBm"] = df["optical_power_dBm"] + df["er_dB"]
    # Plot ER
    plt.scatter(
        "wavelength_m",
        "er_optical_power_dBm",
        label="er",
        color=cc.glasbey_hv[i],
        marker="x",
        zorder=2,
        data=df.query("optical_in == @optical_in and optical_out == @optical_out"),
    )
    plt.title(
        f"Spectrum Peaks Supplement - {measurement_id} - ({optical_in}, {optical_out})"
    )
    plt.xlabel("Wavelength (m)")
    plt.ylabel("Optical Power (dBm)")
    plt.legend()
    plt.close()
    return fig


def _matches_type_and_cell(measurement_id: int, cell_name: Optional[str]) -> bool:
    query = measurement_query(
        measurement_id=measurement_id, cell_name=cell_name, measurement_type="Spectrum"
    )
    return True if query.one() else False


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

    return idx_p, xp, yp_dB, er_dB, envelope_dB


def _mzi_er_at_bandwidth(
    wavelength_m, power_dB, envelope_dB, idx_p, xp, dip_bdw_m=1e-9
):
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
        plot (dict): plot dictionary

    """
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


def _verify_lookahead(x, lookahead_x):
    """
    Utility function to obtain the number of points in an interval by allowing the user to
        specify the length of the interval (lookahead_x) in units of the initial array (x)
    Args:
        x (array): array for which lookahead interval must be determined
        lookahead_x (float): length of interval in units of x

    Returns:
        lookahead_pts (int)
    """
    lookahead_pts = int(lookahead_x / abs(np.mean(np.diff(x))))
    assert lookahead_pts != 0

    return lookahead_pts


def _smoothen(x, y, window_x):
    """
    Smoothen the signal 'y'. Corrects indices and completes missing edge
    points with linear interpolation.

    Args:
        x: array-like:
            x-axis of data to smooth on (e.g. wavelength)
        y: array-like:
            data to smooth on
        window_x: float:
            Smoothing window in units of x

    Returns:
        yi (np.ndarray): Array w/smoothed data. The A) beginning window_pts/2 points
            and B)ending window_pts/2 points are linearly interpolated
            values added at the beginning and end to preserve the same
            number of points as the original input array.
    """
    window_pts = int(window_x / abs(np.mean(np.diff(x))))
    # Can't smoothen if window_pts < 1
    if window_pts <= 1:
        return y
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


def _envelope_and_antipeaks(idx_p, wavelength_m, power_s):
    """
    Gets spectral envelope and anti-peaks (idx, x, y)
    """
    # index, power and wavelength at anti-peaks
    idx_ap, xap, yap = _antipeaks(wavelength_m, power_s, idx_p)

    # Envelope
    order = np.min([4, len(idx_ap) - 1])  # order of polynomial fit
    fit = np.polyfit(xap, yap, order)
    envelope = np.polyval(fit, wavelength_m)

    return envelope, idx_ap, xap, yap


def _preprocess(
    spectrum,
    min_wavelength_m=None,
    max_wavelength_m=None,
    noise_floor_dBm=None,
    sampling_m=None,
):
    # Limit range
    if min_wavelength_m or max_wavelength_m:
        min_wl = min_wavelength_m or spectrum["wavelength_m"].min()  # noqa
        max_wl = max_wavelength_m or spectrum["wavelength_m"].max()  # noqa
        spectrum = spectrum.query("@min_wl <= wavelength_m <= @max_wl").reset_index(
            drop=True
        )

    # Drop points below noise floor
    if noise_floor_dBm:
        spectrum = spectrum.query("optical_power_dBm > @noise_floor_dBm").reset_index(
            drop=True
        )

    # Drop -200 dBm points
    spectrum = spectrum.query("optical_power_dBm != -200").reset_index(drop=True)

    # Decimate spectrum
    if sampling_m:
        s0 = spectrum["wavelength_m"].diff().mean()
        dd = int(sampling_m / s0)
        spectrum = spectrum.iloc[::dd].reset_index(drop=True)

    return spectrum
