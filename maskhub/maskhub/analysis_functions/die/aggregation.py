from maskhub.analysis_functions.utils.aggregation import aggregate_measurement_coeffs


def aggregate_measurement_coeffs_by_die(
    die_id: int, cell_name: str = "", function_name: str = "", device_taxonomy: str = ""
):
    """Aggregate measurement coefficients (mean or std) based on a cell name.

    Note:
        This function acts as a second-level analysis on measurements, querying the
        Analysis table for coefficients obtained for a given test structure
        with die-level aggregation.

    Args:
        die_id: Die ID for the aggregation.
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
                'coeffs': array[m x d, float],  # Coeffs, m meas id's + d coeffs.
                'measurement_ids': array[m],    # Measurement IDs to aggregate.
                'aggregated_function_name': str,# Function name for the analyses.
                'device_taxonomy': str,         # Device taxonomy.
                'analysis_ids': list[int]       # List of analysis IDs used for the aggregation.
            }

        :code:`output`: ::

            {
                'mean_coeffs': [µ_n, ..., µ_1, µ_0], # Mean or average of coeffs
                'std_coeffs': [σ_n, ..., σ_1, σ_0],  # Standard deviation of coeffs
            }
    """
    return aggregate_measurement_coeffs(
        target_model_id=die_id,
        target_model="die",
        cell_name=cell_name,
        function_name=function_name,
        device_taxonomy=device_taxonomy,
    )
