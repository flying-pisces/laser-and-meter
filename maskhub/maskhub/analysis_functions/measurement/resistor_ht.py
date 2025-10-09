"""
Maskhub Analysis
Resistor High Temperature Measurements

Starting from the resistor IV code and making modifications to capture the burn in heater measurements
October 2024 - Initial release

"""

__author__ = "Behzad Khanaliloo"
__maintainer__ = "Behzad Khanaliloo"
__date__ = "October, 2024"

import matplotlib.pyplot as plt
import scipy
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub import models


def _round_to_significant_digit(number: float, digits: int) -> float:
    """
    round a float number to a specified number of sig figs

    Args:
        number (float): a floating point number
        digits (int): an integer number of sig figs

    Returns:
        float:
            the input integer, rounded off to the specified number of sig figs
    """
    return float("%s" % float(f"%.{digits}g" % number))


def resistor_ht(measurement_id: int, n_zero_bias: int = 5, tcr: int = 0.00146,
                max_temperature: int = 700) -> AnalysisFunctionOutput:
    """
    Main routine. Heater temperature vs power and current, Linear fit and error of electrical IV data
    This function has an associated analysis view (analysis_resistor_ht).

    Args:
        measurement_id (int): Measurement ID (integer)
        n_zero_bias (int): number of points to use to extract low-bias resistance
        tcr (int): Temperature Coefficient of Resistance, default is for NiSi-based 300mm 45SPQ GF stack
        max_temperature (int): maximum temperature that heater can achieve before burning

    Returns:
        An 'AnalysisFunctionOutput'
        object, which has the following attributes within :code:`output`::

            {
                'iv_applied_unit': str,             # flag identifying applied units
                'iv_measured_unit': str,            # flag identifying measured units
                'resistance_zero_bias': float,      # V = IR, fitted line slope for zero bias
                'r_squared_zero_bias': float,       # V = IR, fitted line error for zero bias
                'dr_dp_zero_bias': float,           # dR/dP, fitted line slope for zero bias
                'dr_dp_r_squared_zero_bias': float, # dR/dP r_squared, fitted line error for zero bias
                'power_mw_max': float,              # max power at 700K heater temperature
                'current_mA_max': float,            # max current at 700K heater temperature
                'resistance_max': float,            # maximum resistance at 700K heater temperature
                'temperature_max': int,             # maximum temperature
                'temperature_1mA': float,           # temperature at 1mA
            }

    Owner:
        Behzad Khanaliloo (bkhanaliloo@psiquantum.com)
    """

    # init the required and optional function outputs
    results = dict()
    summary_plot = None
    supplementary_plots = None

    # scrape the measurement from the maskhub database
    measurement = models.Measurement.query.get(measurement_id)
    raw_df = measurement_to_dataframe(measurement)

    # get relevant parameters of interest
    # (depending if current or voltage was sourced in the experiment)
    if "voltage_source_V" in raw_df.keys():
        applied_unit = "voltage (V)"
        measured_unit = "current (A)"
        measured_value = raw_df["current_measure_A"]
        # y_label = "current_measure_A (A)"

        # Handle the snspd corner case
        if "voltage_snspd_measure_V" in raw_df.keys():
            applied_value = raw_df["voltage_snspd_measure_V"]
            x_label = "voltage_snspd_measure_V (V)"
        else:
            applied_value = raw_df["voltage_source_applied_V"]
            x_label = "voltage_source_applied_V (V)"

    elif "current_source_A" in raw_df.keys():
        applied_unit = "current (A)"
        measured_unit = "voltage (V)"
        applied_value = raw_df["current_source_applied_A"]
        measured_value = raw_df["voltage_measure_V"]
        x_label = "current_source_applied_A"
        # y_label = "voltage_measure_V"

    # Joule heating
    nonzero_indices = applied_value != 0
    measured_value_filtered = measured_value[nonzero_indices]
    applied_value_filtered = applied_value[nonzero_indices]
    power = measured_value_filtered * applied_value_filtered
    resistance_ = measured_value_filtered / applied_value_filtered

    # zero-bias resistance and dr_dp
    slope_zero_bias, intercept_, r_value_zero_bias, p_, std_ = scipy.stats.linregress(
        applied_value[0:n_zero_bias], measured_value[0:n_zero_bias]
    )
    resistance_zero_bias = slope_zero_bias if x_label == "current_source_applied_A" else 1 / slope_zero_bias

    slope_nl_zero_bias, intercept_, r_value_nl_zero_bias, p_, std_ = scipy.stats.linregress(
        power[0:n_zero_bias], resistance_[0:n_zero_bias]
    )
    power_mw = power * 1000
    temp = ((resistance_ - resistance_zero_bias) / resistance_zero_bias)/tcr + 300

    nearest_index = (temp - max_temperature).abs().idxmin()
    index_1mA = (applied_value_filtered - 0.001).abs().idxmin()
    # Build the required results.output dictionary
    results["iv_applied_unit"] = applied_unit
    results["iv_measured_unit"] = measured_unit
    results["resistance_zero_bias"] = resistance_zero_bias
    results["r_squared_zero_bias"] = r_value_zero_bias
    results["dr_dp_zero_bias"] = slope_nl_zero_bias
    results["dr_dp_r_squared_zero_bias"] = r_value_nl_zero_bias
    results["power_mw_max"] = power_mw[nearest_index]
    results["current_mw_max"] = applied_value_filtered[nearest_index]*1000
    results["resistance_max"] = resistance_[nearest_index]
    results["temperature_max"] = max_temperature
    results["temperature_1mA"] = temp[index_1mA]
    newline_char = "\n"

    # Generate the required primary plot
    fig_primary = plt.figure(figsize=(6.2, 4.8))
    plt.plot(applied_value_filtered[temp < 750]*1000, temp[temp < 750], ".-",
             label="raw data - truncated at 750C")
    plt.xlabel('I (mA)')
    plt.ylabel('Temperature (K)')
    plt.legend(loc="upper left")
    plt.title(
        f'''Main Plot: Temperature vs Current_mA, Measurement_ID = {measurement_id}{newline_char}
        Lot_ID = {measurement.die.wafer.lot.name}, Wafer_ID = {measurement.die.wafer.name}{newline_char}
        Run_ID = {measurement.run_id}{newline_char}
        Die_ID = {measurement.die.name}, Device_ID = {measurement.device.cell.name}'''  # noqa
    )
    plt.grid()
    # plt.savefig('Temperature_vs_CurrentmA.png')
    plt.close()
    summary_plot = matplotlib_fig_to_png(fig_primary)

    fig_TvsP = plt.figure(figsize=(6.2, 4.8))
    plt.plot(power[temp < 750]*1000, temp[temp < 750], ".-", label="raw data - truncated at 750C")
    plt.xlabel('Power (mW)')
    plt.ylabel('Temperature (K)')
    plt.legend(loc="upper left")
    plt.title(
        f'''Main Plot: Temperature vs Current_mA, Measurement_ID = {measurement_id}{newline_char}
        Lot_ID = {measurement.die.wafer.lot.name}, Wafer_ID = {measurement.die.wafer.name}{newline_char}
        Run_ID = {measurement.run_id}{newline_char}
        Die_ID = {measurement.die.name}, Device_ID = {measurement.device.cell.name}'''  # noqa
    )
    plt.grid()
    # plt.savefig('Temperature_vs_PowermW.png')
    plt.close()

    fig_RvsI = plt.figure(figsize=(6.2, 4.8))
    plt.plot(applied_value_filtered*1000, resistance_, ".-",
             label="raw data")
    plt.xlabel('I (mA)')
    plt.ylabel('Resistance (Ohm)')
    plt.legend(loc="upper left")
    plt.title(
        f'''Main Plot: Temperature vs Current_mA, Measurement_ID = {measurement_id}{newline_char}
        Lot_ID = {measurement.die.wafer.lot.name}, Wafer_ID = {measurement.die.wafer.name}{newline_char}
        Run_ID = {measurement.run_id}{newline_char}
        Die_ID = {measurement.die.name}, Device_ID = {measurement.device.cell.name}'''
    )
    plt.grid()
    # plt.savefig('Resistance_vs_CurrentmA.png')
    plt.close()

    fig_VvsI = plt.figure(figsize=(6.2, 4.8))
    plt.plot(applied_value_filtered*1000, measured_value_filtered, ".-", label="raw data")
    plt.xlabel('I (mA)')
    plt.ylabel('Voltage (V)')
    plt.legend(loc="upper left")
    plt.title(
        f'''Main Plot: Temperature vs Current_mA, Measurement_ID = {measurement_id}{newline_char}
        Lot_ID = {measurement.die.wafer.lot.name}, Wafer_ID = {measurement.die.wafer.name}{newline_char}
        Run_ID = {measurement.run_id}{newline_char}
        Die_ID = {measurement.die.name}, Device_ID = {measurement.device.cell.name}'''
    )
    plt.grid()
    # plt.savefig('Voltage_vs_CurrentmA.png')
    plt.close()

    fig_PvsI = plt.figure(figsize=(6.2, 4.8))
    plt.plot(applied_value_filtered*1000, power_mw, ".-", label="raw data")
    plt.xlabel('I (mA)')
    plt.ylabel('Power (mW)')
    plt.legend(loc="upper left")
    plt.title(
        f'''Main Plot: Temperature vs Current_mA, Measurement_ID = {measurement_id}{newline_char}
        Lot_ID = {measurement.die.wafer.lot.name}, Wafer_ID = {measurement.die.wafer.name}{newline_char}
        Run_ID = {measurement.run_id}{newline_char}
        Die_ID = {measurement.die.name}, Device_ID = {measurement.device.cell.name}'''
    )
    plt.grid()
    # plt.savefig('PowermW_vs_CurrentmA.png')
    plt.close()
    supplementary_plots = matplotlib_fig_dict_to_png_dict(
        {"Supplementary Plot: Temperature vs Power": fig_TvsP,
         "Supplementary Plot: Resistance vs Current": fig_RvsI,
         "Supplementary Plot: Voltage vs Current": fig_VvsI,
         "Supplementary Plot: Power vs Current": fig_PvsI
         })

    return AnalysisFunctionOutput(
        output=results,
        summary_plot=summary_plot,
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
    )
