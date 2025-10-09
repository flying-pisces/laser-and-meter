import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from maskhub.analysis_functions.utils.peak import filter_threshold, remove_gc_envelope_dB
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
from scipy import stats
from scipy.stats import linregress
from scipy.signal import find_peaks
from scipy.signal import medfilt


def _map_value_to_color(value, cmap_name='viridis'):
    # convert a number between 0-1 to RGB color
    cmap = plt.get_cmap(cmap_name)
    return cmap(value)[:3]


def _plot_resonance(df, df_peaks):
    fig = plt.figure(figsize=(6.4, 4.8))
    set_point_array = df['setpoint_num'].unique()

    for index, set_point in enumerate(set_point_array):
        df_filtered = df.loc[df['setpoint_num'] == set_point]
        wavelengths_nm = df_filtered['wavelength_m'].to_numpy() * 1e9
        powers_dBm = df_filtered['optical_power_dBm'].to_numpy()
        mean_current_A = np.average(df_filtered['current_A_source'])
        mean_voltage_V = np.average(df_filtered['voltage_V_2wire'])
        electrical_power_mW = round(mean_current_A * mean_voltage_V * 1e3, 2)

        plt.plot(wavelengths_nm, powers_dBm,
                 c=_map_value_to_color(set_point/max(set_point_array), cmap_name='coolwarm'),
                 label=str(electrical_power_mW)+'mW', linewidth=0.5)
    for i_current in range(len(df_peaks)):
        plt.scatter(df_peaks['peak_wvl'][i_current], df_peaks['peak_pw'][i_current],
                    s=80, facecolors='none', edgecolors='r')
    plt.legend(loc='lower right')
    plt.xlabel('Wavelength (nm)')
    plt.ylabel('Optical power (dBm)')
    plt.close()
    return fig


def _fit_resonance_EO(df_peaks, x_sample, y_sample, io_ports, scatter_color, EO_plot):
    fig, ax = EO_plot
    ax.grid()
    ax.set_xlabel('Electrical power (mW)')
    ax.set_ylabel('Wavelength (nm)')
    res = stats.linregress(x_sample, y_sample)

    for n in range(len(df_peaks)):
        electrical_power_mW = df_peaks['current'][n] * df_peaks['voltage'][n] * 1e3
        y = np.array(df_peaks['peak_wvl'][n])
        x = np.array(electrical_power_mW).repeat(len(df_peaks['peak_wvl'][n]))
        if n == 0:
            label_str = 'in%d, out%d' % (io_ports[0], io_ports[1])
        else:
            label_str = '_nolegend_'
        ax.scatter(x, y, c=scatter_color, label=label_str)
    plt.scatter(x_sample, y_sample, s=80, facecolors='none', edgecolors='r')

    ax.plot(x_sample, res.intercept + res.slope * x_sample, '--',
            c=scatter_color, label='_nolegend_')

    current_title = ax.get_title()
    new_title = (current_title +
                 '\nTuning effect is %2.3f nm/mW for input: %d, output: %d' % (res.slope, io_ports[0], io_ports[1]))

    ax.set_title(new_title)
    ax.legend(loc='lower right')
    return EO_plot, res.slope


def _find_resonances(wavelength, power, ER=0.01, threshold=-4):
    """
    peak finding function, Here, we run scipy peak finding function twice.
    The first one is to estimate FSR and the second one is to find all peaks.
    """
    power_fil = filter_threshold(power, threshold=threshold)
    power_fil = power_fil - medfilt(power_fil, kernel_size=51)
    peak_guess, properties = find_peaks(-power_fil, height=0.3, width=1)
    peak_guess = peak_guess[~np.isnan(peak_guess)]
    fsr_estimate = np.diff(peak_guess)
    try:
        fsr_guess = np.sort(fsr_estimate)[-2]
    except IndexError:
        fsr_guess = 0

    wavelength_resolution = wavelength[1] - wavelength[0]
    if fsr_guess * wavelength_resolution < 2:  # wavelength < 2nm
        fsr_guess = int(6 / wavelength_resolution)  # set empirical wavelength guess < 2nm

    power_norm = remove_gc_envelope_dB(power, 10)
    peak, properties2 = find_peaks(-power_norm, height=ER, distance=fsr_guess * 0.8, width=1)
    return peak, properties


def EO_resonance_shift(measurement_id, target_wavelength_nm=1560.61, extinction_ratio=5):
    """
    The main routine. Takes spectrum data at different IV and extracts efficiency of the resonance shift with respect
    to the input power.

    Args:
        measurement_id (int): Measurement ID to run this function.
        target_wavelength_nm (float): pump wavelength in nanometers.
        extinction_ratio (float): extinction ratio for find the resonance peaks.

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                'EO_slope': list,                   # EO efficiency in unit nm/mW for each IO port combination
                'P_pi': list,                       # the power to do pi tuning
                'optical_in': list,                 # optical input port corresponding to EO_slope and P_pi
                'optical_out': list,                # optical output port corresponding to EO_slope and P_pi
            }

        :code:`meta`: ::

            {
                'wavelengths_fit': list,            # wavelengths used for EO fitting
                'powers_fit': list,                 # powers used for EO fitting
                'peak_wavelength_nm': list,         # peak wavelengths obtained for different IV
                'electrical_power_mW': list,        # power obtained for different IV
                'FSR_nm': list,                     # medium FSR wavelength in nm for each IV
            }
    """

    measurement = models.Measurement.query.get(measurement_id)
    spectrum = measurement_to_dataframe(measurement)

    # FOMs
    EO_slopes = []
    P_pis = []
    input_ports = []
    output_ports = []

    # Meta
    wavelengths_fit = []
    powers_fit = []
    FSR_medians = []
    supplementary_plots = {}
    EO_plot = plt.subplots()
    color_cycle = plt.rcParams['axes.prop_cycle'].by_key()['color']

    for i_port, (o_in, o_out) in enumerate(
            spectrum.groupby(["optical_in", "optical_out"]).groups.keys()
    ):
        df = spectrum.query(
            "optical_in == @o_in and optical_out == @o_out"
        ).reset_index(drop=True)

        set_point_array = df['setpoint_num'].unique()
        results = []
        fsrs = []

        for index, set_point in enumerate(set_point_array):
            df_filtered = df.loc[df['setpoint_num'] == set_point]
            wavelengths_nm = df_filtered['wavelength_m'].to_numpy() * 1e9
            powers_dBm = df_filtered['optical_power_dBm'].to_numpy()

            peak, properties = _find_resonances(wavelengths_nm, powers_dBm, ER=extinction_ratio, threshold=-10)

            peak_wavelengths_nm = wavelengths_nm[peak]
            peak_powers_dBm = powers_dBm[peak]
            mean_current_A = np.average(df_filtered['current_A_source'])
            mean_voltage_V = np.average(df_filtered['voltage_V_2wire'])
            electrical_power_mW = mean_current_A * mean_voltage_V * 1e3
            columns = [mean_current_A, mean_voltage_V, peak_wavelengths_nm, peak_powers_dBm, electrical_power_mW]
            results.append(columns)
        columns = ['current', 'voltage', 'peak_wvl', 'peak_pw', 'electrical_pw']
        df_peaks = pd.DataFrame(results, columns=columns)

        supplementary_plots["in = %d, out = %d" % (o_in, o_out)] = _plot_resonance(df, df_peaks)

        wavelength_fit = []
        power_fit = []
        wavelength_previous = target_wavelength_nm
        estimated_slope = 0

        for row in range(len(df_peaks)):
            peak_wavelengths_row = np.array(df_peaks['peak_wvl'][row])
            closest_power = df_peaks['electrical_pw'][row]

            is_good_datapoint = False
            if estimated_slope == 0:
                is_good_datapoint = True
                estimated_wavelength = wavelength_previous  # find the closest point for the next voltage/current
            else:
                estimated_wavelength = estimated_slope * (closest_power - power_fit[-1]) + wavelength_previous
                if min(np.abs(peak_wavelengths_row - estimated_wavelength)) < 6:
                    # empirical value (6nm) to find the resonance of the same order
                    is_good_datapoint = True
            if is_good_datapoint:
                closest_index = np.argmin(np.abs(peak_wavelengths_row - estimated_wavelength))
                closest_wavelength = peak_wavelengths_row[closest_index]

                wavelength_fit.append(closest_wavelength)
                power_fit.append(closest_power)
                if closest_index < len(peak_wavelengths_row) - 1:
                    fsrs.append(peak_wavelengths_row[closest_index + 1] - peak_wavelengths_row[closest_index])
                wavelength_previous = closest_wavelength
            if len(power_fit) > 1:
                estimated_slope, _, _, _, _ = linregress(power_fit, wavelength_fit)

        power_fit = np.array(power_fit)
        wavelength_fit = np.array(wavelength_fit)

        port_combination = [o_in, o_out]
        scatter_color = color_cycle[i_port % len(color_cycle)]
        EO_plot, EO_slope = _fit_resonance_EO(df_peaks, power_fit, wavelength_fit, port_combination, scatter_color,
                                              EO_plot)

        P_pi = np.median(fsrs) / 2 / EO_slope

        EO_slopes.append(EO_slope)
        P_pis.append(P_pi)
        FSR_medians.append(np.median(fsrs))
        input_ports.append(int(o_in))
        output_ports.append(int(o_out))
        wavelengths_fit.append(wavelength_fit.tolist())
        powers_fit.append(power_fit.tolist())
        peak_wavelength_nm = [element for array in df_peaks['peak_wvl'].tolist() for element in array.tolist()]

    return AnalysisFunctionOutput(
        output={"EO_slope": EO_slopes,
                "P_pi": P_pis,
                "optical_in": input_ports,
                "optical_out": output_ports},
        meta={"wavelengths_fit": wavelengths_fit,
              "powers_fit": powers_fit,
              "peak_wavelength_nm": peak_wavelength_nm,
              "electrical_power_mW": df_peaks['electrical_pw'].tolist(),
              "FSR_nm": FSR_medians},
        summary_plot=matplotlib_fig_to_png(EO_plot[0]),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supplementary_plots),
        measurement_id=measurement_id
    )
