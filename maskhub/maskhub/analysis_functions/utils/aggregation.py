from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    plot_mean_and_std_aggregation,
)

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.queries import analysis_query
import numpy as np


def aggregate_measurement_coeffs(
    target_model_id: int,
    target_model: str,
    cell_name: str,
    function_name: str,
    device_taxonomy: str,
):
    """Aggregate measurement coefficients (mean or std) based on a cell name.

    Note:
        This function acts as a second-level analysis on measurements, querying the
        Analysis table for coefficients obtained for a given test structure.

    Args:
        target_model_id: Target model ID for the aggregation.
        target_model: Target model for the aggregation.
        cell_name: Device cell name for the coeffs. Defaults to "".
        function_name: Device group name for the coeffs. Defaults to "".
        device_taxonomy: Optional device taxonomy (for individual team purposes).
            Examples can be "splitter/dc" or "ring/double_bus" or "waveguide/single_mode".
            Defaults to "".

    Raises:
        ValueError: if cell_name or function_name are empty.

    Returns:
        The cutback loss for all the wavelengths if provided.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'coeffs': array[m x d],         # Coeffs, m meas id's + d coeffs.
                'measurement_ids': array[m],    # Measurement IDs to aggregate.
                'aggregated_function_name': str # Function name for the analyses.
                'device_taxonomy': str          # Device taxonomy.
                'analysis_ids': list[int]       # List of analysis IDs used for the aggregation.
            }

        :code:`output`: ::

            {
                'mean_coeffs': [µ_n, ..., µ_1, µ_0], # Mean or average of coeffs
                'std_coeffs': [σ_n, ..., σ_1, σ_0],  # Standard deviation of coeffs
            }
    """
    if not (cell_name and function_name):
        raise ValueError("Neither cell_names nor function_name params can be empty.")

    coeffs, analyses = get_coeffs_and_analyses(
        target_model_id, target_model, cell_name, function_name
    )

    std_coeffs = np.std(coeffs, axis=0)
    mean_coeffs = np.mean(coeffs, axis=0)
    plot_dict = _get_aggregate_plots(coeffs.T)

    return AnalysisFunctionOutput(
        output={
            "mean": mean_coeffs.tolist(),
            "std": std_coeffs.tolist(),
            "device_taxonomy": device_taxonomy,
            "aggregated_function_name": function_name,
            "analysis_ids": [a.id for a in analyses],
        },
        meta={
            "coeffs": coeffs.tolist(),
            "measurement_ids": [a.measurement_id for a in analyses],
        },
        summary_plot=plot_dict.pop("Order 0 Coeff Distribution"),
        supplementary_plots=plot_dict,
        **{f"{target_model}_id": target_model_id},
    )


def get_coeffs_and_analyses(
    target_model_id: int,
    target_model: str,
    cell_name: str,
    function_name: str,
):
    analyses = analysis_query(
        cell_name=cell_name,
        function_name=function_name,
        **{f"{target_model}_id": target_model_id},
    ).all()

    if not analyses:
        raise LookupError(
            f"No analyses found for cell name {cell_name}, function_name {function_name}, {target_model}_id {target_model_id}."  # noqa
        )

    return np.array([a.output["coeffs"] for a in analyses]), analyses


def _get_aggregate_plots(coeffs):
    plot_dict = {}
    for i, data in enumerate(coeffs[::-1]):
        fig = plot_mean_and_std_aggregation(data, title=f"Order {i} Coeff Distribution")
        plot_dict[f"Order {i} Coeff Distribution"] = matplotlib_fig_to_png(fig)
    return plot_dict
