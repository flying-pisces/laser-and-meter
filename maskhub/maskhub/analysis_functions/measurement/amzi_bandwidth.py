from maskhub.analysis_functions.measurement.utils import (
    measurement_id_to_dataset_and_measurement,
)
from maskhub.analysis_functions.utils.xarray import (
    autodeembed,
    smoothen,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
from maskhub.analysis_functions.utils.peak import (
    find_resonances,
)

import numpy as np
import matplotlib.pyplot as plt


def _plot_spectrum(x, y, y_lin, pulse_wavelength, pulse_transmission,
                   ind_peaks, rej_idx, signal_center, herald_center):
    fig1, ax1 = plt.subplots(3, 1, figsize=(12, 10))
    ax1[0].plot(x, y, color="navy")
    ax1[0].plot(x[rej_idx[0]:rej_idx[1]], y[rej_idx[0]:rej_idx[1]], '--', color="yellow")
    ax1[0].plot(x[ind_peaks], y[ind_peaks], 'x', color='red')

    ax1[0].set_ylabel("T (dB)")
    ax1[0].set_xlabel("Wavelength (nm)")
    ax1[0].grid()

    ax1[1].plot(x, y, color="navy")
    ax1[1].axvline(signal_center, color='r')
    ax1[1].axvline(herald_center, color='r')
    ax1[1].set_ylabel("T (dB)")
    ax1[1].set_xlabel("Wavelength (nm)")
    ax1[1].set_ylim(-3, 0)
    ax1[1].grid()

    ax1[2].plot(x, y, '.', color="navy")
    ax1[2].plot(pulse_wavelength, pulse_transmission, color="red")
    ax1[2].set_ylabel("T (dB)")
    ax1[2].set_xlabel("Wavelength (nm)")
    ax1[2].grid()
    ax1[2].set_xlim(1530, 1570)
    # plt.savefig('bandwidth.png')
    return fig1, ax1


def _sampling_ind_peaks(ind_peaks, ind_interest, min_ind_distance):
    sampled_ind_peaks = [ind_interest]
    m = np.argmin(np.abs(ind_peaks - ind_interest))
    for ind in ind_peaks[m:]:
        if ind > (sampled_ind_peaks[-1] + min_ind_distance):
            sampled_ind_peaks.append(ind)

    for ind in ind_peaks[:m][::-1]:
        if ind < (sampled_ind_peaks[0] - min_ind_distance):
            sampled_ind_peaks.insert(0, ind)
    return sampled_ind_peaks


def _transmission_bandwidth(wavelength_nm, transmission, inds, passband_er=0.5):
    transmission_sel = transmission[inds[0]:inds[1]]
    pass_idx = transmission_sel > -passband_er
    print(pass_idx)
    pass_wavelength = wavelength_nm[inds[0]:inds[1]][pass_idx]
    pass_bandwidth = max(pass_wavelength) - min(pass_wavelength)
    center_wavelength = np.median(pass_wavelength)
    return pass_bandwidth, center_wavelength


def amzi_bandwidth(
    measurement_id: int,
    optical_in: list[int] = [1,],
    optical_out: list[int] = [3,],
    find_peaks_distance: float = 6,
    noise_floor_dbm=-70,
    smooth_polyfit_degree=3,
    smooth_rolling_window_nm=1,
    er_threshold=10,
    passband_er=0.1,
):
    """
    High order AMZI bandwidth and extinction ratio analysis

    Args:
        measurement_id: Measurement ID.
        optical_in: Optical input port labels. Defaults to [1].
        optical_out: Optical output port labels. Defaults to [4].
        find_peaks_distance: See :code:`scipy`'s
            `find_peaks <https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html>`_,
            if 0 get from FFT (to estimate how far peaks are from each other).
            **Important**: distance must be given **in wavelength units**, unlike in scipy. Defaults to 6.
        noise_floor_dbm: [OPTIONAL] Noise floor in dBm, needed for standalone crossings. Defaults to -70.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        er_threshold (float, optional): detectable extinction ratio threshold in dB
        passband_er (float, optional): passing band extinction ratio. Default to 0.5.
    Returns:
        The Analysis output for AMZI bandwidth and extinction ratio calculation.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`output`: ::

            {
                'rejection_extinction': rejection extinction ratio near pump wavelength,
                'rejection_wavelength': rejection band center wavelength,
                'rejection_bandwidth': rejection bandwidth,
                'signal_center_wavelength': passband center wavelength near signal wavelength,
                'signal_pass_bandwidth': passband bandwidth near signal wavelength,
                'herald_center_wavelength': passband center wavelength near herald wavelength,
                'herald_pass_bandwidth': passband bandwidth near herald wavelength},
            }


    Owner:
        Zhetao Jia (zjia@psiquantum.com)
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    smoothed_dataarray = smoothen(
        dataset.optical_power_dBm,
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    )
    dataset = autodeembed(np.maximum(smoothed_dataarray, noise_floor_dbm))
    dataarray = dataset.processed.sel(
        input=list(optical_in),
        output=list(optical_out)
    )

    x = dataarray.coords['wavelength_nm'].values
    y_lin = dataarray.values.squeeze()
    y = 10 * np.log10(y_lin)

    ind_peaks, properties = find_resonances(y, er_threshold=er_threshold)
    ind_interest = ind_peaks[np.argmin(np.abs(x[ind_peaks] - 1554))]

    min_ind_distance = int(find_peaks_distance / np.median(np.diff(x)))
    ind_peaks_sampled = _sampling_ind_peaks(ind_peaks, ind_interest, min_ind_distance)
    index = np.argmin(np.abs(x[ind_peaks_sampled] - 1554))

    herald_indices = [ind_peaks_sampled[index - 1], ind_peaks_sampled[index]]
    signal_indices = [ind_peaks_sampled[index], ind_peaks_sampled[index + 1]]

    # transmission
    herald_pass_bandwidth, herald_center_wavelength = _transmission_bandwidth(x, y, herald_indices, passband_er)
    signal_pass_bandwidth, signal_center_wavelength = _transmission_bandwidth(x, y, signal_indices, passband_er)

    pump_peak_num = sum(abs(ind_peaks - ind_interest) < min_ind_distance)
    pump_peak_idx = ind_peaks[abs(ind_peaks - ind_interest) < min_ind_distance]

    if pump_peak_num > 1:
        rejection_extinction = max(y[min(pump_peak_idx):max(pump_peak_idx)])
        rejection_wavelength = (x[min(pump_peak_idx)] + x[max(pump_peak_idx)]) / 2.0
    else:
        rejection_extinction = y[pump_peak_idx[0]] + 3
        rejection_wavelength = x[pump_peak_idx[0]]

    pump_index_min = np.argmin(abs(x - (x[min(pump_peak_idx)] - 3)))
    pump_index_max = np.argmin(abs(x - (x[max(pump_peak_idx)] + 3)))

    pump_center_wavelength = (x[pump_index_min] + x[pump_index_max])/2
    fwhm = 0.35
    sigma = fwhm / (2 * np.sqrt(2 * np.log(2)))
    pulse_spectrum = np.exp(-0.5 * ((x - pump_center_wavelength) / sigma) ** 2)
    pulse_spectrum = pulse_spectrum / sum(pulse_spectrum)
    wavelength_shifts = np.linspace(-3, 3, 50)
    shift_steps = np.round(wavelength_shifts / (x[1]-x[0]))

    pulse_transmissions = []
    for shift in shift_steps:
        shift = int(shift)
        if shift > 0:
            shifted_transmissions = y[shift:]
            truncated_pulse = pulse_spectrum[:-shift]
        else:
            shifted_transmissions = y[:shift]
            truncated_pulse = pulse_spectrum[-shift:]
        pump_transmission = truncated_pulse * shifted_transmissions
        pulse_transmissions.append(float(sum(pump_transmission)))
    pulse_wavelength = pump_center_wavelength + wavelength_shifts
    pulse_transmissions = np.asarray(pulse_transmissions)
    pulse_extinction = min(pulse_transmissions)
    pulse_idx_ = np.where(pulse_transmissions < rejection_extinction)[0]
    pulse_bandwidth = pulse_wavelength[max(pulse_idx_)] - pulse_wavelength[min(pulse_idx_)]

    rejection_idx_ = np.where(y < rejection_extinction)[0]
    rejection_idxs = rejection_idx_[(rejection_idx_ > pump_index_min) & (rejection_idx_ < pump_index_max)]
    rejection_idx = [min(rejection_idxs), max(rejection_idxs)]
    rejection_bandwidth = x[rejection_idx[1]] - x[rejection_idx[0]]

    fig1 = _plot_spectrum(x, y, y_lin, pulse_wavelength, pulse_transmissions,
                          ind_peaks_sampled, rejection_idx, signal_center_wavelength, herald_center_wavelength)

    return AnalysisFunctionOutput(
        output={"rejection_extinction": round(float(rejection_extinction), 3),
                "rejection_wavelength": round(float(rejection_wavelength), 3),
                "rejection_bandwidth": round(float(rejection_bandwidth), 3),
                "pulse_extinction": round(float(pulse_extinction), 3),
                "pulse_bandwidth": round(float(pulse_bandwidth), 3),
                "signal_center_wavelength": round(float(signal_center_wavelength), 3),
                "signal_pass_bandwidth": round(float(signal_pass_bandwidth), 3),
                "herald_center_wavelength": round(float(herald_center_wavelength), 3),
                "herald_pass_bandwidth": round(float(herald_pass_bandwidth), 3)},
        meta={},
        summary_plot=matplotlib_fig_to_png(fig1[0]),
        measurement_id=measurement_id
    )
