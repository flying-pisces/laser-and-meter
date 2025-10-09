from typing import Callable

from maskhub.analysis_functions.measurement.detector_pcr import summarize_detector_pcr
from maskhub.analysis_functions.measurement.qsv_analysis import (
    summarize_tuner_iv, summarize_ring_optical_tuning,
    summarize_amzi_optical_tuning, summarize_coupled_amzi_optical_tuning, summarize_optimization,
)
from maskhub.models import Analysis

AnalysisSummary = dict[str, object]
AnalysisSummaries = dict[int, AnalysisSummary]
Headers = list[str]

SUMMARIZE_FUNCTIONS_BY_ANALYSIS_NAME: dict[str, Callable[[Analysis], AnalysisSummary]] = {
    'analyze_tuner_iv': summarize_tuner_iv,
    'resistorIV': summarize_tuner_iv,
    'analyze_snspd_pcr': summarize_detector_pcr,
    'detector_pcr': summarize_detector_pcr,
    'analyze_amzi_optical_tuning': summarize_amzi_optical_tuning,
    'analyze_coupled_amzi_optical_tuning': summarize_coupled_amzi_optical_tuning,
    'analyze_ring_optical_tuning': summarize_ring_optical_tuning,
    'analyze_optimization': summarize_optimization,
}


def no_summary(analysis: Analysis) -> AnalysisSummary:
    return {}


def summarize(analyses: list[Analysis]) -> tuple[AnalysisSummaries, Headers]:
    """
    Convert a list of Analysis results so short, human-readable summaries.
    Each Analysis function name is looked up in SUMMARIZE_FUNCTIONS_BY_ANALYSIS_NAME to find the relevant keys and data.
    By putting this information in code and not in the Analysis results, we can change the selected columns and names.

    Args:
        analyses (list[models.Analysis]): The Analysis results to summarize.

    Returns: A tuple containing all the summaries by Analysis.id and the columns that are included in any summary.
        Examples: {
            17: { 'Resistance (Ohms)': 7890.123, ...},
            18: { 'Wavelength (m)': 7890.123, ...},
            ...
        }, ['Resistance (Ohms)', 'Wavelength (m)', ...]
    """
    summaries = {}

    # Use a dictionary to preserve insertion-order
    all_summary_keys = {}

    for analysis in analyses:
        summarize_function = SUMMARIZE_FUNCTIONS_BY_ANALYSIS_NAME.get(analysis.function_name, no_summary)
        summaries[analysis.id] = summarize_function(analysis)

        for key in summaries[analysis.id]:
            all_summary_keys[key] = None

    return summaries, list(all_summary_keys)
