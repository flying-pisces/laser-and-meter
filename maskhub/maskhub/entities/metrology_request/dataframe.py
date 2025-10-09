import re
from io import StringIO
from typing import Optional, cast, Tuple

import pandas as pd

from maskhub.core.aws import download_from_s3

HEADER_SEPARATOR_LIMIT = 2
BUCKET_NAME = "analytics-mbe-data-warehouse"


class MetrologyDataDataframeParsingError(Exception):
    pass


def _strip_line(line: str) -> str:
    return re.sub("[ï»¿Â½\u00a0]", "", line).rstrip() + "\n"


def _to_dataframe(data: StringIO, **kwargs) -> Optional[pd.DataFrame]:
    try:
        data.seek(0)
        return pd.read_csv(cast(str, data), **kwargs)
    except (FileNotFoundError, pd.errors.EmptyDataError) as e:
        raise MetrologyDataDataframeParsingError(
            f"Exception: {e}. Cannot cast the following into a DataFrame:{data.getvalue()}"
        )


def _extract_header_and_data(filepath, delimiter) -> Tuple[StringIO, StringIO]:
    header, data = StringIO(), StringIO()
    in_header_field = True
    f = download_from_s3(filepath, bucket=BUCKET_NAME).read().decode("windows-1252")
    for line in f.split("\n"):
        stripped_line = _strip_line(line)
        if not in_header_field:
            data.write(stripped_line)
        elif stripped_line.count(delimiter) < HEADER_SEPARATOR_LIMIT:
            header.write(stripped_line)
        else:
            data.write(stripped_line)
            in_header_field = False

    return header, data


def _apply_header_as_data_context_fields(
    header_df: pd.DataFrame, df: pd.DataFrame
) -> pd.DataFrame:
    try:
        return df.assign(**header_df[1].to_dict())
    except (KeyError, TypeError):
        return df


def create_df_from_header_and_data(filepath, delimiter) -> Optional[pd.DataFrame]:
    header, data = _extract_header_and_data(filepath, delimiter)

    data_df = _to_dataframe(data, sep=delimiter)
    if data_df is None:
        raise MetrologyDataDataframeParsingError(
            f"No data found in {filepath}. Assuming file has no data"
        )

    try:
        header_df = _to_dataframe(header, sep=delimiter, header=None, index_col=0)
        if header_df is not None:
            data_df = _apply_header_as_data_context_fields(header_df, data_df)
    except Exception:
        pass

    return data_df
