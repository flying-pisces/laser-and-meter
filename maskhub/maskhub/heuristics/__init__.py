import sys
import traceback
import inspect
import requests


from flask import current_app, flash, redirect, request, url_for
from maskhub import jobs, models
from maskhub.api.v2.heuristics import schemas
from maskhub.counting import delete_cached
from .helpers import getattr_nested
from . import functions as fun
from . import snspd_iv
from . import detectors
from . import noise_ratio_check_spectrum
from . import subsystem_validation

FUNCTIONS = [
    fun.iv_resistance_check,
    fun.measurement_status,
    fun.optical_power_aligned,
    fun.is_bad,
    fun.maximum_value,
    fun.threshold_check,
    snspd_iv.snspd_iv,
    noise_ratio_check_spectrum.noise_ratio_check,
    fun.slope_check,
    fun.saturation_percentage_check,
    fun.nan_percentage_check,
    fun.always_fail,
    fun.exception_raiser,
    fun.low_dark_counts_check,
    fun.optical_power_max_difference_spc,
    fun.raman_snspd_check,
    fun.alignment_power_threshold,
    fun.alignment_radius_threshold,
    fun.normalization_check,
    fun.gc_variability_check,
    fun.snr_check,
    detectors.DCR_mono_check,
    detectors.DCR_zero_check,
    detectors.DCR_nonzero_check,
    detectors.PCR_max_check,
    detectors.PCR_zero_check,
    detectors.PCR_nonzero_check,
    detectors.compliance_check_RT,
    detectors.compliance_check_cryo,
    detectors.CR_linear_check,
    detectors.CR_max_check,
    detectors.CR_latch_check,
    detectors.I_sw_check,
    detectors.R_sc_check,
    detectors.IV_linear_check,
    detectors.open_IV_check_RT,
    detectors.time_trace_mode_check,
    detectors.time_trace_signal_check,
    subsystem_validation.mueller_power_range_check,
    subsystem_validation.tuner_iv_compliance_check,
]
FUNCTION_LOOKUP = {f.__name__: f for f in FUNCTIONS}


def init_app(app):
    """Initialize the app"""
    app.add_template_global(sys.modules[__name__], "heuristics")


def compare(measurement, key, expected_value):
    """
    Compare the potentially-nested attribute of "measurement" specified
    by "key" with the given "expected_value".
    """
    actual = getattr_nested(measurement, key)
    if isinstance(expected_value, list):
        return actual in expected_value
    return actual == expected_value


def match(heuristic_d, measurement):
    """Check if criteria match for a measurement"""
    if not isinstance(heuristic_d, dict):
        return False
    criteria = heuristic_d.get("criteria")
    if not isinstance(criteria, dict):
        return False
    return all(compare(measurement, key, expected_value) for key, expected_value in criteria.items())


def calculate_heuristic_result(heuristic_d, measurement):
    """Calculates a heuristic on a measurement and returns the result"""
    result = models.HeuristicResult(
        heuristic_id=heuristic_d["id"],
        measurement=measurement,
    )

    # This is user code, it will fail sometimes
    try:
        function = FUNCTION_LOOKUP[heuristic_d["function"]]
        response = function(measurement, **heuristic_d["parameters"])
        result.success = response["success"]
        result.meta = response["meta"]
    except Exception:
        result.success = False
        result.meta = {}
        result.exception = traceback.format_exc()

    # If heuristic fail not due to an exception, mark measurement as bad
    if result.success is False and not result.exception:
        measurement.is_bad = True

    return result


def badge(summary):
    """Render a summary as a badge"""
    not_none = [r for r in summary if r is not None]
    success = all(r.success for r in not_none)
    loaded = None not in summary
    empty = len(summary) == 0
    error = any(r.exception for r in not_none)
    if empty:
        msg = "No heuristics defined for this measurement"
    elif not loaded:
        msg = "Loading..."
    elif success:
        msg = "All heuristics passed the test"
    else:
        msg = ", ".join(r.heuristic.message for r in not_none if not r.success)
    return dict(empty=empty, loaded=loaded, success=success, error=error, message=msg)


def get_heuristic_table():
    """Gets the list of all heuristics, in a static form"""
    heuristics = models.Heuristic.query.all()
    return schemas.Heuristic().dump(heuristics, many=True)


def get_computed_heuristic_results(measurement):
    return {r.heuristic.id: r for r in measurement.heuristic_results}


def get_matching_heuristics(measurement, heuristic_table):
    return [h for h in heuristic_table if match(h, measurement)]


def get_computed_matching_heuristics(measurement, heuristic_table):
    computed_heuristics = get_computed_heuristic_results(measurement)
    matching_heuristics = get_matching_heuristics(measurement, heuristic_table)
    return [computed_heuristics[h["id"]] for h in matching_heuristics if h["id"] in computed_heuristics]


def match_and_calculate_new_heuristics(measurement, heuristic_table):
    computed_heuristics = get_computed_heuristic_results(measurement)
    matching_heuristics = get_matching_heuristics(measurement, heuristic_table)
    for h in matching_heuristics:
        if h["id"] not in computed_heuristics:
            result = calculate_heuristic_result(h, measurement)
            models.db.session.add(result)
            models.db.session.commit()
            delete_cached(models.Run, measurement.run_id, None)

    return get_computed_heuristic_results(measurement)


def lookup_code(function):
    """Looks up the code for the function"""
    function = FUNCTION_LOOKUP[function]
    return inspect.getsource(function)


def summary_blocking(measurement_id):
    """Get the summary, blocking, from a numeric ID"""
    heuristic_table = get_heuristic_table()
    measurement = models.Measurement.query.get(measurement_id)
    return match_and_calculate_new_heuristics(measurement, heuristic_table)


def calculate_measurement_heuristics(measurement_id, job_id=None):
    """Just wraps heuristic calculation with progress updates"""
    jobs.set_progress(0, "Calculating...", job_id)
    summary_blocking(measurement_id)
    jobs.set_progress(100, "Done.", job_id)


def trigger_measurement_heuristics_job(measurement_id: int):
    """Launch a background job to analyze data quality"""
    job_type = models.CloudJobType.heuristic.value
    message_body = dict(
        measurement_id=measurement_id,
        job_type=job_type,
        target_model=models.Measurement.model_name,
    )
    return jobs.enqueue_or_trigger(
        calculate_measurement_heuristics,
        name=f"Evaluating heuristics for measurement #{measurement_id}",
        message_body=message_body,
    )


def calculate_run_heuristics(run_id, job_id=None) -> None:
    """This is the actual job which checks the run"""
    jobs.set_progress(0, "Loading run", job_id)
    _trigger_run_heuristics(run_id)
    jobs.set_progress(100, "Done", job_id)


def trigger_run_heuristics_job(run_id):
    name = f"Evaluating heuristics for run #{run_id}"
    job_type = models.CloudJobType.heuristic.value
    message_body = dict(run_id=run_id, job_type=job_type, target_model=models.Run.model_name)

    jobs.enqueue_or_trigger(calculate_run_heuristics, name=name, message_body=message_body)

    if request.referrer:
        flash(f"Successfully triggered heuristics for run {run_id}.")
        return redirect(url_for("frontend.run", run_id=run_id))

    else:
        return {"Success": run_id}


def _trigger_run_heuristics(run_id: int):
    url = f"{current_app.config.get('API_URL')}/runs/{run_id}/calculate_heuristics"
    if current_app.config["TESTING"]:
        response = requests.post(url)
    else:
        response = requests.post(url, headers={"X-API-KEY": current_app.config.get("LAMBDA_API_TOKEN")})

    return response
