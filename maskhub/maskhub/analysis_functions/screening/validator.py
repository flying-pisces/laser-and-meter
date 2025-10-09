"""General-purpose validation utilities for ensuring data integrity."""

import pandas as pd

from pandas import DataFrame


def validate_df(
    df: DataFrame,
    *,
    required_cols: list[str],
    numeric_cols: list[str] | None = None,
    die_duplication: bool = False,
    context: str = "",
) -> None:
    """
    Raise a descriptive :class:`ValueError` if ``df`` is missing columns,
    contains non-numeric data where numeric is expected, or shows duplicate
    (die_x, die_y) coordinates.

    Parameters
    ----------
    df:
        Frame to inspect.
    required_cols:
        Columns that **must** exist.
    numeric_cols:
        Sub-set of *required_cols* that must be numeric.  If *None* no
        type-checking is done.
    context:
        Extra label prepended to the error message so you immediately know
        which pipeline step failed.
    """
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"{context}: missing columns {missing!r}")

    if numeric_cols:
        bad = [
            c for c in numeric_cols
            if not pd.api.types.is_numeric_dtype(df[c])
        ]
        if bad:
            print(df["EO_slope"].dtype)
            raise ValueError(f"{context}: columns {bad!r} must be numeric")

    if die_duplication:
        duplicates = df.duplicated(["die_x", "die_y"])
        if duplicates.any():
            coords = df.loc[duplicates, ["die_x", "die_y"]].values
            raise ValueError(
                f"{context}: duplicate die coordinates {coords!r}"
            )
