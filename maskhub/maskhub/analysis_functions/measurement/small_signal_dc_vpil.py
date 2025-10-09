import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from scipy.stats import linregress
import warnings
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.length import get_device_length_in_cm


def small_signal_dc_vpil(
        measurement_id: int,
        wvl_range_m: list = None,
        power_cutoff_dBm: float = -50,
        fit_last_period_only: bool = False,
        additional_voltages: list = [],
        debug: bool = False,
        r2_threshold: float = 0.9
):
    """
    This is the main function to extract DC Vpi from spectrum IV measurements with pre-poling.
    This function has an associated analysis view (analysis_small_signal_dc_vpil).

    Args:
        measurement_id (int): Measurement ID for the device to be analyzed.
        wvl_range_m (list): [OPTIONAL] Limit the analysis to within the specified wavelength range. Default: use the
            full measured wavelength range.
        power_cutoff_dBm (float): [OPTIONAL] If peak optical power is below this cutoff, the analysis will fail and
            raise an error.
        fit_last_period_only (bool): [OPTIONAL] If TRUE, the linear fit to extract Vpi will use only the last upward
            and downward period in the fine-tuning voltage swing. If FALSE, it will fit all periods. The total number
            of period is determined by the test method. Set this to TRUE if drift/instability is observed in the
            measurement.
        additional_voltages (list): [OPTIONAL] List of VpiL at additional bias voltages saved in the output dictionary.
            Default is an empty list.
        debug (bool): [OPTIONAL] If TRUE, save the entire dataframe with detailed parameters extracted for
            troubleshooting purposes.
        r2_threshold (float): [OPTIONAL] R^2 threshold. Data point(s) with R^2 value less than this won't be shown in
            the summary plots. Default to 0.9. The data with R^2 value less than this will still be saved in the output.

    Returns:
        DC VpiL output given the :code:`measurement_id`. All data are extracted near signal wavelength of 1.56um.

        If :code:`debug` was set to TRUE, the analysis output will be a dictionary converted from a pandas dataframe
        containing all detailed intermediate parameters extracted in the analysis. The output can then be easily
        converted back to a pandas dataframe for further manipulation.

        If :code:`debug` was set to FALSE, which is the default, the analysis output will save the DC VpiL value as well
        as its associated R^2 value at 10V, 15V, 20V and any additional voltages specified in the
        :code:`additional_voltages` input parameter.

        The :code:`output` fields is specified as follows:

        :code:`meta`: ::

            {
                'poling_voltage_V': float,             # Mean poling voltage in Volt before the measurement was taken
                'temperature_K': float,                # Temperature in Kelvin at which the measurements was taken
            }

        :code:`output`: ::

            {
                'dc_vpil_5V_Vcm': float,    # DC VpiL in Vcm extracted at 5V bias voltage
                'r2_5V': float,             # R^2 returned by the linear fit to extract DC VpiL at 5V
                'dc_vpil_10V_Vcm': float,    # DC VpiL in Vcm extracted at 10V bias voltage
                'r2_10V': float,             # R^2 returned by the linear fit to extract DC VpiL at 10V
                'dc_vpil_15V_Vcm': float,    # DC VpiL in Vcm extracted at 15V bias voltage
                'r2_15V': float,             # R^2 returned by the linear fit to extract DC VpiL at 15V
                'dc_vpil_20V_Vcm': float,    # DC VpiL in Vcm extracted at 20V bias voltage
                'r2_20V': float,             # R^2 returned by the linear fit to extract DC VpiL at 20V
                'dc_vpil_25V_Vcm': float,    # DC VpiL in Vcm extracted at 25V bias voltage
                'r2_25V': float,             # R^2 returned by the linear fit to extract DC VpiL at 25V
                'dc_vpil_30V_Vcm': float,    # DC VpiL in Vcm extracted at 30V bias voltage
                'r2_30V': float,             # R^2 returned by the linear fit to extract DC VpiL at 30V
            }

    Owner:
        Peter Weigel (pweigel@psiquantum.com)
    """

    # Get data
    _validate_dcvpi_measurement(measurement_id)
    measurement_df, wavelength_step_m, device_length_cm = _get_dc_vpi_data(measurement_id, wvl_range_m,
                                                                           power_cutoff_dBm)
    lot, wafer, dx, dy, device, run, poling_voltage, temperature_k = _get_meta_data(measurement_id)

    # Extract DC Vpi
    dc_vpils, df_spectra = _get_dc_vpils(measurement_df, wavelength_step_m, device_length_cm, fit_last_period_only)
    vpils_only = dc_vpils.groupby('setpoint_num', as_index=False)[['bias_voltage_V', 'VpiL_Vcm', 'r_squared']].mean()

    # Plots
    plt.rc('font', size=12)
    summary_plot = _plot_dc_vpils_vs_dc_bias(vpils_only, measurement_id, r2_threshold, lot, wafer, dx, dy, device, run)
    supplementary_plots = _get_dc_vpil_supplementary_plots(vpils_only, dc_vpils, df_spectra)

    # Save output
    if debug:
        output = dc_vpils.to_dict("list")
    else:
        output_voltages = list(range(5, 35, 5))
        output_voltages.extend(additional_voltages)
        output = dict()
        for v in output_voltages:
            out_values = vpils_only[vpils_only['bias_voltage_V'] == v][['VpiL_Vcm', 'r_squared']].values

            if out_values.size:
                output[f'dc_vpil_{v}V_Vcm'] = out_values[0][0]
                output[f'r2_{v}V'] = out_values[0][1]
            else:
                output[f'dc_vpil_{v}V_Vcm'] = None
                output[f'r2_{v}V'] = None
                warnings.warn(f"No data at bias voltage = {v}V. Output default to NONE. Check raw data.")

    return AnalysisFunctionOutput(
        output=output,
        summary_plot=summary_plot,
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
        meta={"poling_voltage_V": poling_voltage,
              "temperature_K": temperature_k}
    )


def _validate_dcvpi_measurement(measurement_id: int = None):
    if models.Measurement.query.get(measurement_id).is_bad:
        raise _MeasurementIsBadError("This is a bad measurement. Skip analysis.")

    test_method = models.Measurement.query.get(measurement_id).test_meta['test_run']['test_method']
    if 'SpectrumIVDcvpi' not in test_method:
        raise _MeasurementTypeError("This is NOT a spectrum IV measurement for DC Vpi!")


class _MeasurementIsBadError(Exception):
    pass


class _MeasurementTypeError(Exception):
    pass


class _LowOpticalPowerError(Exception):
    pass


def _get_dc_vpi_data(measurement_id: int = None,
                     wvl_range: list = None,
                     power_cutoff_dBm: float = -50
                     ):
    measurement = models.Measurement.query.get(measurement_id)
    measurement_df = measurement_to_dataframe(measurement)

    peak_optical_power = measurement_df["optical_power_dBm"].max()

    if peak_optical_power < power_cutoff_dBm:
        raise _LowOpticalPowerError(f"Peak optical power {peak_optical_power}dBm below cutoff power. Skip analysis.")

    # use the I/O with maximum optical power
    opt_in = measurement_df.loc[measurement_df["optical_power_dBm"].idxmax()]['optical_in']
    opt_out = measurement_df.loc[measurement_df["optical_power_dBm"].idxmax()]['optical_out']
    measurement_df = measurement_df[
        (measurement_df['optical_in'] == opt_in) & (measurement_df['optical_out'] == opt_out)]

    # limit the wavelength range to 1 FSR for faster and more accurate Vpi extraction
    if wvl_range:
        measurement_df = measurement_df[
            measurement_df['wavelength_m'].between(wvl_range[0], wvl_range[1], inclusive='both')]

    wavelength_step_m = measurement.test_meta['test_conditions']['KeysightLMS']['wavelength_step']

    dev_length_cm = get_device_length_in_cm(measurement_id)

    return measurement_df, wavelength_step_m, dev_length_cm


def _get_dc_vpils(measurement_df: pd.DataFrame = None,
                  wavelength_step_m: float = 1e-12,
                  dev_length_cm: float = None,
                  fit_last_period_only: bool = False
                  ):
    measurement_df['bias_voltage_V'] = measurement_df['setpoint_num'].map(
        measurement_df.groupby('setpoint_num')['voltage_V_source'].first().round().to_dict())

    df_output = pd.DataFrame()
    df_spectra = pd.DataFrame()  # for plotting later

    for (sp_num, bias_V), df_setpoint in measurement_df.groupby(['setpoint_num', 'bias_voltage_V']):

        # There is no individual counter for the individual spectra - add this to the dataframe:
        df_setpoint['spectrum_cnt'] = df_setpoint['voltage_V_source'].ne(
            df_setpoint['voltage_V_source'].shift()).cumsum()

        # Loop through other spectra taken around a specific bias point:
        x = 10 ** (df_setpoint[df_setpoint.spectrum_cnt == 1].optical_power_dBm / 10)  # x: Initial spectrum at setpoint
        df_bias_point = pd.DataFrame(columns=['setpoint_num', 'bias_voltage_V', 'tuning_voltage_V', 'FSR_m', 'shift_m'])

        for spectrum_cnt in df_setpoint.spectrum_cnt.unique():
            y = 10 ** (df_setpoint[
                           df_setpoint.spectrum_cnt == spectrum_cnt].optical_power_dBm / 10)  # y: Spectrum at offset

            # Calculate the FSR using autocorrelation function:
            acf = np.correlate(y, y, 'full')[-len(x):]
            inflection = np.diff(np.sign(np.diff(acf)))  # Find the second-order differences

            # Find where they are negative, which corresponds to the indices where the acf is at a maxima.
            peaks = (inflection < 0).nonzero()[0] + 1
            idx_first_peak = peaks[acf[peaks].argmax()]  # Of those, find the index with the maximum value
            FSR = wavelength_step_m * idx_first_peak  # FSR in m

            # Calculate the spectral shift using a cross-corelation function
            ccf = np.correlate(y, x, 'full')
            shift = wavelength_step_m * (ccf.argmax() - (len(x) - 1))

            V_current = np.round(df_setpoint[df_setpoint.spectrum_cnt == spectrum_cnt].voltage_V_source.unique()[0], 2)

            df_bias_point.loc[len(df_bias_point)] = [sp_num, bias_V, V_current, FSR, shift]

        # Fixing some common errors:
        # If shift is more than 1/2 FSR, the algorithm sometimes identifies a shift of the wrong sign
        # Correct data if jump is more than 1/2 FSR!
        if sp_num == 1:
            slope, intercept, r, p, se = linregress(df_bias_point.tuning_voltage_V, df_bias_point.shift_m)
            slope_sign = np.sign(slope)  # sign of the slope of dshift/dvoltage
        else:
            for iidx in df_bias_point.index:
                if abs(df_bias_point.tuning_voltage_V[iidx] - df_bias_point.tuning_voltage_V[0]) > 0.1:
                    if slope_sign * ((df_bias_point.shift_m[iidx] - 0.5 * (
                            df_bias_point.shift_m[iidx + 1] + df_bias_point.shift_m[iidx - 1])) /
                                     (df_bias_point.tuning_voltage_V[iidx] - df_bias_point.tuning_voltage_V[0])) < 0:
                        df_bias_point.loc[iidx].at['shift_m'] = abs(
                            df_bias_point.FSR_m[iidx] - df_bias_point.shift_m[iidx]) * slope_sign * np.sign(
                            df_bias_point.tuning_voltage_V[iidx] - df_bias_point.tuning_voltage_V[0])

        # Calculate DC Vpi from spectral shifts
        vpi, r2 = _linear_fit_2_get_vpi(df_bias_point, fit_last_period_only)
        df_bias_point['VpiL_Vcm'] = vpi * dev_length_cm
        df_bias_point['r_squared'] = r2

        df_output = pd.concat([df_output, df_bias_point], ignore_index=True)
        df_spectra = pd.concat([df_spectra, df_setpoint], ignore_index=True)

    return df_output, df_spectra


def _linear_fit_2_get_vpi(df_setpoint: pd.DataFrame = None,
                          fit_last_period_only: bool = False):
    """
    Calculate Vpi by comparing the shift of the upward and downward perturbation with the shifts of the two
    adjacent spectra (measured at no voltage perturbation).
    """

    if fit_last_period_only:
        df_setpoint = df_setpoint.tail(5).reset_index()

    slope, intercept, r, p, se = linregress(df_setpoint.tuning_voltage_V, df_setpoint.shift_m)
    Vpi = abs(0.5 * np.mean(df_setpoint.FSR_m) / (slope))
    r2 = r ** 2

    return Vpi, r2


def _get_meta_data(meas_id: int):
    meta_query = (models.Measurement.query
                  .join(models.Die, models.Die.id == models.Measurement.die_id)
                  .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
                  .join(models.Lot, models.Lot.id == models.Wafer.lot_id)
                  .join(models.Device, models.Device.id == models.Measurement.device_id)
                  .join(models.Cell, models.Cell.id == models.Device.cell_id)
                  .filter(models.Measurement.id == meas_id)
                  )

    meta_data = meta_query.with_entities(
        models.Lot.name,
        models.Wafer.name,
        models.Die.x,
        models.Die.y,
        models.Cell.name,
        models.Measurement.run_id,
        models.Measurement.test_meta["test_conditions"]["KeysightB2200"]["V_poling"],
        models.Measurement.test_meta["test_run"]['temperature_k']
    ).one()

    return meta_data


def _plot_dc_vpils_vs_dc_bias(vpils_only: pd.DataFrame,
                              meas_id: int = None,
                              r2_threshold: float = 0.9,
                              lot: str = None,
                              wafer: str = None,
                              die_x: int = None,
                              die_y: int = None,
                              device: str = None,
                              run: int = None
                              ):
    df_good_data = vpils_only[vpils_only['r_squared'] >= r2_threshold]

    fig = plt.figure(figsize=(6, 4.5))
    plt.plot(df_good_data.bias_voltage_V, df_good_data.VpiL_Vcm, '-o')
    plt.grid()
    plt.ylabel('V$_{\pi}$L (Vcm)')
    plt.xlabel('Bias Voltage (V)')
    plt.title(
        f"Lot: {lot}\nWafer: {wafer}\nDie: ({die_x},{die_y})     Device: {device}\nRun: {run}     "
        f"Measurement: {meas_id}",
        x=0,
        ha='left',
        fontsize=11
        )
    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _get_dc_vpil_supplementary_plots(vpils_only: pd.DataFrame = None,
                                     df_vpil: pd.DataFrame = None,
                                     df_spectra: pd.DataFrame = None):
    supp_plots_dict = dict()
    supp_plots_dict['R_squared'] = _plot_r2_vs_bias(vpils_only)
    supp_plots_dict['Spectral_Shift_Plots'] = _plot_spectral_shift(df_vpil, df_spectra)

    return supp_plots_dict


def _plot_r2_vs_bias(vpils_only: pd.DataFrame):
    fig = plt.figure(figsize=(6, 4.5))
    plt.plot(vpils_only.bias_voltage_V, vpils_only.r_squared, '-o')
    plt.xlabel('Bias Voltage (V)')
    plt.ylabel('R$^2$')
    plt.grid()
    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)


def _plot_spectral_shift(df_vpil: pd.DataFrame = None,
                         df_spectra: pd.DataFrame = None
                         ):
    num_setpoints = df_vpil.setpoint_num.nunique()

    fig, ax = plt.subplots(figsize=(18, 5 * num_setpoints), nrows=num_setpoints, ncols=3, squeeze=False)

    # Subplot 0: the shifted spectra at each bias point
    for (setpoint, spec_cnt), df_spectrum in df_spectra.groupby(['setpoint_num', 'spectrum_cnt']):
        # print(setpoint-1)
        ax[int(setpoint - 1)][0].plot(df_spectrum.wavelength_m * 1e9, df_spectrum.optical_power_dBm,
                                      label=f'{spec_cnt}: {np.round(df_spectrum.voltage_V_source.unique()[0], 1)}')
        ax[int(setpoint - 1)][0].legend(prop={'size': 7})
        ax[int(setpoint - 1)][0].set_xlabel("Wavelength (nm)")
        ax[int(setpoint - 1)][0].set_ylabel("Power (dBm)")
        ax[int(setpoint - 1)][0].grid()
        ax[int(setpoint - 1)][0].set_ylim(bottom=-70)
        plt.setp(ax[int(setpoint - 1)][0].get_xticklabels(), rotation=30, horizontalalignment='right')

    # Subplot 1, 2
    for setpoint, df_bias_point in df_vpil.groupby('setpoint_num'):

        # Subplot 1: the spectral shift at each step
        ax[int(setpoint - 1)][1].plot(df_bias_point.shift_m * 1e9, '--')

        # Subplot 1: Use different color for the different fine tuning voltage for the plot
        for voltage, df_voltage in df_bias_point.groupby('tuning_voltage_V'):
            ax[int(setpoint - 1)][1].plot(df_voltage.shift_m * 1e9, 'o', label=f'{voltage}V')

        ax[int(setpoint - 1)][1].set_xlabel("Spectrum Number")
        ax[int(setpoint - 1)][1].set_ylabel("Spectral shift (nm)")
        ax[int(setpoint - 1)][1].legend()
        ax[int(setpoint - 1)][1].grid()
        ax[int(setpoint - 1)][1].set_title(f"Bias voltage = {df_bias_point.bias_voltage_V.unique()[0]} V")

        # Subplot 2: spectral shift as a function of fine tuning voltage
        ax[int(setpoint - 1)][2].plot(df_bias_point.tuning_voltage_V, df_bias_point.shift_m * 1e9, 'o--')
        ax[int(setpoint - 1)][2].set_xlabel("Voltage (V)")
        ax[int(setpoint - 1)][2].set_ylabel("Spectral shift (nm)")
        ax[int(setpoint - 1)][2].grid()

    plt.tight_layout()
    plt.close()

    return matplotlib_fig_to_png(fig)
