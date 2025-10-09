"""
Convenience helper that assembles the required payload, posts it to the
MaskHub batch analysis endpoint, and returns the parsed JSON result.
"""

import json
import requests

from typing import Collection, Mapping
from requests import Response

from maskhub import models
from maskhub.analysis_functions.screening.main import circuit_screening_v2

URL = "https://maskhub.psiquantum.com/api/v2/analysis/batch"


# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
BATCH_ENDPOINT: str = "https://maskhub.psiquantum.com/api/v2/analysis/batch"
# (connect, read)
DEFAULT_TIMEOUT: tuple[float, float] = (5, 60)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def trigger_circuit_screening(
    wafer_id: int,
    *,
    subdie_name: str | None = None,
    run_ids: Collection[int] | None = None,
    analysis_configs: Collection[Mapping[str, any]] | None = None,
    fom_netlist: Mapping[int, Collection[Mapping[str, any]]] | None = None,
    bins: Mapping[str, str] | None = None,
    session: requests.Session | None = None,
    timeout: tuple[float, float] = DEFAULT_TIMEOUT,
) -> dict[str, any]:
    """
    Fire a **synchronous** request to `circuit_screening_v2` via the MaskHub
    batch endpoint and return the JSON response.

    Parameters
    ----------
    wafer_id:
        Primary-key of the wafer to be screened.
    subdie_name:
        Human-readable name of the sub-die (appears in figure titles /
        filenames—does *not* affect the query itself).
    run_ids:
        Collection of run identifiers that delimit the set of measurements
        considered “in scope” for this screening pass.
    analysis_configs:
        Collection of dictionaries—one per *analysis*—passed verbatim to
        :class:`maskhub.analysis_functions.screening.analysis_handler.Analysis`
        **Required keys** in each dict are:

        * ``"id"`` – user-chosen identifier (int or str)
        * ``"function_name"`` or ``"file_id"``
        * ``"parameters"`` (for database queries)
        * plus any optional filters such as ``device_name`` or
          ``device_group_name``.

    fom_netlist:
        Mapping **stage_index → iterable[FOM-spec-dict]**.  Each FOM-spec
        dict must at least contain

        * ``"name"`` – output column in the wafer table, and plot title.
        * ``"code"`` – mini-script that sets a variable ``fom_df`` (see
          :class:`maskhub.analysis_functions.screening.fom_handler.FOM` for
          the supported syntax).

        Later stages may reference FOMs produced in earlier stages via the
        ``fom[stage, name]`` shorthand.
    bins:
        ``None`` *(no binning)* **or** mapping **label → pandas query**.
        Labels must be single upper-case letters *A–Z*.  The queries are
        evaluated against the consolidated wafer table *after* all FOMs
        have been added.
    session
        Inject an existing :class:`requests.Session` if you need connection
        pooling, retry logic, or custom authentication headers.
    timeout
        ``(connect, read)`` timeout in seconds.

    Returns
    -------
    dict
        The parsed JSON payload returned by the server.

    Raises
    ------
    requests.HTTPError
        If the endpoint responds with 4xx/5xx.
    """

    # ---------------------------------------------------- #
    # Build the form body expected by /analysis/batch
    # ---------------------------------------------------- #
    parameters: dict[str, any] = {}
    if subdie_name is not None:
        parameters["subdie_name"] = subdie_name
    if run_ids is not None:
        parameters["run_ids"] = list(run_ids)
    if analysis_configs is not None:
        parameters["analysis_configs"] = analysis_configs
    if fom_netlist is not None:
        parameters["fom_netlist"] = fom_netlist
    if bins is not None:
        parameters["bins"] = bins

    form_data = {
        "ids": str(wafer_id),
        "parameters": json.dumps(parameters, separators=(",", ":")),
    }

    query_params = {
        "target_model": models.Wafer.model_name,
        "function_name": circuit_screening_v2.__name__,
    }

    # ---------------------------------------------------- #
    # Issue the request
    # ---------------------------------------------------- #
    sess = session or requests.Session()
    try:
        resp: Response = sess.post(
            BATCH_ENDPOINT,
            data=form_data,
            params=query_params,
            timeout=timeout,
        )
        # throw on 4xx / 5xx
        resp.raise_for_status()
        return resp.json()
    finally:
        if session is None:
            sess.close()
