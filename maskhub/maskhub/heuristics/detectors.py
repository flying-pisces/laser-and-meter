import numpy as np
from scipy.stats import pearsonr
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe


def get_measurement_metadata(measurement, metadata_key=None):
    metadata = (
        measurement.test_meta.get(metadata_key, {}) if metadata_key is not None else {}
    )
    return metadata


def compliance_check_RT(measurement):
    """
    checks if device reached compliance at Room Temperature
    TRUE if the measured voltage/current (based on the type of biasing) doesn't reach the compliance limit.
    """
    raw_data = measurement_to_dataframe(measurement)
    meta_data = get_measurement_metadata(measurement, "test_conditions")
    bias_type = meta_data["KeysightB1500"]["source_type"]
    comp_limit = meta_data["KeysightB1500"]["compliance_limit"]

    if bias_type == "voltage":
        raw_data_filtered_current = raw_data[
            raw_data[["current_measure_A", "voltage_source_applied_V"]]
            .notnull()
            .all(axis=1)
        ]
        current_values = raw_data_filtered_current["current_measure_A"]
        success = bool(current_values.max() < 0.99 * comp_limit)
        meta = dict(
            bias_type=bias_type,
            comp_limit=comp_limit,
            max_current_value=current_values.max(),
        )
        return dict(success=success, meta=meta)
    elif bias_type == "current":
        raw_data_filtered_voltage = raw_data[
            raw_data[["voltage_measure_V", "current_source_applied_A"]]
            .notnull()
            .all(axis=1)
        ]
        voltage_values = raw_data_filtered_voltage["voltage_measure_V"]
        success = bool(voltage_values.max() < 0.99 * comp_limit)
        meta = dict(
            bias_type=bias_type,
            comp_limit=comp_limit,
            max_voltage_value=voltage_values.max(),
        )
        return dict(success=success, meta=meta)


def compliance_check_cryo(measurement):
    """
    checks if device reached compliance at cryo
    TRUE if the measured voltage/current (based on the type of biasing) doesn't reach the compliance limit at cryo
    """
    raw_data = measurement_to_dataframe(measurement)
    meta_data = get_measurement_metadata(measurement, "instrument_config")
    bias_type = meta_data["Keithley2612B"]["ch_a_source_type"]
    measure_type = meta_data["Keithley2612B"]["ch_a_measure_type"]
    comp_limit = meta_data["Keithley2612B"]["ch_a_limit_i"]
    if (bias_type == "v") & (measure_type == "i"):
        raw_data_filtered_current = raw_data[
            raw_data[["current_measure_A", "voltage_snspd_measure_V"]]
            .notnull()
            .all(axis=1)
        ]
        current_values = raw_data_filtered_current["current_measure_A"]
        success = bool(current_values.max() < 0.99 * comp_limit)
        meta = dict(
            bias_type=bias_type,
            measure_type=measure_type,
            comp_limit=comp_limit,
            max_current_value=current_values.max(),
        )
        return dict(success=success, meta=meta)
    else:
        success = False
        meta = dict(measure_type=measure_type)
        return dict(success=success, measure_type=measure_type)


def CR_linear_check(measurement):
    """TRUE if there are three consecutive attenuations for which the slope of log_10(counts) vs attenuation = -0.1"""
    df_raw = measurement_to_dataframe(measurement)
    df = df_raw.loc[
        (df_raw["attenuation_dB"] != 9999) & (df_raw["count_rate_measured_cps"] > 0)
    ].copy()

    n = len(df)
    slope_values = []  # List to store slope values
    if n > 3:
        for index in range(n - 2):
            # Select the first three points
            x = df["attenuation_dB"].iloc[index : index + 3]
            y = np.log10(df["count_rate_measured_cps"].iloc[index : index + 3])

            # Calculate the slope using polyfit
            coefficients = np.polyfit(x, y, deg=1)
            slope = coefficients[0]
            slope_values.append(slope)  # Add slope value to the list
            success = bool((0.099 < abs(slope) < 0.101) & (np.sign(slope) == -1))
            # attenuation_values = [x.iloc[0], x.iloc[1], x.iloc[2]]
            attenuation_values = list(x)
            meta = dict(slope=slope, attenuation_values=attenuation_values)

            if success:
                return dict(success=success, meta=meta)
                # If the loop completes without finding a successful condition, return failure
        success = False
        meta = dict(slope_values=slope_values)
        return dict(success=success, meta=meta)
    success = False
    meta = dict(number_of_points=n)
    return dict(success=success, meta=meta)


def CR_max_check(measurement, dcr_multi_factor=10):
    """TRUE if max count rate for full range of attenuation is greater than 10 times the dark count rate"""
    raw_data = measurement_to_dataframe(measurement)
    dark_count_rate = raw_data.loc[
        raw_data["attenuation_dB"] == 9999, "count_rate_measured_cps"
    ].values[0]
    max_counts = raw_data["count_rate_measured_cps"].max()
    success = bool(max_counts > dcr_multi_factor * dark_count_rate)
    meta = dict(max_counts=max_counts, dark_count_rate=dark_count_rate)
    return dict(success=success, meta=meta)


def CR_latch_check(measurement):
    """
    TRUE if count rate at max attenuation(!= 9999) is greater than 0 AND
    count rate =! 0 for 80 percent of the max attenuation
    """
    raw_data = measurement_to_dataframe(measurement)
    raw_data = raw_data.loc[raw_data["attenuation_dB"] != 9999]
    max_attenuation = raw_data["attenuation_dB"].max()
    count_rate_at_max_attn = raw_data.loc[
        raw_data["attenuation_dB"] == max_attenuation, "count_rate_measured_cps"
    ].values[0]
    attn_range = 0.2 * max_attenuation
    attn_range_values = raw_data.loc[
        raw_data["attenuation_dB"] > attn_range, "attenuation_dB"
    ].values
    counts_attn_range_values = raw_data.loc[
        raw_data["attenuation_dB"] > attn_range, "count_rate_measured_cps"
    ].values
    success = bool(
        (count_rate_at_max_attn > 0) & (np.all(counts_attn_range_values > 0))
    )
    # Create a dictionary pairing values in attn_range_values with counts_attn_range_values
    attn_counts_dict = {
        attn: count for attn, count in zip(attn_range_values, counts_attn_range_values)
    }
    meta = dict(
        max_attenuation=max_attenuation,
        count_rate_at_max_attn=count_rate_at_max_attn,
        attn_counts_dict=attn_counts_dict,
    )
    return dict(success=success, meta=meta)


def DCR_nonzero_check(measurement, voltage_low_thresh=1e-3):
    """TRUE if DCR > 0 at last bias before Isw"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[
        (raw_data["attenuation_dB"] == 9999)
        & (raw_data["voltage_snspd_measure_V"] < voltage_low_thresh)
    ]
    last_zero_index = int(filtered_data.index[-1])
    current_measure_A = filtered_data.loc[last_zero_index, "current_measure_A"]
    dark_counts_value = filtered_data.loc[last_zero_index, "count_rate_measured_cps"]
    success = bool(dark_counts_value > 0)
    meta = dict(
        last_zero_volt_index=last_zero_index,
        current_measure_A=current_measure_A,
        dark_counts_value=dark_counts_value,
    )
    return dict(success=success, meta=meta)


def DCR_zero_check(measurement, voltage_low_thresh=1e-3):
    """TRUE if DCR = 0 at last bias point above Isw"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[
        (raw_data["attenuation_dB"] == 9999)
        & (raw_data["voltage_snspd_measure_V"] > voltage_low_thresh)
    ]
    first_nzero_index = int(filtered_data.index[0])
    current_measure_A = filtered_data.loc[first_nzero_index, "current_measure_A"]
    dark_counts_value = filtered_data.loc[first_nzero_index, "count_rate_measured_cps"]
    success = bool(dark_counts_value == 0)
    meta = dict(
        first_nzero_volt_index=first_nzero_index,
        current_measure_A=current_measure_A,
        dark_counts_value=dark_counts_value,
    )
    return dict(success=success, meta=meta)


def DCR_mono_check(measurement, voltage_low_thresh=10e-3, dcr_thresh=50):
    """TRUE if DCR is monotonically increasing with Ibias up to Isw"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[
        (raw_data["attenuation_dB"] == 9999)
        & (raw_data["voltage_snspd_measure_V"] < voltage_low_thresh)
    ]
    last_zero_volt_index = int(filtered_data.index[-1])
    first_dcr_index = raw_data.loc[
        (raw_data["attenuation_dB"] == 9999)
        & (raw_data["count_rate_measured_cps"] > dcr_thresh)
    ].index[0]
    dark_counts = filtered_data.loc[
        first_dcr_index:last_zero_volt_index, "count_rate_measured_cps"
    ]
    success = bool(dark_counts.is_monotonic_increasing)
    meta = dict(dark_counts=list(dark_counts))
    return dict(success=success, meta=meta)


def PCR_nonzero_check(measurement, voltage_low_thresh=1e-3):
    """TRUE if PCR > 0 at large bias current"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[
        (raw_data["attenuation_dB"] != 9999)
        & (raw_data["voltage_snspd_measure_V"] < voltage_low_thresh)
    ]
    last_zero_index = int(filtered_data.index[-1])
    high_bias_index = last_zero_index - 20
    current_measure_A = filtered_data.loc[high_bias_index, "current_measure_A"]
    photon_counts_value = filtered_data.loc[high_bias_index, "count_rate_measured_cps"]
    success = bool(photon_counts_value > 0)
    meta = dict(
        high_I_bias_index=high_bias_index,
        current_measure_A=current_measure_A,
        photon_counts=photon_counts_value,
    )
    return dict(success=success, meta=meta)


def PCR_zero_check(measurement, voltage_low_thresh=1e-3):
    """TRUE if PCR goes to zero when Ibias > Isw"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[
        (raw_data["attenuation_dB"] != 9999)
        & (raw_data["voltage_snspd_measure_V"] > voltage_low_thresh)
    ]
    first_nzero_volt_index = int(filtered_data.index[0])
    current_measure_A = filtered_data.loc[first_nzero_volt_index, "current_measure_A"]
    photon_counts_value = filtered_data.loc[
        first_nzero_volt_index, "count_rate_measured_cps"
    ]
    success = bool(photon_counts_value == 0)
    meta = dict(
        first_nzero_volt_index=first_nzero_volt_index,
        current_measure_A=current_measure_A,
        photon_counts=photon_counts_value,
    )
    return dict(success=success, meta=meta)


def PCR_max_check(measurement, photon_counts_thresh=1e9):
    """TRUE if max PCR < 1 Ghz"""
    raw_data = measurement_to_dataframe(measurement)
    filtered_data = raw_data.loc[(raw_data["attenuation_dB"] != 9999)]
    photon_counts_value_max = filtered_data["count_rate_measured_cps"].max()
    success = bool(photon_counts_value_max < photon_counts_thresh)
    meta = dict(max_photon_counts=photon_counts_value_max)
    return dict(success=success, meta=meta)


def I_sw_check(measurement, Isw_thresh_low=1e-6, Isw_thresh_high=30e-6):
    """TRUE if switching current is between 1-30 muA"""
    raw_data = measurement_to_dataframe(measurement)
    sc_currents = raw_data.loc[
        raw_data["voltage_snspd_measure_V"].abs() < 0.010, "current_measure_A"
    ]
    sc_voltages = raw_data.loc[
        raw_data["voltage_snspd_measure_V"].abs() < 0.010, "voltage_snspd_measure_V"
    ]
    if len(sc_currents) > 0:
        switching_current = sc_currents.abs().max()
        success = bool(Isw_thresh_low < switching_current < Isw_thresh_high)
        meta = dict(current_switch=switching_current)
        return dict(success=success, meta=meta)
    success = False
    meta = dict(sc_voltages=sc_voltages)
    return dict(success=success, meta=meta)


def R_sc_check(measurement, R_sc_thresh=10, v_thresh=0.010):
    """TRUE if the superconducting resistance is less than 10 ohms"""
    raw_data = measurement_to_dataframe(measurement)
    df = raw_data
    df["v"] = df["voltage_snspd_measure_V"]
    df["i"] = df["current_measure_A"]

    df["sc"] = df.v.abs() < v_thresh

    # filter out points as in psida analysis for cryo IV
    df["filtered_out"] = (
        (df.v > df[df["sc"]].v.quantile(0.75)) | (df.v < df[df["sc"]].v.quantile(0.25))
    ) & (df.i.abs() < df[df["sc"]].i.abs().quantile(0.8))

    sc_currents = df[df["sc"] & ~df["filtered_out"]].i
    sc_voltages = df[df["sc"] & ~df["filtered_out"]].v
    if len(sc_currents) > 0:
        slope, intercept = np.polyfit(sc_currents, sc_voltages, 1)
        success = bool(slope < R_sc_thresh)
        meta = dict(resistance_sc=slope)
        return dict(success=success, meta=meta)
    success = False
    meta = dict(sc_voltages=sc_voltages)
    return dict(success=success, meta=meta)


def IV_linear_check(measurement, p_value_sig=0.05, corr_lin_lb=0.99):
    """
    TRUE if current vs voltage is linear.
    If p_value is less than 0.05 the linear correlation is statistically significant.
    If the pearson correlation is close to 1 or -1, the correlation is linear.
    """
    raw_data = measurement_to_dataframe(measurement)
    raw_data_filtered = raw_data[
        raw_data[["current_measure_A", "voltage_source_applied_V"]]
        .notnull()
        .all(axis=1)
    ]
    current_values = raw_data_filtered["current_measure_A"]
    voltage_values = raw_data_filtered["voltage_source_applied_V"]
    if (len(current_values) > 5) & (len(voltage_values) > 5):
        correlation, p_value = pearsonr(current_values, voltage_values)
        slope, intercept = np.polyfit(current_values, voltage_values, 1)
        success = bool((p_value < p_value_sig) & (correlation > corr_lin_lb))
        meta = dict(p_value=p_value, pearson_correlation=correlation, resistance=slope)
    return dict(success=success, meta=meta)


def open_IV_check_RT(measurement, threshold=1e-5):
    """Checks a computed value against some threshold"""
    raw_data = measurement_to_dataframe(measurement)
    current_measure_a = raw_data["current_measure_A"]
    current_max = max(abs(current_measure_a))
    success = bool(current_max > threshold)
    meta = dict(current_max=current_max, threshold=threshold)
    return dict(success=success, meta=meta)


def time_trace_mode_check(measurement):
    """TRUE if the acquire mode is set to average for single SNSPD time trace measurements"""
    meta_data = get_measurement_metadata(measurement, "test_run")
    measurement_type_name = meta_data["measurement_type_name"]
    test_conditions_dict = get_measurement_metadata(measurement, "test_conditions")
    for key_value_pair in test_conditions_dict.values():
        if "acquire_mode" in key_value_pair:
            acquire_mode_value = key_value_pair["acquire_mode"]
            break
    else:
        acquire_mode_value = None
    success = bool(acquire_mode_value == "average")
    meta = dict(
        measurement_type_name=measurement_type_name,
        acquire_mode_value=acquire_mode_value,
    )
    return dict(success=success, meta=meta)


def time_trace_signal_check(
    measurement, time_window=2e-9, voltage_mean_thresh=5e-3, voltage_max_thresh=50e-3
):
    """TRUE if the mean of the oise floor is less than 5 mA and if there is a voltage signal higher than 50 mA"""
    raw_data = measurement_to_dataframe(measurement)
    list_of_dataframes = _split_dataframe_by_combinations(raw_data)

    meta = {}

    for idx, dataframe in enumerate(list_of_dataframes):
        attenuation = dataframe["optical_attenuation_dB"].iloc[0]
        current = dataframe["current_measure_A"].iloc[0]
        result = _timetrace_signal_check_single(
            dataframe, time_window, voltage_mean_thresh, voltage_max_thresh
        )
        meta[f"DataFrame{idx+1}"] = (
            f"Attenuation: {attenuation}, Current: {current}, Result: {result}"
        )

    # Check if the result is True for any of the dataframes
    success = any(
        _timetrace_signal_check_single(
            dataframe, time_window, voltage_mean_thresh, voltage_max_thresh
        )
        for dataframe in list_of_dataframes
    )
    return dict(success=success, meta=meta)


def _timetrace_signal_check_single(
    single_df, time_window, voltage_mean_thresh, voltage_max_thresh
):
    max_attenuation = single_df["optical_attenuation_dB"].max()
    first_time = single_df["time_s"].iloc[0]
    last_time = first_time + time_window
    ref_voltage_values = single_df.loc[
        (single_df["voltage_source_V"] == 0)
        & (single_df["optical_attenuation_dB"] == max_attenuation),
        "ch1_voltage",
    ]
    selected_voltage = single_df.loc[single_df["time_s"] <= last_time, "ch1_voltage"]
    mean_voltage = abs(np.mean(selected_voltage))
    max_voltage = single_df["ch1_voltage"].max()
    if len(ref_voltage_values) == 0:
        voltage_offset = 0
    else:
        voltage_offset = np.mean(ref_voltage_values)
    success = (mean_voltage < voltage_mean_thresh + voltage_offset) & (
        max_voltage > voltage_max_thresh
    )
    return success


def _split_dataframe_by_combinations(whole_df):
    # Group the DataFrame by unique combinations of 'optical_attenuation_dB' and 'current_measure_A'
    grouped = whole_df.groupby(["optical_attenuation_dB", "current_measure_A"])
    # Create a list of DataFrames, each containing a unique combination of 'optical_attenuation_dB' 'current_measure_A'
    dataframes_list = [group_df.reset_index(drop=True) for _, group_df in grouped]
    return dataframes_list
