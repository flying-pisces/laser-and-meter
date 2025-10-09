"""
Figure-of-Merit (FOM) post-processing utilities for the screening pipeline.

This file takes the raw *analysis* results produced earlier in the
pipeline (see :pyclass:`maskhub.analysis_functions.screening.
analysis_handler.Analysis`) and lets you

*  combine them into arbitrary, user-defined *figures of merit* via
   executable Python snippets,
*  apply pass/fail specifications,
*  perform (optional) categorical binning,
*  visualise the results on a wafer map.
"""

import sys
import re

from typing import Final, TextIO, Mapping, MutableMapping, Sequence, Collection
from pathlib import Path
from dataclasses import asdict

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

from pandas import DataFrame
from matplotlib.figure import Figure

import maskhub.analysis_functions.screening.helper_functions as hf

from maskhub.analysis_functions.screening.validator import validate_df
from maskhub.analysis_functions.screening.plotting import (
    default_wafer_path,
    plot_wafer_map_basic,
    plot_column_stats,
    plot_bin_counts
)
from maskhub.analysis_functions.screening.analysis_handler import (
    WaferContext,
    Analysis
)


class FOM:
    """
    One *Figure of Merit* calculated from one or more analyses or foms in
    earlier stages.

    Parameters
    ----------
    analyses:
        Mapping from *analysis id* to :class:`Analysis` instances created by
        :pyfunc:`maskhub.analysis_functions.screening.
        analysis_handler.build_analyses`.
    name:
        Column name under which the resulting FOM will be stored.
    code:
        Mini-script that **must** create a variable ``fom_df``.
        Within the script you can reference

        * ``a[<id>]`` – substituted with ``self.analyses[<id>]`` –
          giving access to the *DataFrame* of a previous analysis.
        * ``fom[stage, name]`` – substituted with
          ``self.stage_history[stage][name]`` – enabling reuse of figures of
          merit calculated in previous *stages* of the netlist.

        The final statement should assign a `pandas.DataFrame` to
        ``fom_df`` that contains (at least) columns
        ``die_x``, ``die_y`` and the new FOM column *``name``*.
    spec:
        A *pandas.eval*-compatible boolean expression, e.g.
        ``"3 < my_fom < 5"``.  Rows that fail the expression are set to
        ``NaN`` in the FOM column.
    stage_history:
        Results from previous stages; required only when your *code* snippet
        references the ``fom[stage, name]`` syntax.

    Attributes
    ----------
    df:
        The DataFrame returned by *code* (after any `spec` filtering).
    wafer_context:
        Wafer metadata used only for figure-file naming.
    """

    def __init__(
        self,
        *,
        analyses: Mapping[int | str, Analysis],
        name: str,
        code: str,
        spec: str | None = None,
        stage_history: dict[int, ...] | None = None,
        fom_bins: dict | None = None
    ) -> None:

        # just first analysis
        an_analysis = next(iter(analyses.values()))
        self.wafer_context = an_analysis.wafer_context
        self.code = code

        self.analyses = analyses
        self.stage_history = stage_history

        self.name = name
        self.spec = spec
        self.bins = fom_bins.get(name)

        self.df = self.execute()

        if self.spec:
            self.filter()

    def _config(self) -> dict[str, str | None]:
        """Return just the constructor arguments that define this fom."""
        return {
            "wafer_context": asdict(self.wafer_context),
            "name": self.name,
            "code": self.code,
            "spec": self.spec
        }

    def to_dict(self, orient: str = "list") -> dict:
        """
        JSON-friendly snapshot dict of the current object.

        Parameters
        ----------
        orient
            `pandas.DataFrame.to_json` orientation.
        """

        return {
            "config": self._config(),
            "df": self.df.to_dict(orient=orient)
        }

    def execute(self) -> DataFrame:
        """
        Run the *code* snippet and return the generated DataFrame.

        Internally the method first rewrites two custom token syntaxes:

        * ``a[idx]``  -> ``self.analyses[idx]``
        * ``fom[idx1, idx2]`` -> ``self.stage_history[idx1][idx2]``

        It then executes the rewritten code inside a minimal namespace.
        The script **must** leave behind a variable named ``fom_df`` which is
        returned verbatim.

        Returns
        -------
        pandas.DataFrame
            Whatever the user code stored in ``fom_df``.
        """

        # regex for both patterns
        TOKEN_RE: Final = re.compile(
            r"""
            \b
            (?P<var>a|fom)
            \[
                \s*(?P<id1>[^\],]+?)\s*
                (?: ,\s*(?P<id2>[^\]]+?)\s* )?
            \]
            """,
            re.VERBOSE,
        )

        # replacement logic
        def _sub(match: re.Match) -> str:
            var = match.group("var")
            id1 = match.group("id1")
            id2 = match.group("id2")

            if var == "a":
                return f"self.analyses[{id1}]"
            # var == "fom"
            else:
                if id2 is None:
                    raise ValueError(
                        "fom[...] must have two indices, e.g. fom[0, 'w']"
                    )
                return f"self.stage_history[{id1}][{id2}]"

        rewritten_code = TOKEN_RE.sub(_sub, self.code)

        # Execute in a controlled namespace
        namespace = {
            "self": self,
            "np":   np,
            "pd":   pd,
            "hf":   hf,
        }
        exec(rewritten_code, namespace)

        df = namespace["fom_df"]

        validate_df(
            df,
            required_cols=["die_x", "die_y", self.name],
            # numeric_cols=[self.name],
            context=f"FOM.execute (FOM='{self.name}')",
        )

        return df

    @property
    def pure_df(self) -> DataFrame:
        """
        Contains only the die_x, die_y, and FOM columns of the DataFrame,
        excluding any artifacts introduced during FOM construction.
        """

        cols = ["die_x", "die_y", self.name]
        return self.df.loc[:, cols].copy()

    def filter(self):
        """Apply the *spec* expression to mark out-of-spec dies as ``NaN``."""

        expr = self.spec
        mask = self.df.eval(expr)
        self.df[self.name] = self.df[self.name].where(mask)

    def plot_wafer_map(
        self,
        title: str | None = None,
        debug_dir: Path | str | None = None
    ) -> plt.Figure:
        """Render this FOM as a colour-coded wafer map."""

        title = self.name if title is None else title

        save_to = None
        if debug_dir:
            save_to = default_wafer_path(
                self.wafer_context, title, base_dir=debug_dir
            )

        return plot_wafer_map_basic(
            self.df,
            self.name,
            title=title,
            save_to=save_to
        )

    def plot_stats(
        self,
        title: str | None = None,
        debug_dir: Path | str | None = None
    ) -> plt.Figure:
        """Render the statistics summary and histogram for this FOM."""

        title = self.name + "_stats" if title is None else title

        save_to = None
        if debug_dir:
            save_to = default_wafer_path(
                self.wafer_context, title, base_dir=debug_dir
            )
        return plot_column_stats(
            self.df,
            self.name,
            title=title,
            save_to=save_to
        )


def update_overall_df(overall_df: DataFrame, df: DataFrame) -> DataFrame:
    """Add a die view of a dataframe to the cumulative wafer table."""

    return overall_df.merge(
        df,
        on=["die_x", "die_y"],
        how="outer"
    )


def build_foms(
    wafer_context: WaferContext,
    analyses: Mapping[int | str, Analysis],
    fom_netlist: Mapping[int | str, Collection[Mapping[str, any]]],
    fom_bins: dict,
    *,
    debug_dir: Path = None,
) -> tuple[DataFrame, MutableMapping[str, Figure]]:
    """
    Evaluate a *multi-stage* netlist of Figure-of-Merit (FOM) definitions and
    return a consolidated wafer table together with all generated wafer-map
    figures.

    The *netlist* is a mapping
        **stage-index → collection of FOM-spec dictionaries**.
    Each dictionary is forwarded to :class:`FOM` and therefore must contain
    at least the keys ``name`` and ``code``.

    Parameters
    ----------
    wafer_context:
        The :class:`WaferContext` of the current wafer; used only for
        deriving default file names when saving wafer-map figures.
    analyses:
        Mapping **analysis-id → :class:`Analysis`** produced earlier in the
        screening pipeline.
    fom_netlist:
        Mapping **stage-index → collection[FOM-spec-dict]**.
    debug_dir:
        Directory to save fom plots for debuging.

    Returns
    -------
    overall_df:
        `pandas.DataFrame` containing *all* FOM columns from every stage
        (plus the spatial keys ``die_x`` and ``die_y``).
    figures:
        Mutable mapping **FOM-name → matplotlib.figure.Figure** holding one
        wafer-map figure per FOM.
    """

    stage_history = {}
    figures = {}
    overall_df = DataFrame(columns=["die_x", "die_y"])

    fom_netlist = {int(k): v for k, v in fom_netlist.items()}
    num_stages: int = len(fom_netlist)

    for stage in range(num_stages):

        foms = {}
        for fom_spec in fom_netlist[stage]:

            # Calculate each fom
            fom = FOM(
                analyses=analyses,
                stage_history=stage_history,
                fom_bins=fom_bins,
                **fom_spec
            )

            # Update overall dataframe
            overall_df = update_overall_df(overall_df, fom.pure_df)

            # Plot wafer map for fom
            figures[fom.name] = fom.plot_wafer_map(debug_dir=debug_dir)
            fig = fom.plot_stats(debug_dir=debug_dir)
            if fig:
                figures[fom.name + "_stats"] = fig

            foms[fom.name] = fom

        stage_history[stage] = foms

    return overall_df, figures, stage_history


def _validate_bins(bins: Mapping[str, str] | None) -> Mapping[str, str]:
    """Validate that all bin labels are single uppercase letters A-Z."""

    if bins is None:
        return {}

    bad_bins = [lbl for lbl in bins if not re.fullmatch(r"[A-Z]", lbl)]

    if bad_bins:
        raise ValueError(
            f"Invalid bin label(s) {bad_bins}. "
            "Each label must be a single uppercase letter A-Z."
        )

    return bins


def apply_binning(
    wafer_context: WaferContext,
    bins: Mapping[str, str] | None,
    overall_df: DataFrame,
    figures: MutableMapping[str, Figure],
    *,
    bin_column: str = "bins",
    debug_dir: Path = None,
) -> tuple[DataFrame, MutableMapping[str, Figure]]:
    """
    Assign *categorical* bin labels to every die in ``overall_df`` – and always
    draw a wafer map, even when no bins are supplied.

    Parameters
    ----------
    wafer_context:
        Wafer metadata used only for figure-file naming.
    bins:
        Mapping **bin-label → pandas-query‐string**.  Labels must be single
        uppercase letters (validated).  ``None`` or an empty mapping ⇒ no
        assignment, but a (blank) plot is still produced.
    overall_df:
        Master die table (must contain ``die_x`` & ``die_y``).
    figures:
        The external *figure registry* to which the new plot is added.
    bin_column:
        Name of the bin column (defaults to ``"bins"``).
    debug_dir:
        Directory to save binning plots for debuging.

    Returns
    -------
    DataFrame, MutableMapping[str, Figure]:
        A **copy** of ``overall_df`` with the new column added/overwritten and
        the *figures* dictionary with an extra entry.
    """

    df = overall_df.copy()
    df[bin_column] = pd.NA

    bins = _validate_bins(bins)

    for label, query in reversed(bins.items()):
        try:
            idx = df.query(query).index
        except Exception as exc:
            raise ValueError(
                f"Invalid query string for bin '{label}':\n    {query}"
            ) from exc

        df.loc[idx, bin_column] = label

    figures = _plot_binning(
        wafer_context,
        bins,
        df,
        figures,
        column_name=bin_column,
        debug_dir=debug_dir
    )

    return df, figures


def _plot_binning(
    wafer_context: WaferContext,
    bins: Mapping[str, str],
    overall_df: DataFrame,
    figures: MutableMapping[str, Figure],
    *,
    column_name: str,
    debug_dir: Path | None = None,
) -> None:
    """
    Create two figures and push them into *figures*:

    1. ``column_name``      – wafer map (uses ``cmap='binning'``)
    2. ``{column_name}_stats`` – bar chart with bin counts
    """

    save_paths: dict[str, Path | None] = {}
    if debug_dir:
        for suffix in ("", "_stats"):
            save_paths[suffix] = default_wafer_path(
                wafer_context,
                f"{column_name}{suffix}",
                extension=".pdf",
                base_dir=debug_dir,
            )
        overall_df.to_parquet(
            default_wafer_path(
                wafer_context,
                "overall_df",
                extension=".parquet",
                base_dir=debug_dir
            )
        )
        print(overall_df)
        terminal_reports(bins)

    # -----------------------------------------------------
    # main plots
    # -----------------------------------------------------
    figures[column_name] = plot_wafer_map_basic(
        overall_df,
        column_name,
        cmap="binning",
        title=column_name,
        save_to=save_paths.get(""),
    )
    figures[f"{column_name}_stats"] = plot_bin_counts(
        overall_df,
        column_name,
        title=f"{column_name}_stats",
        save_to=save_paths.get("_stats"),
    )


def terminal_reports(
    bins: Mapping[str, str] | None,
    *,
    out: TextIO = sys.stdout,
    width: int = 60,
    header: str | None = None,
) -> None:
    """
    Pretty-print binning reports to a terminal (or any writable text stream).

    Parameters
    ----------
    bins:
        Mapping **bin-label → pandas-query‐string**.  Labels must be single
        uppercase letters (validated).  ``None`` or an empty mapping ⇒ no
        assignment, but a (blank) plot is still produced.
    out:
        Destination stream.  Defaults to :pydata:`sys.stdout`, but you can
        pass any object with a ``write(str)`` method (e.g. an open file,
        :class:`io.StringIO`, or a logger’s stream handler).
    width:
        Length of the horizontal rule drawn above each report block.
    header:
        Optional title printed once before all reports.
    """
    try:
        reports: Mapping[str, Sequence[str] | None] = bins
    except (TypeError, KeyError):
        raise ValueError("bin_records must contain a 'reports' mapping")

    rule = "=" * width
    write = out.write

    if header:
        write(f"{header}\n{rule}\n")

    for bin_label, specs in reports.items():
        write(f"{rule}\nBin {bin_label}:\n")
        write(f"  • {specs.replace('inf', '∞')}\n")

    write(rule + "\n")
