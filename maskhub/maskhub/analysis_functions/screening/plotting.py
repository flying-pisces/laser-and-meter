"""Wafer-map visualisation helper."""

from typing import Sequence, Hashable, Callable
from pathlib import Path

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick

from pandas import DataFrame
from scipy.stats import gaussian_kde
from matplotlib.patches import Ellipse
from matplotlib.colors import (
    Normalize,
    LinearSegmentedColormap,
    ListedColormap
)


# ---------------------------------------------------------------------
# Palette definitions & registration
# ---------------------------------------------------------------------

PASTEL_HEX: Sequence[str] = [
    "#B399D4",  # soft purple
    "#FFEA61",  # warm yellow
    "#FFB3BA",  # blush pink
    "#B5EAD7",  # mint green
    "#C7CEEA",  # lavender blue
    "#FFDAC1",  # peach
    "#D4E6A5",  # light lime
    "#AFCBFF",  # baby blue
]
BINNING_PASTEL = ListedColormap(PASTEL_HEX, name="binning_pastel")
plt.colormaps.register(BINNING_PASTEL)

PURPLE_GOLD = LinearSegmentedColormap.from_list(
    "purple_gold",
    [
        "#B399D4",  # soft purple
        "#C9A9C5",  # light lavender-pink
        "#E0C6A3",  # soft beige/gold
        "#F8DD7C",  # pastel yellow
        "#FFEA61",  # bright warm yellow
    ],
    N=256,
)
plt.colormaps.register(PURPLE_GOLD)


# ---------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------


def default_wafer_path(
    wafer_context,
    title: str,
    base_dir: Path | str,
    extension: str = ".pdf",
) -> Path:
    """
    Build  …/wafer_<id>_subdie_<name>/<title>.<ext>  and ensure the
    directory exists.
    """

    wafer_id = wafer_context.wafer_id
    subdie = wafer_context.subdie_name
    dest_dir = Path(base_dir) / f"wafer_{wafer_id}_subdie_{subdie}"
    dest_dir.mkdir(parents=True, exist_ok=True)

    return dest_dir / f"{title}{extension}"


def get_cmap_func(
    ax: plt.Axes,
    values: pd.Series,
    cmap: str,
) -> Callable[[Hashable], tuple[float, float, float, float]]:
    """Return a function that converts each value to a colour using *cmap*
    (adding a colour-bar to *ax* in the process)."""
    values = values.dropna().drop_duplicates().sort_values()

    if cmap == "binning":
        cmap = plt.get_cmap('binning_pastel')
        # Here values are bins.
        color_map = {label: cmap(i) for i, label in enumerate(values)}
        return lambda x: color_map[x]

    norm = Normalize(
        values.min(),
        values.max()
    ) if not values.empty else Normalize(0, 1)

    cmap_func = plt.get_cmap(cmap)

    # -------------------------------
    # Colour-bar
    # -------------------------------
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap_func)
    plt.colorbar(sm, ax=ax, pad=0.02)

    return lambda x: cmap_func(norm(x))


def plot_wafer_map_basic(
    df: DataFrame,
    display_column: str,
    *,
    cmap: str = "purple_gold",
    square_size: float = 1.0,
    title: str | None = None,
    save_to: str | None = None
) -> plt.Figure:
    """
    Draw a *die-level* wafer map coloured by the specified numeric column.

    Parameters
    ----------
    df:
        Must contain at least the columns ``die_x`` (float),
        ``die_y`` (float) and *display_column* (numeric).
    display_column:
        Name of the column whose values should drive the colour scale
        (e.g. a figure-of-merit).
    cmap:
        Matplotlib colour-map name, default ``"purple_gold"``.
    square_size:
        Edge length of each die square in the same unit as
        (*die_x*, *die_y*).
    title:
        Title to place above the plot.  If *None*, no title is set.
    save_to:
        File path for saving the figure.  If omitted the figure is *not*
        saved automatically.

    Returns
    -------
    matplotlib.figure.Figure
        The generated figure object.
        """

    fig, ax = plt.subplots(figsize=(7, 6))

    cmap_func = get_cmap_func(ax, df[display_column], cmap)

    # -------------------------------
    # Wafer outline
    # -------------------------------

    # radius
    r = max(np.hypot(df["die_x"], df["die_y"])) + square_size
    ax.add_patch(
        Ellipse(
            (0, 0),
            2 * r, 2 * r,
            edgecolor="grey",
            facecolor="none",
            linewidth=1.5,
            linestyle="--"
        )
    )

    # -------------------------------
    # Draw every die
    # -------------------------------
    half = square_size / 2
    for _, row in df.iterrows():
        x, y, v = row["die_x"], row["die_y"], row[display_column]
        color = "grey" if pd.isna(v) else cmap_func(v)

        ax.add_patch(
            plt.Rectangle(
                (x - half, y - half),
                square_size, square_size,
                facecolor=color,
                edgecolor="black"
            )
        )

        # Annotate with the value (if it exists)
        text, fs = (f"{v:.2g}", 5) if isinstance(v, float) else (v, 7)
        if pd.notna(v):
            ax.text(
                x, y,
                text,
                ha="center",
                va="center",
                fontsize=fs,
                color="black"
            )

    # -------------------------------
    # Cosmetics
    # -------------------------------
    ax.set_aspect("equal")
    ax.set_xlabel("die_x")
    ax.set_ylabel("die_y")
    if title:
        ax.set_title(title)

    ax.autoscale_view()
    ax.margins(0.1)

    # -------------------------------
    # Save
    # -------------------------------
    if save_to:
        print(save_to)
        plt.savefig(save_to, dpi=300, bbox_inches="tight")

    return fig


def plot_bin_counts(
    df: DataFrame,
    bin_column: str = "bins",
    *,
    missing_label: str = "Unbinned",
    bar_color: str = PASTEL_HEX[0],
    title: str | None = None,
    save_to: str | None = None,
) -> plt.Figure:
    """
    Draw a percentage-scaled bar chart summarising how many dies fall
    into each categorical **bin**.

    Each row of *df* is interpreted as a die on the wafer.  The function
    tallies the contents of *bin_column* (e.g. ``"A"``, ``"B"``, …) and
    visualises the distribution as a bar chart whose y-axis is expressed
    in **percentages**.  Missing values (``NaN``) are replaced by
    *missing_label* and shown as the right-most bar.

    Parameters
    ----------
    df :
        Source table containing at least the column specified by
        *bin_column*.
    bin_column :
        Name of the column holding bin labels.  Default ``"bins"``.
    missing_label :
        Substitute label for dies whose bin entry is missing.
        Default ``"Unbinned"``.
    bar_color :
        Fill colour for the bars (any Matplotlib-recognised colour or hex
        code).
    title:
        Title to place above the plot.  If *None*, no title is set.
    save_to:
        File path for saving the figure.  If omitted the figure is *not*
        saved automatically.

    Returns
    -------
    matplotlib.figure.Figure
        The generated figure object.
    """

    # -----------------------------------------
    # Counts and Percentages
    # -----------------------------------------
    bins = df[bin_column].fillna(missing_label)
    count = bins.value_counts()
    pct = 100 * count / len(bins)

    # keep bins A…Z in order, "Unbinned" last
    regular = sorted([b for b in pct.index if b != missing_label])
    pct = pct.reindex(regular + [missing_label], fill_value=0)

    # -----------------------------------------
    # Plot
    # -----------------------------------------
    fig, ax = plt.subplots(figsize=(7, 4))
    pct.plot(kind="bar", ax=ax, color=bar_color, edgecolor="black", rot=0)

    # -------------------------------
    # Cosmetics
    # -------------------------------
    ax.set_xlabel(bin_column)
    ax.set_ylim([0, 100])
    # label bars, e.g. “27 %”
    ax.bar_label(
        ax.containers[0],
        labels=[f"{v:.1f} %" for v in pct],
        fontsize=9
    )
    # make y-axis tick labels show “%” too
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=100, decimals=0))

    if title:
        ax.set_title(title)

    # -------------------------------
    # Save
    # -------------------------------
    if save_to:
        fig.savefig(save_to, dpi=300, bbox_inches="tight")

    return fig


def plot_column_stats(
    df: DataFrame,
    column: str,
    *,
    bins: int = 20,
    bar_color: str = PASTEL_HEX[0],
    kde_color: str = "black",
    iqr_factor: float = 1.5,
    title: str | None = None,
    save_to: str | None = None,
) -> plt.Figure | None:
    """
    Histogram + KDE visualisation of a numeric column with optional
    outlier trimming and mean/SD annotations.

    The function converts *df[column]* to floats, removes missing values,
    and—if *iqr_factor* > 0—trims extreme outliers using **Tukey fences**
    (*Q₁ ± iqr_factor × IQR*).  It then produces:

    * a histogram whose y-axis shows **percentage of samples**,
    * a kernel-density estimate (KDE) curve scaled to overlay the
      histogram,
    * vertical guide lines marking the sample mean (μ) and ± 1 σ,
      together with a legend entry for 2σ.

    Parameters
    ----------
    df :
        Source table.
    column :
        Name of the numeric column to visualise.
    bins :
        Number of histogram bins.  Default ``20``.
    bar_color :
        Colour of the histogram bars.
    kde_color :
        Line colour of the KDE curve.
    iqr_factor :
        Multiplier for the inter-quartile range when applying Tukey
        fences (set to ``0`` to disable trimming).  Default ``1.5``.
    title:
        Title to place above the plot.  If *None*, no title is set.
    save_to:
        File path for saving the figure.  If omitted the figure is *not*
        saved automatically.

    Returns
    -------
    matplotlib.figure.Figure
        The generated figure object.
    """

    # -----------------------------------------------------------------
    # Sanitize → float, drop NA
    # -----------------------------------------------------------------
    numeric = pd.to_numeric(df[column], errors="coerce").dropna()
    if numeric.empty:
        raise ValueError(f"No numeric data found in column {column!r}")

    # -----------------------------------------------------------------
    # Outlier removal (Tukey fences)
    # -----------------------------------------------------------------
    if iqr_factor > 0:
        q1, q3 = np.percentile(numeric, [25, 75])
        iqr = q3 - q1
        lo, hi = q1 - iqr_factor * iqr, q3 + iqr_factor * iqr
        trimmed = numeric[(numeric >= lo) & (numeric <= hi)]

    # iqr_factor == 0 -> keep everything
    else:
        trimmed = numeric

    if trimmed.nunique() < 2:
        return None
        # raise ValueError("Too few distinct points after outlier trimming")

    values = trimmed.to_numpy(dtype=float)

    mean, sd = values.mean(), values.std(ddof=1)

    # -----------------------------------------------------------------
    # Figure / Axes
    # -----------------------------------------------------------------
    fig, ax = plt.subplots(figsize=(7, 4))

    # -----------------------------------------------------------------
    # Histogram – percentages
    # -----------------------------------------------------------------
    weights = np.ones_like(values) * 100 / len(values)
    ax.hist(
        values,
        bins=bins,
        weights=weights,
        color=bar_color,
        edgecolor="black",
        alpha=0.8,
    )

    # -----------------------------------------------------------------
    # KDE curve – scale so it overlays histogram
    # -----------------------------------------------------------------
    xs = np.linspace(values.min(), values.max(), 512)
    kde = gaussian_kde(values)
    bin_width = (values.max() - values.min()) / bins
    ax.plot(
        xs,
        kde(xs) * bin_width * 100,
        lw=2,
        color=kde_color,
        label="KDE"
    )

    # -----------------------------------------------------------------
    # Mean ± SD markers
    # -----------------------------------------------------------------
    ax.axvline(mean, ls="--", color="grey", label=f"μ = {mean:.2f}")
    ax.axvline(mean, color=(1, 1, 1, 0), label=f"2σ = {2*sd:.2f}")
    ax.axvline(
        mean - sd,
        ls=":",
        color="grey",
        label=f"μ − σ = {mean - sd:.2f}"
    )
    ax.axvline(
        mean + sd,
        ls=":",
        color="grey",
        label=f"μ + σ = {mean + sd:.2f}"
    )

    # -----------------------------------------------------------------
    # Cosmetics
    # -----------------------------------------------------------------
    ax.set_xlabel(column)
    ax.set_ylabel("Percentage")
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=100, decimals=0))
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    if title:
        ax.set_title(title)

    # -----------------------------------------------------------------
    # Save
    # -----------------------------------------------------------------
    if save_to:
        fig.savefig(save_to, dpi=300, bbox_inches="tight")

    return fig
