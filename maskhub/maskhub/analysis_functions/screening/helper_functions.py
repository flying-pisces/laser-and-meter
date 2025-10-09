"""
MaskHub – Screening Helper Functions
====================================

Fast, composable helpers for munging photonic-wafer screening data
stored in **pandas** DataFrames.  The functions in this module are
intentionally small and side-effect free so they can be embedded in
*code snippets* that are executed on-the-fly inside the
``circuit_screening_v2`` pipeline.

-------------------------------------------------------------------
Typical workflow
-------------------------------------------------------------------
1.  **`filter_params`** – Pick out a *slice* of a device-level DataFrame
    by fixing one or more categorical *parameter* columns (e.g. select
    port 1 → 4 of an interferometer).  Optionally drop those parameter
    columns afterwards.

2.  **`multi_devices`** – Collapse the filtered device-level metrics to a
    single **die-level** record by aggregating over *device_name*.
    Statistics such as *mean* and *std* are appended to each metric
    column.

3.  **`interp_on_test`** – When a circuit and its test structure are
    physically offset inside a die, interpolate a metric measured at the
    test site onto the circuit location.  Under the hood the helper
    `_hybrid_2d_interpolate` performs

       • C¹-smooth Clough–Tocher **or** linear interpolation
       • simple two-point gradient extrapolation for edge queries
       • nearest-neighbour back-fill as a failsafe

4.  **`interp_1d`** – For *scalar vs. scalar* relationships (e.g. bias
    voltage → wavelength shift), build a 1-D interpolator and evaluate it
    at user-supplied query points—optionally with linear, cubic, or
    higher-order splines.
    guaranteeing finite output (no NaNs).

-------------------------------------------------------------------
DataFrame conventions
-------------------------------------------------------------------
Every public helper expects these **spatial keys** to be present:

``die_x`` (int)   Die index along wafer X
``die_y`` (int)   Die index along wafer Y
``device_name``   (only for *device-level* frames)

All other columns are treated as *metrics* or *parameters* depending on
context and are passed through unmodified unless explicitly dropped.

-------------------------------------------------------------------
Example (abridged)
-------------------------------------------------------------------
>>> # Select optical-in = 1 and optical-out = 4, then average resistance
>>> df1 = hf.filter_params(a[1].df,
...                        param_select={'optical_in': 1,
...                                      'optical_out': 4})
>>> df2 = hf.multi_devices(a[2].df)
>>> df3 = hf.interp_on_test(df, 'w0_THz',
...                         die_sizes_mm=(25.79, 32.79),
...                         test_coords_mm=(3.25, 27.43),
...                         device_coords_mm=(5.751, 26.96))

See the docstrings of the individual functions for full parameter,
return-value, and algorithmic details.
"""

from typing import Literal, Mapping

import numpy as np
import pandas as pd

from pandas import DataFrame
from scipy.spatial import cKDTree
from scipy.interpolate import (
    interp1d,
    CloughTocher2DInterpolator,
    LinearNDInterpolator
)

from maskhub.analysis_functions.screening.validator import validate_df


def _get_identifier_columns(df: DataFrame) -> list[str]:
    """
    Return the column names that uniquely identify a *subject* row.

    A subject is defined by the die coordinates plus **either**
    ``device_name`` (measurement-level data) **or**
    ``device_group_name`` (die-level aggregates).

    Parameters
    ----------
    df:
        The DataFrame to inspect.

    Returns
    -------
    list[str]
        ``["die_x", "die_y", "device_name"]`` or
        ``["die_x", "die_y", "device_group_name"]``.

    Raises
    ------
    ValueError
        If neither ``device_name`` nor ``device_group_name`` is present.
    """
    base_cols = ["die_x", "die_y"]

    if "device_name" in df.columns:
        return [*base_cols, "device_name"]
    if "device_group_name" in df.columns:
        return [*base_cols, "device_group_name"]

    raise ValueError(
        "Expected either 'device_name' or 'device_group_name' in columns; "
        f"columns present: {list(df.columns)}"
    )


def filter_params(
    df: DataFrame,
    *,
    param_select: Mapping[str, int],
    drop_param_cols: bool = True,
) -> DataFrame:
    """
    Keep only those rows whose *parameter* columns match ``param_select``.

    Parameters
    ----------
    df:
        Input dataframe. Must include ``die_x``, ``die_y``,
        (``device_name`` or ``device_group_name``) and every key in
        *param_select*.  Each *parameter* column may itself contain
        sequences (→ exploded if necessary).
    param_select:
        Mapping *{param_name: index_to_keep}* that encodes the desired slice of
        each parameter dimension.
    drop_param_cols:
        If *True* (default) the *parameter* columns listed in
        ``param_select.keys()`` are removed from the result.

    Returns
    -------
    DataFrame
        *Always present* columns
        ``die_x``, ``die_y``, ``device_name`` **plus** every non-parameter
        column that was already in *df*.

        *Absent* columns
        All keys of ``param_select`` **if** ``drop_param_cols=True``
        (otherwise they remain).

        In short, the result looks like the original frame **minus** the rows
        that do not satisfy the parameter filter (and, optionally, minus the
        parameter columns themselves).
    """

    base_cols = _get_identifier_columns(df)
    required = base_cols + [*param_select]
    validate_df(df, required_cols=list(required))

    # Explode everything except base columns
    # ["die_x", "die_y", "device_name or device_group_name"]
    to_explode = [c for c in df.columns if c not in base_cols]
    df = df.explode(column=to_explode)

    # Filter dataframe based on port selection.
    for param, idx in param_select.items():
        df = df[df[param] == idx]

    # Drop the port columns we no longer need
    if drop_param_cols:
        df = df.drop(columns=list(param_select))

    return df


def multi_devices(
    df: DataFrame,
    stats: list[str] | None = None,
):
    """
    Aggregate *metric* columns over all devices at the **die level**.

    Parameters
    ----------
    df:
        Frame containing at least ``die_x``, ``die_y`` and (``device_name``
        or ``device_group_name``). All remaining columns are treated as scalar
        metrics.
    stats:
        Iterable of reduction names accepted by
        :py:meth:`pandas.core.groupby.GroupBy.agg`.
        Defaults to ``["mean", "std"]``.

    Returns
    -------
    DataFrame
        Columns:

        * ``die_x``, ``die_y`` – one row per die.
        * For **each** original metric column *m* and **each** statistic *s*
          in ``stats`` a new column named ``f"{m}_{s}"``.

        Example with metrics ``loss`` and ``accuracy`` and stats
        ``["mean", "std"]``:

        ``["die_x", "die_y", "loss_mean", "loss_std",
        "accuracy_mean", "accuracy_std"]``
    """

    # validate_df(df, required_cols=["die_x", "die_y", "device_name"])

    if stats is None:
        stats = ["mean", "std"]

    df = df.copy()
    base_cols = _get_identifier_columns(df)

    metric_cols = [c for c in df.columns if c not in base_cols]

    agg = df.groupby(["die_x", "die_y"])[metric_cols].agg(stats)
    agg.columns = [f"{m}_{stat}" for m, stat in agg.columns]

    agg = agg.reset_index()

    return agg


InterpKind = Literal["cubic", "linear"]


def _hybrid_2d_interpolate(
    points: np.ndarray,
    values: np.ndarray,
    queries: np.ndarray,
    *,
    kind: InterpKind = "linear",
) -> np.ndarray:
    """
    Evaluate a three-stage surface at each *query* location:

        1. Linear or Clough–Tocher spline (smooth C¹) interpolation
        2. Two-point gradient extrapolation along nearest edge
        3. Nearest-neighbour back-fill (failsafe)

    Parameters
    ----------
    points:
        ``(n, 2)`` array-like of (*x*, *y*) coordinates where *values* were
        measured.  Must span at least a 2-simplex (non-collinear).
    values:
        ``(n,)`` array-like of scalar measurements corresponding to *points*.
    queries:
        ``(m, 2)`` array-like of (*x*, *y*) locations at which the hybrid
        surface is to be evaluated.
    kind:
        * ``"cubic"`` -> use `CloughTocher2DInterpolator` (C¹ smooth bicubic
          patches).
        * ``"linear"`` -> use `LinearNDInterpolator` (piece-wise linear
          surface).
    Returns
    -------
    np.ndarray
        One-dimensional array of length *m* containing the interpolated or
        extrapolated values.  Guaranteed **finite**; no NaNs.
    """

    # --------------------------
    # 1. smooth interpolation
    # --------------------------
    if kind == "cubic":
        primary = CloughTocher2DInterpolator(points, values, fill_value=np.nan)
    elif kind == "linear":
        primary = LinearNDInterpolator(points, values, fill_value=np.nan)
    else:  # defensive guard­­­—should never happen due to type hint
        raise ValueError(f"Unknown kind {kind!r}; choose 'cubic' or 'linear'.")

    out = primary(queries[:, 0], queries[:, 1]).astype(float)

    # --------------------------------------
    # 2. gradient extrapolation where NaN
    # --------------------------------------
    need_grad = np.isnan(out)
    if need_grad.any():
        tree = cKDTree(points)
        dists, idxs = tree.query(queries[need_grad], k=2)

        p1, p2 = points[idxs[:, 0]], points[idxs[:, 1]]
        v1, v2 = values[idxs[:, 0]], values[idxs[:, 1]]

        vec_edge = p2 - p1
        vec_query = queries[need_grad] - p1
        t = (
            np.einsum("ij,ij->i", vec_query, vec_edge)
            / np.einsum("ij,ij->i", vec_edge, vec_edge)
        )
        out[need_grad] = v1 + t * (v2 - v1)

    # ----------------------------------------
    # 3. nearest neighbour for any stragglers
    # ----------------------------------------
    still_nan = np.isnan(out)
    if still_nan.any():
        tree = cKDTree(points)
        _, idx = tree.query(queries[still_nan], k=1)
        out[still_nan] = values[idx]

    return out


def interp_on_test(
    df: DataFrame,
    param: str,
    *,
    die_sizes_mm: tuple[float, float],
    test_coords_mm: tuple[float, float],
    device_coords_mm: tuple[float, float],
) -> DataFrame:
    """
    Interpolate *target* label measured at the test sites to the device sites
    across the entire wafer.

    Parameters
    ----------
    df:
        Must contain integer columns ``die_x`` and ``die_y`` plus *param*.
    param:
        Column holding the quantity to be interpolated.
    die_sizes_mm:
        Physical width and height of a die in millimetres.
    test_coords_mm:
        (x, y) position of the *test* structure **inside a die**, in mm.
    device_coords_mm:
        (x, y) position of the *device* you care about **inside a die**, in mm.

    Returns
    -------
    DataFrame
        Original frame with a new column ``{param}_interp`` that contains
        the interpolated / mildly extrapolated values at each device site.
    """

    # Validate the input dataframe
    validate_df(df, required_cols=["die_x", "die_y", param])

    # Absolute wafer-level coordinates for test and device positions
    die_w, die_h = die_sizes_mm
    df = df.copy()

    df["test_x"] = df["die_x"] * die_w + test_coords_mm[0]
    df["test_y"] = df["die_y"] * die_h + test_coords_mm[1]
    df["device_x"] = df["die_x"] * die_w + device_coords_mm[0]
    df["device_y"] = df["die_y"] * die_h + device_coords_mm[1]

    # Calculate the points and queries for interpolation.
    pts = df[["test_x", "test_y"]].to_numpy()
    vals = df[param].to_numpy()
    q_pts = df[["device_x", "device_y"]].to_numpy()

    df[f"{param}_interp"] = _hybrid_2d_interpolate(pts, vals, q_pts)

    return df


def interp_1d(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    queries: pd.Series | np.ndarray,
    *,
    kind: str = "linear",
) -> pd.Series:
    """
    One-dimensional interpolation **y(x)** evaluated at arbitrary query points.

    Parameters
    ----------
    df:
        Source DataFrame. Must contain numeric (or coercible-to-numeric)
        columns *x_col* and *y_col*.
    x_col:
        Column name to use as the **x-axis** (independent variable).
    y_col:
        Column name to use as the **y-axis** (dependent variable).
    queries:
        1-D array-like or ``pd.Series`` of *x* positions at which to compute
        interpolated *y* values.  NaNs in *queries* propagate to the result.
    kind:
        Interpolator flavour passed straight to
        :pyfunc:`scipy.interpolate.interp1d` (e.g. ``"linear"``, ``"cubic"``,
        ``"quadratic"``).  Defaults to ``"linear"``.

    Returns
    -------
    pd.Series
        Interpolated *y* values indexed the same as *queries* (if *queries*
        is a ``Series``) or default RangeIndex otherwise.  NaNs appear where
        *queries* were NaN **or** where the input data contained too few valid
        points to extrapolate.
    """

    #  ensure numeric training data
    x = pd.to_numeric(df[x_col], errors="coerce").to_numpy()
    y = pd.to_numeric(df[y_col], errors="coerce").to_numpy()
    mask = (~np.isnan(x)) & (~np.isnan(y))  # drop rows with NaN
    if mask.sum() < 2:
        raise ValueError("Not enough valid points to build interpolator")

    # ensure numeric queries
    q = pd.to_numeric(queries, errors="coerce").to_numpy()

    # interpolate
    f = interp1d(
        x[mask],
        y[mask],
        kind=kind,
        fill_value="extrapolate",
        bounds_error=False,
        assume_sorted=False,
    )
    # NaNs stay NaN
    result = f(q)

    return pd.Series(result, index=getattr(queries, "index", None))
