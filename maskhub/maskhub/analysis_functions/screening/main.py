"""
maskhub.analysis_functions.screening.main
================================================

End-to-end *wafer-level* screening pipeline (V2).

The module wraps together four logical stages:

1. **Analysis collection**
   Builds one or more
   :class:`maskhub.analysis_functions.screening.analysis_handler.Analysis`
   objects from user-supplied *analysis_configs* and extracts their raw
   measurement outputs into pandas DataFrames.

2. **Figure-of-Merit (FOM) evaluation**
   Executes a *multi-stage* netlist (`fom_netlist`) that can compose,
   filter and chain together arbitrary pandas expressions to derive
   high-level figures of merit from the raw analyses.

3. **Categorical binning**
   Optionally assigns each die to a user-defined bin (``"A"–"Z"``) via
   boolean query strings, always producing a wafer-map figure—even when
   no bins are provided—so that downstream dashboards remain stable.

4. **Packaging for the MaskHub front end**
   Collects the consolidated wafer table, renders summary/supplementary
   plots to PNG, and wraps everything in an
   :class:`maskhub.analysis_functions.format.AnalysisFunctionOutput`
   so the result can be pushed straight into the web UI.
"""

from typing import Collection, Mapping
from pathlib import Path

import pandas as pd

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.screening.binning import extract_specs
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_dict_to_png_dict, matplotlib_fig_to_png
from maskhub.analysis_functions.screening.fom_handler import build_foms, apply_binning
from maskhub.analysis_functions.screening.analysis_handler import WaferContext, build_analyses


def circuit_screening_v2(
    wafer_id: int,
    *,
    subdie_name: str | None = None,
    dataset_ids: list[int] | None = None,
    run_ids: Collection[int] | None = None,
    analysis_configs: Collection[Mapping[str, any]] | None = None,
    fom_netlist: Mapping[int, Collection[Mapping[str, any]]] | None = None,
    bins: Mapping[str, str] | None = None,
    save_debug: bool = False,
    debug_dir: Path = None,
) -> AnalysisFunctionOutput:
    """
    Run the complete *MaskHub screening pipeline v2* for a single wafer.

    The procedure can be summarised as

    1.  Query the database (or attachment files) specified in
        *analysis_configs* and turn each result set into a
        :class:`pandas.DataFrame`.
    2.  Derive all requested FOMs by executing the staged *fom_netlist*.
    3.  Apply optional categorical binning rules (*bins*).
    4.  Return every artefact—table **and** figures—in a single
        :class:`maskhub.analysis_functions.format.AnalysisFunctionOutput`
        that can be consumed directly by the MaskHub front end.

    Parameters
    ----------
    wafer_id:
        Primary-key of the wafer to be screened.
    subdie_name:
        Human-readable name of the sub-die (appears in figure titles /
        filenames—does *not* affect the query itself).
    dataset_ids:
        Collection of Dataset identifiers that delimit the set of measurements
        considered “in scope” for this screening pass.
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
    save_debug:
        If *True*, write a parquet dump of the wafer table **and** PDF
        versions of every wafer-map figure into *debug_dir*.  Defaults to
        *False* so that production runs remain tidy.
    debug_dir:
        Target directory for the artefacts mentioned above.  Ignored when
        *save_debug=False*.  If omitted but *save_debug* is *True*, a
        directory called ``"debug_results"`` is created next to the
        execution path.

    Returns
    -------
    AnalysisFunctionOutput
        An object whose ``output`` attribute is a JSON-serialisable dict:
        ::

            {
                "df": {                       # orient="list"
                    "die_x": [...],
                    "die_y": [...],
                    <FOM-1>: [...],
                    <FOM-2>: [...],
                    ...
                    "bins": [...]             # *always* present
                },
                "subdie_name": "<str>"
            }

        The **columns that are guaranteed to be present** in the embedded
        DataFrame are

        * ``die_x`` – integer x-coordinate of the die
        * ``die_y`` – integer y-coordinate of the die
        * *one column per FOM* defined anywhere in *fom_netlist*
        * ``bins`` – categorical label (str or *NA*) even if no *bins* were
          supplied

        In addition, two PNG images are attached:

        * ``summary_plot`` – wafer map for the *bins* column
        * ``supplementary_plots`` – wafer maps for every individual FOM
    """

    if save_debug:
        debug_dir = Path(debug_dir or "debug_results")
        debug_dir.mkdir(exist_ok=True, parents=True)

    wafer_context = WaferContext(
        wafer_id=wafer_id,
        dataset_ids=dataset_ids,
        run_ids=run_ids,
        subdie_name=subdie_name,
    )

    analyses = build_analyses(wafer_context, analysis_configs)

    if bins is None:
        bins = {}
    fom_bins = extract_specs(bins, fom_netlist)

    overall_df, figures, stage_history = build_foms(wafer_context, analyses, fom_netlist, fom_bins, debug_dir=debug_dir)

    overall_df, figurs = apply_binning(wafer_context, bins, overall_df, figures, debug_dir=debug_dir)

    return AnalysisFunctionOutput(
        wafer_id=wafer_id,
        output={
            "df": overall_df.replace(pd.NA, None).to_dict(orient="list"),
            "subdie_name": subdie_name,
            "fom_bins": fom_bins,
            "analyses": {k: v.to_dict() for k, v in analyses.items()},
            "foms": {fom_name: fom.to_dict() for s, foms in stage_history.items() for fom_name, fom in foms.items()},
        },
        summary_plot=matplotlib_fig_to_png(figures.pop("bins")),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(figures),
    )
