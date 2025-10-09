from typing import Optional
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe


def get_measurement_metadata(measurement, metadata_key=None):
    metadata = (
        measurement.test_meta.get(metadata_key, {}) if metadata_key is not None else {}
    )
    return metadata


def get_range(
    measurement,
    y_column: str,
    query_filter: Optional[str] = None,
) -> float:
    raw_data = measurement_to_dataframe(measurement)
    if query_filter:
        raw_data = raw_data.query(query_filter)
    return float(raw_data[y_column].max() - raw_data[y_column].min())


def mueller_power_range_check(
    measurement,
    threshold_dB: float = 0.05,
):
    power_range_dB = get_range(measurement, "output_power_dBm", "sweep_type == 2 and device_output_port == 'sum'")

    if power_range_dB <= threshold_dB:
        success = True
        error = None
    else:
        success = False
        error = f"Range of optical output power at Mueller SOP is is too high ({power_range_dB} dB > {threshold_dB} dB)"

    meta = dict(range=threshold_dB, error=error)

    return dict(success=success, meta=meta)


def tuner_iv_compliance_check(
    measurement
):
    success = True
    error = None
    raw_data = measurement_to_dataframe(measurement=measurement)
    range_V = get_range(measurement=measurement, y_column="voltage_measure_V")

    compliance_status = raw_data["in_compliance"]

    for index, status in enumerate(compliance_status):
        if status is True:
            success = False
            error = f"Compliance status out of range at column {index} in the raw data."
            break
        else:
            continue

    meta = dict(range=range_V, error=error)

    return dict(success=success, meta=meta)
