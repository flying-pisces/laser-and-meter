from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


from maskhub.analysis_functions.utils.df_tools import merge_dataframes_on_columns
from maskhub.analysis_functions.utils.queries import get_da1_data
from maskhub.analysis_functions.utils.plotting import (
    get_fit_quality_iv,
    find_outliers_and_return_ids_RT,
    plot_scatter_group,
    generate_box_plot_and_summary_stat,
    plot_heatmap_with_custom_cmap,
)


def calculate_deviation(df1, df2, group_by_full, column_names):
    """
    Calculate the deviation for multiple columns in df1 relative to the median values in df2.

    Parameters:
    - df1: The first dataframe (e.g., da1_df)
    - df2: The second dataframe with median values (e.g., combined_output)
    - group_by_full: The list of columns to group by.
    - column_names: List of column names to calculate deviation for (e.g., ['resistance_sc_ohm', 'another_column']).

    Returns:
    - df_merged: Dataframe with deviation percentages added for each specified column.
    """

    # 1. Keep df1 as it is, and select only the necessary columns from df2 for each column_name
    median_columns = [f"median_{col}" for col in column_names]
    df2_subset = df2[group_by_full + median_columns]  # Select group_by_full and the relevant median columns

    # 2. Merge df1 with the necessary columns from df2
    df_merged = pd.merge(df1, df2_subset, on=group_by_full, how="left")

    # 3. Calculate deviation for each column in column_names
    for col in column_names:
        median_col = f"median_{col}"  # Corresponding median column name
        deviation_col = f"deviation_pct_{col}"  # New column name for deviation
        # Deviation: (column_value - median_column_value) / median_column_value * 100
        df_merged[deviation_col] = ((df_merged[col] - df_merged[median_col]) / df_merged[median_col]) * 100

    return df_merged


def iv_RT_da2(
    die_id,
    wafer_name="182SK2SN6-98",
    dataset_id=292,
    function_name_da1="resistorIV",
    cell_meta_keys=[
        "current_carry_width",
        "length_sq",
        "nw_length",
        "align_electrical_mask_x",
        "align_electrical_mask_y",
        "X",
        "Y",
    ],
    group_by=None,
    subplot_grouping_column=None,
    main_fig_width=36,
    main_fig_height=16,
    main_fig_marker_size=1000,
    main_fig_text_font_size=10,
    main_fig_tick_label_fontsize=14,
    main_fig_axis_label_fontsize=16,
    sup_fig_width_factor=1.9,
    sup_fig_height_factor=3.5,
    use_eng_formatter_y_sup=False,
    da1_fit_quality_fig_size=(40, 10),
    r_squared_cutoff=0.99,
    remove_outliers=False,
    outlier_tolerance=1e6,
):
    da1_df, analyses = get_da1_data(die_id, dataset_id, function_name_da1, cell_meta_keys)
    # print("da1 columns", da1_df.columns)
    # display(da1_df[['device_id', 'resistor_separation']])

    # Check if da1_df is empty
    if da1_df.empty:
        print(f"Error: No data found for die_id={die_id}, dataset_id={dataset_id}. Exiting.")
        return None  # Exit the function early

    # Default `subplot_grouping_column` and `group_by` to empty lists if they are None
    subplot_grouping_column = [] if subplot_grouping_column is None else subplot_grouping_column
    group_by = [] if group_by is None else group_by

    # Combine the columns to check
    # If subplot_grouping_column is not empty, ensure it's treated as a list before combining
    if isinstance(subplot_grouping_column, str):
        required_columns = group_by + [subplot_grouping_column]
    else:
        required_columns = group_by + subplot_grouping_column

    # Check if all required columns exist in da1_df
    missing_columns = [col for col in required_columns if col not in da1_df.columns]

    if missing_columns:
        raise ValueError(f"Missing required columns in da1_df: {', '.join(missing_columns)}")

    # Check if any of the required columns contain None values
    columns_with_nones = [col for col in required_columns if da1_df[col].isnull().any()]

    if columns_with_nones:
        raise ValueError(f"Columns with None values in da1_df: {', '.join(columns_with_nones)}")

    # Get unique temperatures
    unique_temps = da1_df["temperature_k"].unique()
    all_temp_dfs = []
    all_temp_outlier_dfs = []

    # Create the main figure with dynamic rows based on the number of unique temperatures
    main_fig, axes = plt.subplots(
        nrows=len(unique_temps),  # 1 row per temperature
        ncols=1,
        figsize=(main_fig_width, main_fig_height * len(unique_temps)),
    )

    if len(unique_temps) == 1:
        axes = [axes]  # Ensure axes is a list for consistent indexing

    # Create the supplementary figure

    if len(unique_temps) > 1:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=len(unique_temps),
            ncols=2,
            figsize=(sup_fig_width_factor * 12, sup_fig_height_factor * 8),
        )

    else:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(sup_fig_width_factor * 12, sup_fig_height_factor * 8),
        )
        sup_axes_1 = [sup_axes_1]

    # Plots

    for i, temp in enumerate(unique_temps):
        temp_df = da1_df[da1_df["temperature_k"] == temp]

        if temp_df.empty:
            continue

        die_tuple = temp_df["die"].iloc[0]

        # Main Fig
        axes[i] = plot_heatmap_with_custom_cmap(
            da1_df,
            ax=axes[i],
            cmap_name="inferno",
            xlabel_fontsize=main_fig_axis_label_fontsize,
            ylabel_fontsize=main_fig_axis_label_fontsize,
            tick_label_fontsize=main_fig_tick_label_fontsize,
            text_font_size=main_fig_text_font_size,
            marker_size=main_fig_marker_size,
        )

        # Supplementary Plot 1
        # print(sup_axes_1[i][0])
        (
            sup_axes_1[i][0],
            outlier_measurement_ids_res,
            outlier_device_ids_res,
            outlier_details_df_res,
        ) = plot_scatter_group(
            df=da1_df,
            group_by=group_by,
            y_axis_column_name="resistance",
            outlier_column_name="resistance",
            ax=sup_axes_1[i][0],
            title_string=f"Resistance_ohm Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: RT )",
            label_x=group_by,
            label_y="resistance_Ohm",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=use_eng_formatter_y_sup,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_RT,
            outlier_tolerance=outlier_tolerance,
        )

        sup_axes_1[i][1], df_res = generate_box_plot_and_summary_stat(
            df=da1_df,
            outlier_measurement_ids=outlier_measurement_ids_res,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="resistance",
            ax=sup_axes_1[i][1],
            title_string=f"Resistance_ohm Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: RT)",
            label_x=group_by,
            label_y="resistance_Ohm",
            use_eng_formatter_y=use_eng_formatter_y_sup,
            unit="Ohms",
            calculate_yield=True,
            remove_outliers=False,
        )

        # Collect all dataframes for the current temperature
        df_list = [df_res]

        df_outlier_list = [
            outlier_details_df_res,
        ]

        default_keys_list = ["wafer_id", "die", "device_group_id", "temperature_k"]
        # print("subplot_grouping_column", subplot_grouping_column)
        # print("group_by", group_by)

        if isinstance(subplot_grouping_column, str):
            group_by_full = default_keys_list + [subplot_grouping_column] + group_by

        else:
            group_by_full = default_keys_list + subplot_grouping_column + group_by

        # print("group_by_full", group_by_full)
        group_by_outliers = group_by_full + ["device_id", "measurement_id"]

        temp_output = merge_dataframes_on_columns(df_list, group_by_full)
        temp_output_outlier = merge_dataframes_on_columns(df_outlier_list, group_by_outliers)
        all_temp_dfs.append(temp_output)
        all_temp_outlier_dfs.append(temp_output_outlier)

    # Concatenate all dataframes for each temperature into a single dataframe
    combined_output = pd.concat(all_temp_dfs, ignore_index=True)
    combined_output_outlier = pd.concat(all_temp_outlier_dfs, ignore_index=True)
    column_names = ["resistance"]
    da1_df_with_deviation = calculate_deviation(da1_df, combined_output, group_by_full, column_names)

    # Supplementary Plot 0 on fit quality

    fit_quality_fig_size = da1_fit_quality_fig_size
    sup_fig_0, sup_axes_0 = plt.subplots(figsize=fit_quality_fig_size)
    sup_axes_0, measurement_ids_below_cutoff = get_fit_quality_iv(
        ax=sup_axes_0,
        df=da1_df,
        r_squared_cutoff=r_squared_cutoff,
        title_string=f"fit quality vs device_id\n(Wafer: {wafer_name}, Die: {die_tuple})",
        x_col="device_id",
        y_axis_column_name="r_squared",
        label_x="device_id",
        label_y="r_squared",
        label_fontsize=40,
        tick_fontsize=15,
    )

    sup_fig_dict = {
        "sup_plot_1": sup_fig_0,
        "sup_plot_2": sup_fig_1,
    }
    supplementary_plots = matplotlib_fig_dict_to_png_dict(sup_fig_dict)

    return AnalysisFunctionOutput(
        output=combined_output.to_dict(orient="list"),
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids of bad da1 fits": measurement_ids_below_cutoff,
            "measurement_ids of outlier resistance": outlier_measurement_ids_res,
            "device_ids of outlier resistance": outlier_device_ids_res,
            "outlier_details_df": combined_output_outlier.replace(np.nan, None).to_dict(orient="list"),
            "da1_details": da1_df_with_deviation.replace(np.nan, None).to_dict(orient="list"),
        },
        summary_plot=matplotlib_fig_to_png(main_fig),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
