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
    plot_scatter_group,
    generate_box_plot_and_summary_stat,
    find_outliers_and_return_ids_cryo,
    get_fit_quality_iv,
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


def pnrd_iv_da2(
    die_id,
    wafer_name="",
    dataset_id=None,
    function_name_da1="pnrd_iv",
    cell_meta_keys=[
        "current_carry_width",
        "resistor_layer",
        "via",
        "contact_width",
        "contact_overlap",
        "additional_resistor_length_sq",
        "L_nH",
    ],
    group_by=[
        "resistor_layer",
        "L_nH",
        "via",
        "contact_overlap",
        "additional_resistor_length_sq",
    ],
    subplot_grouping_column="contact_width",
    fig_width_factor=1.9,
    fig_height_factor=9.5,
    plot_quality_fig_size=(40, 10),
    fig_width_factor_sup=1.9,
    fig_height_factor_sup=3.5,
    r_squared_cutoff=0.998,
    remove_outliers=False,
    outlier_tolerance=0.1,
):
    """
    Analyzes PN junction resistance data by generating plots and statistical summaries.

    Parameters:
        die_id (int): Identifier for the die.
        wafer_name (str): Name of the wafer.
        dataset_id (int): Identifier for the dataset.
        function_name_da1 (str): Name of the DA1 function to query data. Defaults to 'pnrd_iv'.
        cell_meta_keys (list of str): Metadata keys to include in the analysis.
        group_by (list of str): Columns to group data by for plots.
        subplot_grouping_column (str): Column to use for subplot grouping.
        fig_width_factor (float): Width scaling factor for the main figure.
        fig_height_factor (float): Height scaling factor for the main figure.
        plot_quality_fig_size (tuple of int): Size of the fit quality plot.
        fig_width_factor_sup (float): Width scaling factor for supplementary figures.
        fig_height_factor_sup (float): Height scaling factor for supplementary figures.
        r_squared_cutoff (float): R-squared cutoff for fit quality assessment.
        remove_outliers (bool): Whether to remove outliers from plots and calculations.
        outlier_tolerance (float): Tolerance for outlier detection.

    Returns:
        AnalysisFunctionOutput: Contains the analysis results, metadata, and generated plots.
    """

    da1_df, analyses = get_da1_data(die_id, dataset_id, function_name_da1, cell_meta_keys)

    # Add the current window plot

    da1_df["current_window_A"] = da1_df["current_switch_A"] - da1_df["current_hotspot_A"]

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
        nrows=len(unique_temps) * 2,  # 2 rows per temperature
        ncols=2,
        figsize=(fig_width_factor * 12, fig_height_factor * 8 * len(unique_temps)),
    )

    # Create the supplementary figure

    if len(unique_temps) > 1:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=len(unique_temps),
            ncols=2,
            figsize=(
                fig_width_factor_sup * 12,
                fig_height_factor_sup * 8 * len(unique_temps),
            ),
        )

        sup_fig_2, sup_axes_2 = plt.subplots(
            nrows=len(unique_temps),
            ncols=2,
            figsize=(
                fig_width_factor_sup * 12,
                fig_height_factor_sup * 8 * len(unique_temps),
            ),
        )
        sup_fig_3, sup_axes_3 = plt.subplots(
            nrows=len(unique_temps),
            ncols=2,
            figsize=(
                fig_width_factor_sup * 12,
                fig_height_factor_sup * 8 * len(unique_temps),
            ),
        )

    else:
        sup_fig_1, sup_axes_1 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8),
        )
        sup_axes_1 = [sup_axes_1]  # Ensure it's a list for consistency in indexing

        sup_fig_2, sup_axes_2 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8),
        )
        sup_axes_2 = [sup_axes_2]  # Ensure it's a list for consistency in indexing

        sup_fig_3, sup_axes_3 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8),
        )
        sup_axes_3 = [sup_axes_3]  # Ensure it's a list for consistency in indexing

        sup_fig_4, sup_axes_4 = plt.subplots(
            nrows=1,
            ncols=2,
            figsize=(fig_width_factor_sup * 12, fig_height_factor_sup * 8),
        )
        sup_axes_4 = [sup_axes_4]  # Ensure it's a list for consistency in indexing

    #  Plots

    for i, temp in enumerate(unique_temps):
        temp_df = da1_df[da1_df["temperature_k"] == temp]

        if temp_df.empty:
            continue

        die_tuple = temp_df["die"].iloc[0]

        # Switching current plots

        (
            axes[i * 2][0],
            outlier_measurement_ids_Isw,
            outlier_device_ids_Isw,
            outlier_details_df_Isw,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="current_switch_A",
            outlier_column_name="current_switch_A",
            ax=axes[i * 2][0],
            title_string=f"Switching Current Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_switch_A",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=True,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )
        axes[i * 2][1], df_Isw = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_Isw,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="current_switch_A",
            ax=axes[i * 2][1],
            title_string=f"Switching Current Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_switch_A",
            use_eng_formatter_y=True,
            unit="uA",
            calculate_yield=False,
            remove_outliers=remove_outliers,
        )

        # Hotspot current plots

        (
            axes[i * 2 + 1][0],
            outlier_measurement_ids_Ihsp,
            outlier_device_ids_Ihsp,
            outlier_details_df_Ihsp,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="current_hotspot_A",
            outlier_column_name="current_hotspot_A",
            ax=axes[i * 2 + 1][0],
            title_string=f"Hotspot Current Variability\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_hotspot_A",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=False,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        axes[i * 2 + 1][1], df_Ihsp = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_Ihsp,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="current_hotspot_A",
            ax=axes[i * 2 + 1][1],
            title_string=f"Hotspot Current Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_hotspot_A",
            use_eng_formatter_y=False,
            unit="uA",
            calculate_yield=False,
            remove_outliers=remove_outliers,
        )

        # Supplementary Plot 1 : resistance_sc_ohm
        print(sup_axes_1[i][0])
        (
            sup_axes_1[i][0],
            outlier_measurement_ids_res_sc,
            outlier_device_ids_res_sc,
            outlier_details_df_res_sc,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="resistance_sc_ohm",
            outlier_column_name="resistance_sc_ohm",
            ax=sup_axes_1[i][0],
            title_string=f"Resistance_sc_ohm Variability\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_sc_Ohm",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=False,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )
        sup_axes_1[i][1], df_res_sc = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_res_sc,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="resistance_sc_ohm",
            ax=sup_axes_1[i][1],
            title_string=f"Resistance_sc_ohm Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_sc_Ohm",
            use_eng_formatter_y=False,
            unit="Ohms",
            calculate_yield=True,
            remove_outliers=remove_outliers,
        )

        # Supplementary Plot 2 : resistance_at_test_points
        (
            sup_axes_2[i][0],
            outlier_measurement_ids_res_test,
            outlier_device_ids_res_test,
            outlier_details_df_res_tp,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="resistance_at_test_points",
            outlier_column_name="resistance_at_test_points",
            ax=sup_axes_2[i][0],
            title_string=f"Resistance_at_test_points Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_at_test_points_Ohm",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=False,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        sup_axes_2[i][1], df_res_test = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_measurement_ids_res_test,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="resistance_at_test_points",
            ax=sup_axes_2[i][1],
            title_string=f"Resistance_at_test_points Statistics \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_at_test_points_Ohm",
            use_eng_formatter_y=False,
            unit="Ohms",
            calculate_yield=True,
            remove_outliers=remove_outliers,
        )

        # Supplementary Plot 3 : resistance_bounded_sc_ohm
        (
            sup_axes_3[i][0],
            outlier_measurement_ids_res_bounded,
            outlier_device_ids_res_bounded,
            outlier_details_df_res_bounded,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="resistance_bounded_sc_ohm",
            outlier_column_name="resistance_bounded_sc_ohm",
            ax=sup_axes_3[i][0],
            title_string=f"Bounded SC Resistance Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_bounded_sc_Ohm",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=False,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        sup_axes_3[i][1], df_res_bounded = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_details_df_res_bounded,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="resistance_bounded_sc_ohm",
            ax=sup_axes_3[i][1],
            title_string=f"Bounded SC Resistance Statistics\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="resistance_bounded_sc_Ohm",
            use_eng_formatter_y=False,
            unit="Ohms",
            calculate_yield=True,
            remove_outliers=remove_outliers,
        )

        # Supplementary Plot 4 : current_window_A
        (
            sup_axes_4[i][0],
            outlier_measurement_ids_current_win,
            outlier_device_ids_current_win,
            outlier_details_df_current_win,
        ) = plot_scatter_group(
            df=temp_df,
            group_by=group_by,
            y_axis_column_name="current_window_A",
            outlier_column_name="current_window_A",
            ax=sup_axes_4[i][0],
            title_string=f"Current Window Variability \n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_window_A",
            subplot_grouping_column=subplot_grouping_column,
            use_eng_formatter_y=True,
            use_log_scale_yaxis=False,
            outlier_function=find_outliers_and_return_ids_cryo,
            outlier_tolerance=outlier_tolerance,
        )

        sup_axes_4[i][1], df_res_current_win = generate_box_plot_and_summary_stat(
            df=temp_df,
            outlier_measurement_ids=outlier_details_df_current_win,
            group_by=group_by,
            subplot_grouping_column=subplot_grouping_column,
            y_axis_column_name="current_window_A",
            ax=sup_axes_4[i][1],
            title_string=f"Curren Window Statistics\n(Wafer: {wafer_name}, Die: {die_tuple}, Temp_K: {temp})",
            label_x=group_by,
            label_y="current_window_A",
            use_eng_formatter_y=True,
            unit="A",
            calculate_yield=False,
            remove_outliers=remove_outliers,
        )

        # Collect all dataframes for the current temperature
        df_list = [
            df_Isw,
            df_Ihsp,
            df_res_sc,
            df_res_test,
            df_res_bounded,
            df_res_current_win,
        ]

        df_outlier_list = [
            outlier_details_df_Isw,
            outlier_details_df_Ihsp,
            outlier_details_df_res_sc,
            outlier_details_df_res_tp,
            outlier_details_df_res_bounded,
            outlier_details_df_current_win,
        ]

        #         for i, df in enumerate(df_list, start=1):

        #             if df.empty:
        #                 print(f"DataFrame {i} is empty.")
        #             else:
        #                 print(f"DataFrame {i} is not empty.")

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
    column_names = [
        "current_switch_A",
        "current_hotspot_A",
        "resistance_sc_ohm",
        "resistance_at_test_points",
        "resistance_bounded_sc_ohm",
        "current_window_A",
    ]
    da1_df_with_deviation = calculate_deviation(da1_df, combined_output, group_by_full, column_names)

    #  Supplementary Plot 0 on fit quality
    fit_quality_fig_size = (40, 10)
    sup_fig_0, sup_axes_0 = plt.subplots(figsize=fit_quality_fig_size)
    sup_axes_0, measurement_ids_below_cutoff = get_fit_quality_iv(
        ax=sup_axes_0,
        df=da1_df,
        r_squared_cutoff=0.99,
        title_string=f"fit quality vs device_id\n(Wafer: {wafer_name}, Die: {die_tuple})",
    )

    sup_fig_dict = {
        "sup_plot_0": sup_fig_0,
        "sup_plot_1": sup_fig_1,
        "sup_plot_2": sup_fig_2,
        "sup_plot_3": sup_fig_3,
        "sup_plot_4": sup_fig_4,
    }
    supplementary_plots = matplotlib_fig_dict_to_png_dict(sup_fig_dict)

    return AnalysisFunctionOutput(
        output=combined_output.replace(np.nan, None).to_dict(orient="list"),
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids of bad da1 fits": measurement_ids_below_cutoff,
            "measurement_ids of outlier current_switch_A": outlier_measurement_ids_Isw,
            "device_ids of outlier current_switch_A": outlier_device_ids_Isw,
            "measurement_ids of outlier current_hotspot_A": outlier_measurement_ids_Ihsp,
            "device_ids of outlier current_hotspot_A": outlier_device_ids_Ihsp,
            "measurement_ids of outlier R_sc": outlier_measurement_ids_res_sc,
            "device_ids of outlier R_sc": outlier_device_ids_res_sc,
            "measurement_ids of outlier R_at_testpoints": outlier_measurement_ids_res_test,
            "device_ids of outlier R_at_testpoints": outlier_device_ids_res_test,
            "measurement_ids of outlier R_bounded": outlier_measurement_ids_res_bounded,
            "device_ids of outlier R_bounded": outlier_device_ids_res_bounded,
            "measurement_ids of outlier current_window_A": outlier_measurement_ids_current_win,
            "device_ids of outlier current_window_A": outlier_device_ids_current_win,
            "outlier_details_df": combined_output_outlier.replace(np.nan, None).to_dict(orient="list"),
            "da1_details": da1_df_with_deviation.replace(np.nan, None).to_dict(orient="list"),
        },
        summary_plot=matplotlib_fig_to_png(main_fig),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
