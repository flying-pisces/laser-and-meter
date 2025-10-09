import operator

import numpy as np
from scipy.interpolate import pchip_interpolate
from flask import current_app

from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.tabular_data import get_column
from maskhub.analysis_functions.measurement.envelope_gc import _gc_foms
from .helpers import getattr_nested


def measurement_status(measurement):
    """Checks the measurement"""
    meta = measurement.test_meta.get("test_station_metadata", {}) if measurement.test_meta else {}
    success = meta.get("measurement_status", 1) == 1
    return dict(success=success, meta=meta)


def optical_power_aligned(measurement):
    """Checks the optical_power_aligned field"""
    meta = measurement.test_meta.get("test_station_metadata", {}) if measurement.test_meta else None
    success = meta.get("optical_power_aligned") != "FAIL"
    return dict(success=success, meta=meta)


def is_bad(measurement):
    """Checks the measurement"""
    meta = dict(is_bad=measurement.is_bad)
    success = measurement.is_bad is not True
    return dict(success=success, meta=meta)


def maximum_value(measurement, x_column="wavelength_m", y_column="optical_power_dBm", threshold=-50):
    """Checks that the maximum value is greater than some threshold"""
    raw_data = measurement_to_dataframe(measurement)
    max_value = np.max(raw_data[y_column])
    success = True if max_value > threshold else False
    meta = dict(max_value=max_value, threshold=threshold)
    return dict(success=success, meta=meta)


def threshold_check(measurement, y_column="optical_power_dBm", numpy_func="max", threshold=-50, comparison="gt"):
    """Checks a computed value against some threshold"""
    raw_data = measurement_to_dataframe(measurement)
    value = float(getattr(np, numpy_func)(raw_data[y_column]))
    success = getattr(operator, comparison)(value, threshold)
    meta = dict(value=value, numpy_func=numpy_func, comparison=comparison, threshold=threshold)
    return dict(success=success, meta=meta)


def slope_check(
    measurement,
    x_column="V_p_amps",
    y_column=("I_p_volts", "sub", "I_m_volts"),
    thresholds=(50, 50),
    thresholds_key=None,
):
    """
    Checks the polyfit-computed slope against lower/upper thresholds.

    NOTE: "thresholds" can be either:
          (1) a tuple pair of (lower_threshold, upper_threshold), or
          (2) a dict whose keys are the values of each measurement's
              attribute specified by "thresholds_key", and whose values
              are tuples of (lower_threshold, upper_threshold)
    """
    meta = dict()

    if thresholds_key:
        if not isinstance(thresholds, dict):
            raise Exception(
                'The "thresholds" parameter must be a JSON object when specifying "thresholds_key"'  # noqa
            )
        thresholds_key_result = getattr_nested(measurement, thresholds_key)
        thresholds = thresholds.get(thresholds_key_result)
        meta.update(thresholds_key=f"{thresholds_key} = {thresholds_key_result!r}")

    lower_threshold, upper_threshold = thresholds
    meta.update(lower_threshold=lower_threshold, upper_threshold=upper_threshold)

    df = measurement_to_dataframe(measurement)

    # Get the slope of the best-fit line.
    x = get_column(df, x_column)
    y = get_column(df, y_column)
    slope, offset = np.polyfit(x, y, 1)

    meta.update(slope=slope)
    success = lower_threshold < slope < upper_threshold
    return dict(success=success, meta=meta)


def iv_resistance_check(
    measurement, compliance_def_pt_pt_dif=1e-15, percent_required_non_compliance=0.2, min_data_points=5, upper_R_threshold=1e7
):
    """
    Checks that the percent of points before the compliance limit is at least "percent_required_non_compliance"
    Checks that the count of data points is great than "min_data_points"
    Checks the polyfit-computed slope against an upper threshold "upper_R_threshold"

    "compliance_def_pt_pt_dif" is used to find the fist point of data that has reached the compliance limit
    """
    # Get the measurement from the maskhub database
    raw_df = measurement_to_dataframe(measurement)

    # Determine whether current or voltage was sourced
    if "voltage_source_applied_V" in raw_df.columns:
        source_type = "voltage"
        x = get_column(raw_df, "voltage_source_applied_V")
        y = get_column(raw_df, "current_measure_A")
    elif "current_source_applied_A" in raw_df.columns:
        source_type = "current"
        x = get_column(raw_df, "current_source_applied_A")
        y = get_column(raw_df, "voltage_measure_V")
    else:
        return dict(success=False, meta={"Error": "Neither voltage nor current source columns found in the data."})

    # Find where the measurement hits the compliance limit
    diffs_y = np.diff(y)
    compliance_indices = np.where(np.abs(diffs_y) < compliance_def_pt_pt_dif)[0]

    # Check if compliance was reached or use all data if none found
    if compliance_indices.size > 0:
        first_compliance_index = compliance_indices[0]
        x_trimmed = x[: first_compliance_index + 1]  # Select data up to and including the first compliance point
        y_trimmed = y[: first_compliance_index + 1]
    else:
        first_compliance_index = -1  # Indicates that the measurement didn't reach a compliance limit
        x_trimmed = x
        y_trimmed = y

    x_10, x_70 = [x_trimmed[int(len(x_trimmed) * p)] for p in (0.1, 0.7)]
    y_10, y_70 = [y_trimmed[int(len(y_trimmed) * p)] for p in (0.1, 0.7)]

    # Calculate the slope (resistance) of the best-fit line for data before the compliance limit
    if len(x_trimmed) < min_data_points:
        success = False
        slope = intercept = resistance = None
        error = "Measurement failed: Not enough data points."
    elif first_compliance_index != -1 and first_compliance_index < len(x) * percent_required_non_compliance:
        success = False
        slope = intercept = resistance = None
        error = "Measurement failed: Reached compliance too quickly."
    elif (y_70 / y_10) / (x_70 / x_10) > 1.05:
        success = False
        slope = intercept = resistance = None
        error = "Measurement failed: IV is not linear."
    else:
        slope, intercept = np.polyfit(x_trimmed, y_trimmed, 1)
        resistance = slope if source_type == "current" else 1 / slope
        if resistance > upper_R_threshold:
            success = False
            error = "Measurement failed: Resistance exceeded threshold."
        else:
            success = True
            error = None

    meta = dict()
    meta.update(
        slope=float(slope) if slope else None,
        intercept=float(intercept) if intercept else None,
        resistance=float(resistance) if resistance else None,
        first_compliance_index=int(first_compliance_index),
        count_data_points=len(x),
    )
    if error:
        meta.update(error=error)

    return dict(success=success, meta=meta)


def saturation_percentage_check(measurement, threshold_percentage, optical_dBm_threshold):
    """Checks whether a percentage of the optical/spectral signal is saturated"""
    raw_data = measurement_to_dataframe(measurement)

    total_rows = raw_data.shape[0]

    if total_rows == 0:
        raise ValueError("Measurement does not appear to have any data points")

    saturated_rows = raw_data[raw_data.optical_power_dBm >= optical_dBm_threshold].shape[0]
    saturated_percentage = (saturated_rows / total_rows) * 100

    meta = dict(
        threshold_percentage=threshold_percentage,
        saturated_percentage=saturated_percentage,
    )
    success = True if saturated_percentage < threshold_percentage else False

    return dict(success=success, meta=meta)


def nan_percentage_check(measurement, threshold_percentage):
    """Checks whether a percentage of the optical/spectral signal is NaN.

    Useful on stations like the GF ILOTS tool that replace over/under-range
    sentinel values reported by Keysight optical power meters with NaN.
    """
    raw_data = measurement_to_dataframe(measurement)

    total_rows = raw_data.shape[0]

    if total_rows == 0:
        raise ValueError("Measurement does not appear to have any data points")

    nan_rows = raw_data.optical_power_dBm.isnull().sum()
    nan_percentage = (nan_rows / total_rows) * 100

    meta = dict(
        threshold_percentage=threshold_percentage,
        nan_percentage=nan_percentage,
    )
    success = True if nan_percentage < threshold_percentage else False

    return dict(success=success, meta=meta)


def low_dark_counts_check(measurement, max_allowed_dark_count_rate=5):
    """
    Checks whether dark counts go to zero at the lowest bias
    voltage for detector PCR tests
    """
    raw_data = measurement_to_dataframe(measurement)

    raw_data_dark_counts = raw_data[raw_data["attenuation_dB"] == 9999]
    index_minimum_bias = raw_data_dark_counts["voltage_source_V"].abs().idxmin()
    row_minimum_bias = raw_data_dark_counts.loc[index_minimum_bias]

    success = row_minimum_bias["count_rate_measured_cps"] <= max_allowed_dark_count_rate
    meta = dict(
        index_minimum_bias=int(index_minimum_bias),
        voltage_source_V=row_minimum_bias["voltage_source_V"],
        current_measure_A=row_minimum_bias["current_measure_A"],
        dark_count_rate_cps=row_minimum_bias["count_rate_measured_cps"],
    )
    return dict(success=success, meta=meta)


def exception_raiser(measurement):
    """Always raises an exception"""
    raise Exception("Something went wrong")


def always_fail(measurement):
    """Always fails"""
    return dict(success=False, meta=dict(foo="bar"))


def optical_power_max_difference_spc(measurement, center_wavelength=1.5601e-06, threshold=2):
    """
    Checks that the power difference between channels found in the Spectrum measurement
    at center_wavelength (m) does not exceed the threshold (dBm)
    """

    # Get Measurement data
    raw_data = measurement_to_dataframe(measurement)

    # Get the power difference between channels
    wavelengths = np.array(raw_data["wavelength_m"])
    indexes = np.where(wavelengths == center_wavelength)
    powers = np.array([raw_data["optical_power_dBm"][i] for i in indexes])[0]
    powers.sort()
    power_diff = float(abs(powers[0] - powers[-1]))

    # Check the success condition and pack the metadata
    success = power_diff <= threshold
    meta = dict(
        center_wavelength=center_wavelength,
        threshold=threshold,
        power_diff=power_diff,
        indexes=[int(i) for i in indexes[0]],
        powers=[float(p) for p in powers],
    )

    return dict(success=success, meta=meta)


def raman_snspd_check(measurement):
    raw_data = measurement_to_dataframe(measurement)
    count_cols = raw_data.filter(regex="Hz")
    success = count_cols.all(axis=None).values()
    return dict(success=success)


def alignment_power_threshold(measurement, threshold_dBm):
    align_power = measurement.test_meta['test_station_metadata']['optical_power_align_dBm']
    meta = align_power, threshold_dBm
    success = align_power >= threshold_dBm
    return dict(success=success, meta=meta)


def alignment_radius_threshold(measurement, threshold_um):
    nano_x = measurement.test_meta['metadata']['sequencer_data']['nanocube_position'][0]
    nano_y = measurement.test_meta['metadata']['sequencer_data']['nanocube_position'][1]
    align_dist = np.sqrt(nano_x**2 + nano_y**2)
    meta = align_dist, threshold_um
    success = align_dist >= threshold_um
    return dict(success=success, meta=meta)



def normalization_check(measurement, ref_input_ch=0, dut_input_ch=1, wl_resampling_resln=1e-9):
    """
    Checks the measurement normalization.
    Measurement fails, if the IL is positive.

    """
    # Get the measurement from the maskhub database
    raw_df = measurement_to_dataframe(measurement)

    if ref_input_ch not in raw_df["optical_in"].unique():
        error = "REF Measurement is not available"
        return dict(success=False, meta={"Error": error})
    elif dut_input_ch not in raw_df["optical_in"].unique():
        error = "DUT Measurement is not available"
        return dict(success=False, meta={"Error": error})
    else:
        # Determine REF and DUT transmission based on input channel
        ref_wav = raw_df[raw_df["optical_in"] == ref_input_ch]["wavelength_m"]
        ref_pow = raw_df[raw_df["optical_in"] == ref_input_ch]["optical_power_dBm"]
        dut_wav = raw_df[raw_df["optical_in"] == dut_input_ch]["wavelength_m"]
        dut_pow = raw_df[raw_df["optical_in"] == dut_input_ch]["optical_power_dBm"]

        wl_start = np.max([np.min(ref_wav), np.min(dut_wav)])
        wl_stop = np.min([np.max(ref_wav), np.max(dut_wav)])
        n_wl_pts = int(np.round((wl_stop - wl_start) / wl_resampling_resln))
        wl_grid = np.linspace(wl_start, wl_stop, n_wl_pts)

        ins_loss = pchip_interpolate(dut_wav, dut_pow, wl_grid) - pchip_interpolate(ref_wav, ref_pow, wl_grid)
        mean_ins_loss = np.mean(ins_loss)

        if ins_loss[ins_loss > 0].any():
            success = False
            error = "Measurement failed: REF has more loss than DUT."
        else:
            success = True
            error = None

    meta = dict()
    meta.update(mean_ins_loss=float(mean_ins_loss) if mean_ins_loss else None)
    if error:
        meta.update(error=error)

    return dict(success=success, meta=meta)


def gc_variability_check(
    measurement, peak_power_range_threshold=2, fit_order=2, bandwidth_dB=3, peak_fit_window_m=20e-9, noise_floor_dBm=-60
):
    """
    Checks GC variability.
    If GC variability is higher than threshold, fails measurement
    Uses the same FOM in envelope_gc analysis method
    """

    # Get Measurement data
    raw_data = measurement_to_dataframe(measurement)

    groups = raw_data.groupby(["optical_in", "optical_out"])
    params_gc_tree = {
        "optical_in": [],
        "optical_out": [],
        "max_wavelength_m": [],
        "max_power_dbm": [],
        "bandwidth_m": [],
        "poly_coeffs": [],
    }

    for (optical_in, optical_out), group_df in groups:
        wavelength_m = group_df["wavelength_m"].values
        power_dB = group_df["optical_power_dBm"].values

        if np.mean(power_dB) > noise_floor_dBm:
            xmax, ymax, bdw, poly_coeff = _gc_foms(
                wavelength_m,
                power_dB,
                fit_order=fit_order,
                bandwidth_dB=bandwidth_dB,
                peak_fit_window_m=peak_fit_window_m,
            )
            params_gc_tree["optical_in"].append(int(optical_in))
            params_gc_tree["optical_out"].append(int(optical_out))
            params_gc_tree["max_wavelength_m"].append(xmax)
            params_gc_tree["max_power_dbm"].append(ymax)
            params_gc_tree["bandwidth_m"].append(None if np.isnan(bdw) else bdw)
            params_gc_tree["poly_coeffs"].append(poly_coeff.tolist())

    pk_pow_range = np.max(params_gc_tree["max_power_dbm"]) - np.min(params_gc_tree["max_power_dbm"])
    pk_wav_range = np.max(params_gc_tree["max_wavelength_m"]) - np.min(params_gc_tree["max_wavelength_m"])
    pk_pow_std = np.std(params_gc_tree["max_power_dbm"])
    pk_wav_std = np.std(params_gc_tree["max_wavelength_m"])

    if pk_pow_range > peak_power_range_threshold:
        success = False
        error = "GC variability is too high"
    else:
        success = True
        error = None

    meta = dict()
    meta.update(
        GC_peak_power_range=float(pk_pow_range),
        GC_peak_power_std=float(pk_pow_std),
        GC_peak_power_range_threshold=float(peak_power_range_threshold),
        GC_peak_wav_std=float(pk_wav_std),
        GC_peak_wav_range=float(pk_wav_range),
        GC_fit_order=int(fit_order),
        GC_fit_bandwidth_dB=float(bandwidth_dB),
        GC_peak_fit_window_m=float(peak_fit_window_m),
        GC_noise_floor_dBm=float(noise_floor_dBm),
    )
    if error:
        meta.update(error=error)

    return dict(success=success, meta=meta)


# smooth data by averaging
def _mean_filter_1d(data, kernel_size=5):
    k = kernel_size // 2
    padded = np.pad(data, (k, k), mode="edge")
    result = np.zeros_like(data)
    for i in range(len(data)):
        window = padded[i : i + kernel_size]
        result[i] = np.mean(window)
    return result


def snr_check(measurement, input_col="<MOKU_FYI>_raw_output_V", groups="Test_Order", limit=1.5, window_size=10, time_list_length=1024):
    raw_df = measurement_to_dataframe(measurement)
    total_rows = raw_df.shape[0]
    if total_rows == 0:
        raise ValueError("Measurement does not appear to have any data points")

    # considering there are cases the time scale length are different, we may need to hardcode 1024 into the heuristic

    raw_df["Test_Order"] = raw_df.index // time_list_length

    # data_smoothed
    raw_smooth = raw_df.groupby(groups)[input_col].transform(lambda y: _mean_filter_1d(y.values, kernel_size=window_size))

    # noise =raw-smooth
    noise = raw_df[input_col] - raw_smooth

    # noise range
    signal_range = np.max(raw_smooth) - np.min(raw_smooth)
    noise_range = np.max(noise) - np.min(noise)
    raw_df["raw_v_smooth"] = raw_smooth
    raw_df["noise"] = noise

    # ratio between noise and signal
    ratio = signal_range / noise_range

    if ratio < limit:
        current_app.logger.info("Fail Heuristic: low tuning signal")
        success = False
    else:
        current_app.logger.info("Success")
        success = True
    return dict(
        success=success,
        meta={
            "signal_max": float(np.max(raw_smooth)),
            "signal_min": float(np.min(raw_smooth)),
            "noise_range": float(noise_range),
            "signal to noise ratio": float(ratio),
        },
    )
