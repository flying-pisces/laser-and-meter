import operator


def sort_values(df, key, **kwargs):
    """
    Sorts the data frame "df" by "key" with the added capability that the
    sort can be ordered by a basic operation on a pair of columns when the
    "key" is a tuple of (left column name, operator, right column name).
    """
    if isinstance(key, str):
        return df.sort_values(key, **kwargs)

    col_left, op, col_right = key

    kwargs["key"] = lambda left_series: getattr(operator, op)(
        left_series, df[col_right]
    )

    return df.sort_values(col_left, **kwargs)


def get_column(df, key):
    """
    Gets the column of the data frame "df" specified by "key". Returns the
    result of a basic operation on a pair of columns when the "key" is a
    tuple of (left column name, operator, right column name).
    """
    if isinstance(key, str):
        return df[key]
    col_left, op, col_right = key
    return getattr(operator, op)(df[col_left], df[col_right])
