import numpy as np
import pandas as pd


fine_device_assignments = ["amzi"]

veryfine_device_assignments = ["disk", "ring", "resonator", "racetrack", "lpv"]

ultrafine_device_assignments = ["photothermal", "racetrack", "rctr"]

optical_coarse = pd.DataFrame(
    np.array(
        [
            ["optical_cband_coarse", "wavelength_start", 1.50e-06, "m"],
            [None, "wavelength_stop", 1.60e-06, "m"],
            [None, "wavelength_step", 1.00e-10, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 2.00e-07, "m/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

optical_fine = pd.DataFrame(
    np.array(
        [
            ["optical_cband_fine", "wavelength_start", 1.50e-06, "m"],
            [None, "wavelength_stop", 1.60e-06, "m"],
            [None, "wavelength_step", 1.00e-11, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 2.00e-07, "nm/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

optical_veryfine = pd.DataFrame(
    np.array(
        [
            ["optical_cband_veryfine", "wavelength_start", 1.50e-06, "m"],
            [None, "wavelength_stop", 1.60e-06, "m"],
            [None, "wavelength_step", 2.00e-12, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 1.00e-07, "m/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

optical_ultrafine = pd.DataFrame(
    np.array(
        [
            ["optical_cband_ultrafine", "wavelength_start", 1.52e-06, "m"],
            [None, "wavelength_stop", 1.58e-06, "m"],
            [None, "wavelength_step", 2.00e-13, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 40e-09, "m/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

optical_hyperfine = pd.DataFrame(
    np.array(
        [
            ["optical_cband_ultrafine", "wavelength_start", 1.52e-06, "m"],
            [None, "wavelength_stop", 1.58e-06, "m"],
            [None, "wavelength_step", 1.00e-13, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 20e-09, "m/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

optical_narrow = pd.DataFrame(
    np.array(
        [
            ["optical_cband_narrow", "wavelength_start", 1.52e-06, "m"],
            [None, "wavelength_stop", 1.57e-06, "m"],
            [None, "wavelength_step", 1.00e-12, "m"],
            [None, "sweep_power", 0, "db"],
            [None, "range", -10, "db"],
            [None, "sweep_number_scans", 1, "int>0"],
            [None, "sweep_speed", 2.00e-07, "m/s"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

electrical_default_2wire = pd.DataFrame(
    np.array(
        [
            ["electrical_default_2wire", "source_type", "'current'", "Current"],
            [None, "start", 0, "Amps"],
            [None, "stop", 1E-3, "Amps"],
            [None, "n_samples", 101, "Integer"],
            [None, "compliance_limit", 5, "Volts"],
            [None, "source_range", 11, "Integer"],
            [None, "measure_range", 11, "Integer"],
            [None, "sense_mode", "'2-wire'", "String"],
            [None, "adc_type", "'resolution'", "String"],
            [None, "measurement_delay", 1e-3, "Seconds"],
            [None, "integration_number", 50, "Integer"],
            [None, "module_force_hi", "'SMU_1_F'", "String"],
            [None, "module_force_lo", "'GNDU_F'", "String"],
            [None, "module_sense_hi", "'SMU_1_S'", "String"],
            [None, "module_sense_lo", "'GNDU_S'", "String"],
            [None, "contact_check_voltage", 10e-3, "Volts"],
            [None, "contact_check_compliance_limit", 1e-3, "Amps"],
            [None, "adc_mode", "'manual'", "String"],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)

electrical_default_4wire = pd.DataFrame(
    np.array(
        [
            ["electrical_default_4wire", "source_type", "'voltage'", "Voltage"],
            [None, "compliance_limit", 1.1e-3, "Amps"],
            [None, "source_range", 0, "Integer"],
            [None, "measure_range", 0, "Integer"],
            [None, "sense_mode", "'4-wire'", "String"],
            [None, "adc_type", "'resolution'", "String"],
            [None, "integration_number", 50, "Integer"],
            [None, "module_force_hi_1", "'SMU_1_F'", "String"],
            [None, "module_force_hi_2", "'SMU_2_F'", "String"],
            [None, "module_force_lo", "'GNDU_F'", "String"],
            [None, "module_sense_hi_1", "'SMU_1_S'", "String"],
            [None, "module_sense_hi_2", "'SMU_2_S'", "String"],
            [None, "module_sense_lo", "'GNDU_S'", "String"],
            [None, "contact_check_voltage", 10e-3, "Volts"],
            [None, "contact_check_compliance_limit", 1e-3, "Amps"],
            [None, "bias_heater_1", "[]", "List"],
            [None, "bias_heater_2", "[]", "List"],
            [None, "adc_mode", "'manual'", "String"],
            [None, "spot_delay_time", 0, None],
        ]
    ),
    columns=["Group Name", "Key", "Parameter", "Units"],
)


def add_settings_to_config_defaults(additonal_settings):
    defaults = [
        optical_coarse,
        optical_fine,
        optical_veryfine,
        optical_ultrafine,
        optical_hyperfine,
        optical_narrow,
        electrical_default_2wire,
        electrical_default_4wire,
    ]
    for item in additonal_settings:
        defaults.append(item)

    return pd.concat(defaults)


COLUMN_ORDER = [
    "device_group_id",
    "device_id",
    "device_mask_x_um",
    "device_mask_y_um",
    "align_optical_mask_x_um",
    "align_optical_mask_y_um",
    "align_electrical_mask_x_um",
    "align_electrical_mask_y_um",
    "device_metadata",
    "test_method",
    "test_conditions_KeysightLMS",
    "system_api",
    "test_conditions_DiConMXR",
    "test_conditions_KeysightN7786C",
    "test_conditions_KeysightN776XA",
    "test_conditions_KeysightB1500",
    "test_conditions_KeysightB2200",
    "analysis_method",
    "analysis_keys",
]
