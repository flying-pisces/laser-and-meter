import pandas as pd


def merge_dataframes_on_columns(dataframes, join_columns):
    # Start with the first DataFrame in the list
    merged_df = dataframes[0]
    # print(merged_df.columns)
    # Iterate over the remaining DataFrames and merge them with the accumulated DataFrame
    for df in dataframes[1:]:
        merged_df = pd.merge(
            merged_df, df, on=join_columns, how="outer"
        )  # or 'inner' if you only want common values

    # Reorder the columns to have join_columns first
    # Get the columns that are not in join_columns
    other_columns = [col for col in merged_df.columns if col not in join_columns]

    # Reorder columns: join_columns first, then other columns
    merged_df = merged_df[join_columns + other_columns]

    return merged_df
