import numpy as np
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from typing import Dict
from itertools import combinations
import matplotlib.pyplot as plt
from scipy.signal import find_peaks
from scipy.ndimage import gaussian_filter
from scipy import optimize
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)


def _wrap_maskhub_data(dataset: pd.DataFrame) -> tuple:
    """keep the 3 column key data for spectrumIV processing

    Args:
        dataset (pd.DataFrame): [description]

    Returns:
        tuple: (
        tuning_powers (list with numbers),
        spectrum_wls(list of list),
        spectrum_powers(list of list)
    )
    The tuple will be sorted by tuning_powers
    """
    setpoint = -1

    spectrum_wls = []
    spectrum_powers = []
    tuning_powers = []

    if "optical_power_W" in dataset.keys():
        power = dataset["optical_power_W"]
    else:
        power = _dbm_to_watts(dataset["optical_power_dBm"])

    for wl, pwr, p, v, c in zip(
        dataset["wavelength_m"],
        power,
        dataset["setpoint_num"],
        dataset["voltage_V_2wire"],
        dataset["current_A_source"],
    ):
        if p != setpoint:
            tuning_powers.append(v * c)
            spectrum_wls.append([])
            spectrum_powers.append([])
            setpoint = p
        spectrum_wls[-1].append(wl)
        spectrum_powers[-1].append(pwr)

    if len(spectrum_wls[0]) == 1:
        spectrum_wls = spectrum_wls[0][0]
        spectrum_powers = [n[0] for n in spectrum_powers]

        mid = int(len(tuning_powers) / 2)
        tuning_powers[:mid] = [-1 * n for n in tuning_powers[:mid]]

    return _merge_sort_split_lists(tuning_powers, spectrum_wls, spectrum_powers)


def _merge_sort_split_lists(list1, list2, list3):
    # Merge the three lists into a DataFrame
    data = list(zip(list1, list2, list3))
    columns = ["col1", "col2", "col3"]
    df = pd.DataFrame(data, columns=columns)

    # Find the index of the last occurrence of a non-zero value in list1
    last_non_zero_index = df[df["col1"] != 0].index[-1]

    # Drop rows with 0 values from the last occurrence backwards
    df = df[df.index <= last_non_zero_index]

    # ZXR0905: Drop rows with ridiculous large negative values (to cover the 0V data taken before Sep)
    df = df[df["col1"] > -10]

    # Sort the DataFrame based on the values of the third list
    sorted_df = df.sort_values(by="col1")

    # Decompose the sorted DataFrame into a list of lists and transpose the rows and columns
    sorted_lists = tuple(sorted_df.T.values.tolist())

    return sorted_lists


def _dbm_to_watts(dbm_power):
    return np.power(10, dbm_power / 10) / 1000


def _construct_tuning_positions(fsr, peak_wls, start_wl, stop_wl):
    """construct lists of virtual peaks from FSR: when the peak is not observed, used the measured FSR to rebuild
    the peak, and find the first peak of each spectrum, put them in a list

    Args:
        fsr (float): calculated FSR
        peak_wls (list(list)): a bunch of founded peaks on each spectra
        start_wl (float): minimum wavelength on the spectra
        stop_wl (float): max wavelength on the spectra

    Returns:
        corrected_tuning_positions(list): a list of peak wavelength that track the movement of one peak in
    """

    virtual_peaks = []
    for wls in peak_wls:
        if len(wls) == 0:
            virtual_peaks.append([np.nan])
            continue
        res_freq = 3e8 / wls[0]
        stop_freq = 3e8 / start_wl
        start_freq = 3e8 / stop_wl
        n_start = np.ceil((start_freq - res_freq) / fsr)
        n_stop = np.floor((stop_freq - res_freq) / fsr)
        freq_list = []
        suspect_freqs = 3e8 / np.array(wls)
        for n in range(int(n_start), int(n_stop) + 1):
            expected_freq = res_freq + n * fsr
            if np.min(np.abs(suspect_freqs - expected_freq)) > fsr / 2:
                freq_list.append(expected_freq)
        new_peaks = np.append(wls, 3e8 / np.array(freq_list))
        new_peaks.sort()
        virtual_peaks.append(new_peaks)
    corrected_tuning_positions = [peak[0] for peak in virtual_peaks]

    # correct tuning positions to track the same peak
    for i in range(len(corrected_tuning_positions) - 1):
        f0 = 3e8 / corrected_tuning_positions[i]
        f1 = 3e8 / corrected_tuning_positions[i + 1]
        if not np.isnan(f0) and not np.isnan(f1):
            n_fsr = round((f1 - f0) / fsr)
            f1 = f1 - n_fsr * fsr
            corrected_tuning_positions[i + 1] = 3e8 / f1

    return corrected_tuning_positions


def _overlap_peaks_with_target_wl(tuning_positions, target_wl, fsr):
    # if last peak position is not above target wavelength, shift all resonances by
    # an appropriate number of FSRs
    if not np.isnan(fsr):
        p1 = np.nanmax(tuning_positions)
        n_fsr = 0
        while p1 <= target_wl:
            n_fsr = n_fsr + 1
            p1 = 3e8 / ((3e8 / p1) - fsr)
        new_tuning_positions = [
            3e8 / ((3e8 / p) - n_fsr * fsr) for p in tuning_positions
        ]
        if not np.nanmin(new_tuning_positions) < target_wl:
            print(
                "Could not reach target wavelength with the given tuner current range."
            )
            return np.array(new_tuning_positions)
        else:
            return np.array(new_tuning_positions)


def _find_minimum_power(peak_wls, fsr, tuning_efficiency, target_wavelength):
    # fill in missing resonances
    res_freq = 3e8 / peak_wls[0]
    n_start = -10
    n_stop = 10
    freq_list = []
    suspect_freqs = 3e8 / np.array(peak_wls)
    freq_list = list(suspect_freqs)
    for n in range(int(n_start), int(n_stop) + 1):
        expected_freq = res_freq + n * fsr
        if np.min(np.abs(suspect_freqs - expected_freq)) > fsr / 2:
            freq_list.append(expected_freq)
    new_peaks = 3e8 / np.array(freq_list)
    # find closest blue-shifted peak
    blue_peaks = [i for i in new_peaks if target_wavelength - i > 0]
    required_shift = target_wavelength - max(blue_peaks)  # meters
    required_power = required_shift / tuning_efficiency
    return required_shift, required_power


def _analyze_source_ring_spectrum(
    wavelength_m, power_W, background_W, **options
) -> Dict:
    """for spectrum taken at each wavelenght, get FOMs based on the given parameters

    Args:
        wavelength_m ([list]): a list of wavelength of the spectrum
        power_W ([list]): optical power output on each wavelength point
        background_W ([type]): optical power output of the 1st scan, used as background

    Returns:
        Dict:
            analysis['FSR_Hz'] = fsr_est
            analysis['peak_wavelengths_m'] = peaks_wl
            analysis['target_wavelength_m'] = target_wl
            analysis['spectrum_plot'] = spectrum_plot
    """
    #

    peak_prominence = options.get("peak_prominence", 0.2)
    sigma_wl_short = options.get("sigma_wl_short", 10e-12)
    expected_fsr = options.get("expected_fsr", 1.18e12)
    target_wl = options.get("target_wavelength", 1550.92e-9)
    plot_spectra = options.get("plot_spectra", False)

    wavelengths = np.array(wavelength_m)
    powers = np.array(power_W)
    background = np.array(background_W)

    analysis = dict()
    peaks_wl, fsr_est, success, spectrum_plot = _find_sfwms_resonances(
        wavelengths,
        powers,
        background,
        expected_fsr,
        target_wl,
        peak_prominence,
        sigma_wl_short,
        plot=plot_spectra,
    )

    if not success:
        fsr_est = np.nan
    analysis["FSR_Hz"] = fsr_est
    analysis["peak_wavelengths_m"] = peaks_wl
    analysis["target_wavelength_m"] = target_wl
    analysis["spectrum_plot"] = spectrum_plot

    return analysis


def _fsr_fit_func(fsr, res_freqs):
    sum_of_squares = 0
    for fi, fj in combinations(res_freqs, 2):
        n_fsr = np.round((fj - fi) / fsr)
        sum_of_squares += (fj - (fi + n_fsr * fsr)) ** 2

    return sum_of_squares


def _fit_fsr(res_wl, fsr_guess=None, show_errors=True):
    """get the fsr based on a list of res_wavelength

    Args:
        res_wl ([list]): resonant wavelength
        fsr_guess ([float]): initial starting point for the fitting. Defaults to None.
        show_errors (bool, optional): Defaults to True.

    Returns:fsr_opt.x[0], std, residuals, fsr_opt.success
        fsr_opt.x[0][float]: fitted results
        fsr_opt.success[bool]: successful or not
    """
    # initial guess for FSR
    res_freqs = 3e8 / res_wl
    if fsr_guess is None:
        f_fsr_raw = np.zeros(len(res_wl) - 1)
        for i in range(len(res_wl) - 1):
            f_fsr_raw[i] = res_freqs[i + 1] - res_freqs[i]
        fsr_guess = abs(
            np.median(f_fsr_raw)
        )  # assuming missing/spurious peaks are less common than actual peaks
        bounds = [(0, np.inf)]
    else:
        bounds = optimize.Bounds(0.9 * fsr_guess, 1.1 * fsr_guess)

    # find best fit spacing for FSR
    fsr_opt = optimize.minimize(
        _fsr_fit_func,
        [fsr_guess],
        args=(res_freqs,),
        bounds=bounds,
        tol=1e-8,
        method="L-BFGS-B",
    )

    sum_of_squares = _fsr_fit_func(fsr_opt.x, res_freqs)
    std = (sum_of_squares / len(res_freqs)) ** 0.5

    # back-calculate the most probable peak position
    residuals = np.zeros(len(res_freqs))
    for i in range(len(res_freqs)):
        k0 = res_freqs[i]
        for j in range(len(res_freqs)):
            n_fsr = np.round((res_freqs[j] - k0) / fsr_opt.x[0])
            residuals[i] = (
                residuals[i] + (res_freqs[j] - (k0 + n_fsr * fsr_opt.x[0])) ** 2
            )

    if not fsr_opt.success:
        print("estimate_fsr:warning: ", fsr_opt.message)

    return fsr_opt.x[0], std, residuals, fsr_opt.success


def _plot_spectrum(peaks_wl, wavelengths_m, smoothed):
    fig = plt.figure(figsize=(6.4, 4.8))
    for wl in peaks_wl:
        plt.axvline(1e9 * wl, c="r")
    plt.plot(1e9 * wavelengths_m, smoothed)
    plt.xlabel("wavelength (nm)")
    plt.ylabel("filtered transmission (arb.)")
    plt.close()
    return fig


def _find_sfwms_resonances(
    wavelengths_m,
    power_w,
    background_w,
    fsr,
    target_wl,
    peak_prominence,
    sigma_wl_short,
    plot=False,
):
    # filtered data
    delta_wl = abs(wavelengths_m[1] - wavelengths_m[0])
    span_short = round(sigma_wl_short / delta_wl)

    smoothed = gaussian_filter(power_w, span_short) / gaussian_filter(
        background_w, span_short
    )

    # we want to select maxima
    smoothed = -1 * smoothed

    # find peaks in normalized data
    peak_indices, peaks_properties = find_peaks(smoothed, prominence=peak_prominence)
    while len(peak_indices) < 2:
        peak_prominence -= 0.01
        peak_indices, peaks_properties = find_peaks(
            smoothed, prominence=peak_prominence
        )
    peaks_wl = np.array([wavelengths_m[p] for p in peak_indices])
    if len(peaks_wl) == 0:
        return [], np.nan, False
    res_peaks = peaks_wl

    if plot:
        spectrum_plot = _plot_spectrum(peaks_wl, wavelengths_m, smoothed)
    else:
        spectrum_plot = None

    # Find most likely resonant structure if fsr not supplied
    if len(res_peaks) > 2:
        fsr_opt, fsr_std, res, success = _fit_fsr(np.array(res_peaks), fsr_guess=fsr)
    else:  # number of resonances is <= 2, so no FSR calculation
        success = False
        fsr_opt = np.nan

    res_peaks = np.array(res_peaks).tolist()

    return res_peaks, fsr_opt, success, spectrum_plot


def _device_filter(measurement_id, cell_name_wildcard, device_design_wildcard):
    cell = (
        models.Measurement.query.join(models.Device)
        .join(models.Cell)
        .filter(models.Measurement.id == measurement_id)
        .one()
    )
    if cell_name_wildcard not in cell.device.cell.name:
        raise _WrongCellName("Analysis should not run on this cell name")
    if (
        device_design_wildcard
        not in cell.test_meta["device_design_metadata"]["device_metadata"]
    ):
        raise _WrongDesign("Analysis should only run on rings.")
    if "SpectrumIV" not in cell.test_meta["test_run"]["test_method"]:
        raise _WrongMethod("Analysis should only run on SpectrumIV.")
    return cell


class _WrongCellName(Exception):
    pass


class _WrongDesign(Exception):
    pass


class _WrongMethod(Exception):
    pass


def analyze_SFWMS_spectrumIV(
    measurement_id: int,
    target_wavelength_m: float = 1573e-9,
    expected_FSR_Hz: float = 5.9e11,
    plot_spectra: bool = True,
    cell_name_wildcard: str = "SFWMS_ADV_SRC",
    device_design_wildcard: str = "ring",
    min_dP: float = 1e-3,
) -> AnalysisFunctionOutput:
    """
    The main routine. Takes spectrumIV data by applying tuning power to the source and extracts FSR / peak position.

    Args:
        measurement_id (int): Measurement ID to run this function.
        target_wavelength_m (float): pump wavelength in meters.
        plot_result (bool): plot resonance position vs tuning power.
        plot_spectra (bool): plot intermediate peak fitting results on each of the spectra.
        min_dP (float): minimum tuning power step size that good.

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                'tuning_power_W': list,             # for a x-step spectrumIV, we will have x tuning powers
                'resonant_wavelengths_m': list,     # for each sweep, we get a list of founded resonance peaks
                'tracked_resonances_m': list,       # the lowest wavelength real or virtual peak of each sweep
                'phase_offset_rad': float,          # the phase offset from the neareat peak to the target
                'wl_offset_m': float,               # the distance we need to tune the wavelenth
                'fitting_residuals_nm': float,      #shows the fitting resudual, can indicate if the fitting is bad.
                'tuning_efficiency_rad_W': float,   # the calculated tuning efficiency in rad/W, usually 300-400
                'tuning_efficiency_nm_W': float,    # the calculated tuning efficiency in nm/W
                'target_wavelength_m': float,       # target wavelength, an input value
                'expected_tuning_power_W': float,   # the power we need to apply in order to tune the peak to target wl
                '_2pi_power_W': float,              # the power to do 2-pi tuning
                'FSR_Hz': list,                     # the FSR in each applied tuning power
            }
    """
    # 1. filter out the devices this tool does not apply, then get the measurement data into the df format
    _device_filter(measurement_id, cell_name_wildcard, device_design_wildcard)
    measurement = models.Measurement.query.get(measurement_id)
    raw_df = measurement_to_dataframe(measurement)

    # 2. keep 3 lists of information that needed for the analysis

    tuning_power_W, wavelengths_m, spectra_W = _wrap_maskhub_data(raw_df)
    tuning_power_W = np.array(tuning_power_W)

    # 3. check if the 1st tuning power has very small step size. In that case, the background subtraction won't work,/
    # and we will delete the 1st column of data.

    dP = tuning_power_W[1] - tuning_power_W[0]
    if (
        dP < min_dP
    ):  # negligible change (mainly caused by the power source slow in reaction), background subtraction won't work.
        tuning_power_W = tuning_power_W[1:]
        wavelengths_m = wavelengths_m[1:]
        spectra_W = spectra_W[1:]

    # 4. make the 1st spectrum as the background, analyze the other spectrums and get the peak wavelength list,
    # peak power list, one fsr for each spectrum

    results = dict()
    power_list, fsr_list, peak_wls, spectra_plot = [], [], [], {}
    background = dict()
    for i, (wls, spectra) in enumerate(zip(wavelengths_m, spectra_W)):
        # remove everything above 1580 nm
        idx = np.argmin(abs(np.array(wls) - 1580e-9))
        wls = wls[:idx]
        spectra = spectra[:idx]

        if i == 0:
            background = {"wl": wls, "spec": spectra}
            power_list.append(tuning_power_W[i])
            continue
        if i == 1:
            analysis_background = _analyze_source_ring_spectrum(
                wls,
                background["spec"],
                spectra,
                target_wavelength=target_wavelength_m,
                expected_fsr=expected_FSR_Hz,
                plot_spectra=plot_spectra,
            )
            if not np.isnan(analysis_background["FSR_Hz"]):
                fsr_list.append(analysis_background["FSR_Hz"])
            peak_wls.append(analysis_background["peak_wavelengths_m"])
        analysis = _analyze_source_ring_spectrum(
            wls,
            spectra,
            background["spec"],
            target_wavelength=target_wavelength_m,
            expected_fsr=expected_FSR_Hz,
            plot_spectra=plot_spectra,
        )
        if not np.isnan(analysis["FSR_Hz"]):
            fsr_list.append(analysis["FSR_Hz"])
        peak_wls.append(analysis["peak_wavelengths_m"])
        power_list.append(tuning_power_W[i])
        if analysis["spectrum_plot"] is not None:
            spectra_plot[f"Setpoint {i}"] = analysis["spectrum_plot"]

    # 5. get the average value of the FSR (there should be only 1 fsr value for each measurement)

    start_wl = min(wavelengths_m[0])
    stop_wl = max(wavelengths_m[0])
    if len(fsr_list) > 0:
        fsr = np.nanmedian(fsr_list)
    else:
        fsr = np.nan

    # 6. reconstruct the peaks and get the virtural peak at the shortest wavelength of each spectrum, put them in a list

    tuning_positions = _construct_tuning_positions(fsr, peak_wls, start_wl, stop_wl)

    # 7 move the peak to get close to the targe wavelength based on the calculated FSR

    tuning_positions = _overlap_peaks_with_target_wl(
        tuning_positions, target_wavelength_m, fsr
    )

    # 8. throw out NaN data

    power_list = np.array(power_list)
    I = ~np.isnan(tuning_positions)  # noqa

    # 9. do linearly fitting power_list and the tuning_positions

    wl_fit_coeffs = np.polyfit(power_list[I], tuning_positions[I], 1, full=True)
    working_fsr = 3e8 * (
        1 / (3e8 / target_wavelength_m - fsr / 2)
        - 1 / (3e8 / target_wavelength_m + fsr / 2)
    )
    phases = 2 * np.pi * (tuning_positions[I] - target_wavelength_m) / working_fsr
    phase_fit_coeffs = np.polyfit(power_list[I], phases, 1)

    # 10. find the closest blue-shift-to-target-wl peak, find the power to tune it to the target wavelength

    shift, tuning_power = _find_minimum_power(
        peak_wls[0], fsr, wl_fit_coeffs[0][0], target_wavelength_m
    )

    # 11. power_list[0] is a none-zero value that needed to be added to the expected tuning power

    tuning_power += power_list[0]

    # 12. output

    results["tuning_power_W"] = power_list.tolist()
    results["resonant_wavelengths_m"] = peak_wls
    results["tracked_resonances_m"] = tuning_positions.tolist()
    results["phase_offset_rad"] = np.mod(phase_fit_coeffs[1], 2 * np.pi)
    results["wl_offset_m"] = wl_fit_coeffs[0][1]
    results["fitting_residuals_nm"] = (wl_fit_coeffs[1][0]) ** 0.5 * 1e9
    results["tuning_efficiency_rad_W"] = phase_fit_coeffs[0]
    results["tuning_efficiency_nm_W"] = wl_fit_coeffs[0][0] * 1e9
    results["target_wavelength_m"] = target_wavelength_m
    results["expected_tuning_power_W"] = tuning_power
    results["_2pi_power_W"] = 2 * np.pi / phase_fit_coeffs[0]
    results["FSR_Hz"] = fsr_list

    # 13. plots

    fig = plt.figure(figsize=(6.2, 4.8))
    plt.plot(1e3 * power_list, 1e9 * np.polyval(wl_fit_coeffs[0], power_list))
    plt.plot(1e3 * power_list, 1e9 * tuning_positions, ".")
    plt.xlabel("tuning power (mW)")
    plt.ylabel("peak position (nm)")
    plt.close()
    if spectra_plot is not None:
        supplementary_plots = matplotlib_fig_dict_to_png_dict(spectra_plot)
    else:
        supplementary_plots = None

    return AnalysisFunctionOutput(
        output=results,
        summary_plot=matplotlib_fig_to_png(fig),
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
    )
