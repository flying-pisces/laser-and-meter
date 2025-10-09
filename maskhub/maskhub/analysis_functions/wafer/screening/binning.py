import pandas as pd


def apply_binning(mask_filters, mask_filters_A, mask_filters_B, df_processed):
    # Handle cases where mask_filters_A or mask_filters_B are None
    if mask_filters_A is None:
        mask_filters_A = pd.Series([True] * len(df_processed), index=df_processed.index)
    if mask_filters_B is None:
        mask_filters_B = pd.Series([True] * len(df_processed), index=df_processed.index)

    # Binning
    mask_bin_A = mask_filters & mask_filters_A
    mask_bin_B = mask_filters & mask_filters_B & (~mask_filters_A)
    mask_bin_C = ~(mask_bin_A | mask_bin_B)

    df_processed["bin"] = ""
    df_processed.loc[mask_bin_A, "bin"] = "A"
    df_processed.loc[mask_bin_B, "bin"] = "B"
    df_processed.loc[mask_bin_C, "bin"] = "C"

    # Assign bin priorities
    bin_priority_map = {"A": 1, "B": 2, "C": 3}
    df_processed["bin_priority"] = df_processed["bin"].map(bin_priority_map)

    device_ranking_mask = mask_bin_A | mask_bin_B

    return df_processed, device_ranking_mask
