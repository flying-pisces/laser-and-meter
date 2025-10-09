import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LogNorm, Normalize
from matplotlib.figure import Figure

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def analyze_tron_two_port_correlation(measurement_id: int) -> AnalysisFunctionOutput:
    """
    Analyze TronTwoPortCorrelation measurements to produce summary plots.

    Args:
        measurement_id (int): Measurement ID.

    Returns:
        The analysis output.

        :code:`output`: ::

            {
                'max_efficiency': float
            }


    """
    measurement = models.Measurement.query.get(measurement_id)
    df = measurement_to_dataframe(measurement)
    summary_plot = _plot_two_port_correlation(df)
    supplementary_plots = dict(
        efficiency_plot=_plot_efficiency(df), extra_counts_plot=_plot_extra_counts(df)
    )

    cleaned_efficiency_list = df["Efficiency"].dropna().tolist()
    max_efficiency = max(cleaned_efficiency_list) if cleaned_efficiency_list else None
    output = dict(max_efficiency=max_efficiency)

    return AnalysisFunctionOutput(
        output=output,
        summary_plot=matplotlib_fig_to_png(summary_plot),
        meta={},
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supplementary_plots),
        measurement_id=measurement_id,
    )


def _plot_two_port_correlation(df: pd.DataFrame) -> Figure:
    """
    Return a 3-pane plot showing pulse counts on port 1, port 2, and the correlated
    counts between the two channels
    """
    xname = "ch_1_voltage_applied_V"
    yname = "ch_2_voltage_applied_V"

    fig, ax = plt.subplots(1, 3, sharey=True, figsize=(12, 6))
    for i, zname in enumerate(("ch_1_counts", "correlated_counts", "ch_2_counts")):
        _add_heatmap(ax[i], df, xname, yname, zname, vmin=1, vmax=1e6, logz=True)

    ax[1].set_xlabel(xname)
    ax[0].set_ylabel(yname)
    fig.tight_layout()
    plt.close()

    return fig


def _plot_efficiency(df: pd.DataFrame) -> Figure:
    """
    Plot the efficiency (defined as the ratio of correlated counts
    to port 1 counts) as 2D heatmap.
    """
    col = "Efficiency"
    df[col] = df["correlated_counts"] / df["ch_1_counts"]
    df["Extra counts"] = df["ch_2_counts"] - df["correlated_counts"]

    xname = "ch_1_voltage_applied_V"
    yname = "ch_2_voltage_applied_V"
    zname = "Efficiency"

    fig, ax = plt.subplots(1, 1, figsize=(6, 6))
    pcm = _add_heatmap(ax, df, xname, yname, zname)
    fig.colorbar(pcm)
    ax.set_xlabel(xname)
    ax.set_ylabel(yname)
    fig.tight_layout()
    plt.close()

    return fig


def _plot_extra_counts(df: pd.DataFrame) -> Figure:
    """
    Plot the extra counts (defined as port 2 counts minus correlated counts)
    as a 2D heatmap
    """
    df["Extra counts"] = df["ch_2_counts"] - df["correlated_counts"]

    xname = "ch_1_voltage_applied_V"
    yname = "ch_2_voltage_applied_V"
    zname = "Extra counts"

    fig, ax = plt.subplots(1, 1, figsize=(6, 6))
    pcm = _add_heatmap(ax, df, xname, yname, zname, logz=True, vmin=1, vmax=1e6)
    fig.colorbar(pcm)
    ax.set_xlabel(xname)
    ax.set_ylabel(yname)
    fig.tight_layout()
    plt.close()

    return fig


def _add_heatmap(
    ax: Axes,
    df: pd.DataFrame,
    xname: str,
    yname: str,
    zname: str,
    vmin=None,
    vmax=None,
    logz=False,
):
    """
    Helper function for adding a heatmap to an axis. The function modifies the
    input axis :code:`ax` and returns the :code:`matplotlib.image.AxesImage` that
    :code:`imshow` returns.
    """
    z_axis_scale = LogNorm(vmin, vmax) if logz else Normalize(vmin, vmax)

    pcm = ax.imshow(
        _get_z(df, xname, yname, zname),
        origin="lower",
        norm=z_axis_scale,
    )

    ax.set_title(zname)
    ax.set_xticks(list(range(len(_get_column_unique(df, xname)))))
    ax.set_xticklabels(
        list(map(_format_ticklabel, _get_column_unique(df, xname))), rotation=90
    )
    ax.set_yticks(list(range(len(_get_column_unique(df, yname)))))
    ax.set_yticklabels(list(map(_format_ticklabel, _get_column_unique(df, yname))))
    return pcm


def _get_column_unique(df: pd.DataFrame, col_name: str):
    return df[col_name].unique()


def _get_z(df: pd.DataFrame, xname: str, yname: str, zname: str):
    a = df.groupby([xname, yname])[zname].mean()
    z = a.values.reshape(
        (len(_get_column_unique(df, xname)), len(_get_column_unique(df, yname)))
    ).transpose()
    return z


def _format_ticklabel(x):
    return f"{x:.3f}"
