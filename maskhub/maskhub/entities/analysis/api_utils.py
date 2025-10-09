import json
import requests


def analysis_batch_job(target_model: str, function_name: str, ids: list[int], **kwargs):
    """Run a batch job for an analysis function.

    Notes:
        A wrapper for the https://maskhub.psiquantum.com/api/v2/analysis/batch endpoint.

    Args:
        target_model: Target model for the analysis function (e.g. ``die``, ``measurement``).
        function_name: Analysis function name.
        ids: The ids corresponding to the target models comprising the batch.
        **kwargs: Any additional keyword arguments to provide for the analysis function in the batch job.

    Returns:
        The response for the batch endpoint.
    """
    return requests.post(
        "https://maskhub.psiquantum.com/api/v2/analysis/batch",
        params={"target_model": target_model, "function_name": function_name},
        data={"parameters": json.dumps(kwargs), "ids": ",".join([str(i) for i in ids])},
    )
