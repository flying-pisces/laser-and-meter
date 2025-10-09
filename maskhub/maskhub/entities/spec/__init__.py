import bisect
import json
import string
from maskhub import models, jobs
from maskhub.heuristics import match
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class SpecLimit(SQLAlchemyAutoSchema):
    """Marshmallow schema to represent a spec limit"""

    class Meta:
        model = models.SpecLimit


def trigger_bulk_evaluate_specs_job(analyses):
    message_body = dict(job_type=models.CloudJobType.spec.value, analyses=analyses, target_model=models.Analysis.model_name)
    return jobs.enqueue_or_trigger(
        bulk_match_specs_and_bin_results,
        name=f"Spec matching on {len(analyses)} analyses",
        message_body=message_body,
    )


def bulk_match_specs_and_bin_results(analyses, job_id=None):
    jobs.set_progress(0, f"Beginning match on {len(analyses)} analyses.", job_id)
    for analysis in analyses:
        match_specs_and_bin_results(analysis)
    jobs.set_progress(100, "Finished matching analyses.", job_id)


def trigger_evaluate_specs_job(analysis):
    message_body = dict(job_type=models.CloudJobType.spec.value, analysis=analysis, target_model=models.Analysis.model_name)
    return jobs.enqueue_or_trigger(
        match_specs_and_bin_results_job,
        name=f"Spec matching on analysis # {analysis.id}",
        message_body=message_body,
    )


def match_specs_and_bin_results_job(analysis, job_id=None):
    jobs.set_progress(0, f"Beginning match on analysis # {analysis.id}.", job_id)
    match_specs_and_bin_results(analysis)
    jobs.set_progress(100, "Finished matching specs to analysis.", job_id)


def match_specs_and_bin_results(analysis):
    """Get the summary, blocking, from a numeric ID"""
    query = models.SpecLimit.query.filter(models.SpecLimit.analysis_function.ilike(analysis.function_name))
    spec_limits = query.filter(models.SpecLimit.is_latest).all()
    spec_limit_table = SpecLimit().dump(spec_limits, many=True)
    computed_spec_limits = [sr.spec_limit.id for sr in analysis.spec_limit_results]
    matching_spec_limits = [s for s in spec_limit_table if match(s, analysis)]
    for s in matching_spec_limits:
        if s["id"] not in computed_spec_limits:
            grade = calculate_spec_result(s, analysis)
            result = models.SpecLimitResult(
                spec_limit_id=s["id"],
                analysis_id=analysis.id,
                grade=grade,
            )
            models.db.session.add(result)
    models.db.session.commit()


def calculate_spec_result(spec_d, analysis):
    value = analysis.output.get(spec_d.get("analysis_key"))
    return bin(value, spec_d)


def use_list_strategy(value, bin_list_strategy):
    if bin_list_strategy == models.BinListStrategies.list_first.value:
        return value[0]
    elif bin_list_strategy == models.BinListStrategies.list_median.value:
        from numpy import median
        return median(value)
    elif bin_list_strategy == models.BinListStrategies.list_mean.value:
        return sum(value) / len(value)
    elif bin_list_strategy == models.BinListStrategies.list_min.value:
        return sorted(value)[-1]
    elif bin_list_strategy == models.BinListStrategies.list_max.value:
        return sorted(value)[0]
    else:
        raise ValueError(f"Bin List strategy not found: {bin_list_strategy}")


def bin(value: float | str | list, spec: dict):
    bin_limits = spec.get("bin_limits")
    if isinstance(value, str | list):
        try:
            if isinstance(value, str):
                value = json.loads(value)
        except json.decoder.JSONDecodeError:
            value = json.loads(value.replace(" ", ", "))
        value = use_list_strategy(value, spec.get("bin_list_strategy"))
    grades = list(string.ascii_uppercase)
    grades.remove('F')
    grades.insert(0, 'F')
    grades = grades[:len(bin_limits)]

    if value is None:
        return grades[0]

    is_increasing = bin_limits[0] <= bin_limits[-1]
    if is_increasing:
        index = bisect.bisect_left(bin_limits, value)
    else:
        index = len(bin_limits) - bisect.bisect_left(bin_limits[::-1], value)

    if index >= len(bin_limits):
        index = 0

    return grades[index]
