from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)

from maskhub.analysis_functions.utils.queries import get_da1_data
from maskhub.analysis_functions.utils.plotting import plot_and_fit_data_with_subplots


def da1_slope_with_group_by(
    die_id,
    wafer_name="",
    dataset_id=None,
    function_name_da1="resistorIV",
    cell_meta_keys=[
        "current_carry_width",
        "length_Sq",
        "align_electrical_mask_x",
        "align_electrical_mask_y",
    ],
    x_col="length_Sq",
    y_col="resistance",
    group_by=None,
    figsize=(12, 8),
    title_fontsize=14,
    label_fontsize=12,
    tick_fontsize=10,
):
    """
    Analyzes the relationship between two columns (`x_col` and `y_col`) in the dataset,
    grouped by specified columns, and calculates the slope and intercept for each group.

    The function generates a scatter plot with a linear fit for each group and outputs the
    fit parameters (slope and intercept) as a DataFrame. Additionally, it returns a summary
    plot and metadata information.

    Parameters:
        wafer_name (str): Name of the wafer.
        die_id (str): Identifier for the die.
        dataset_id (str): Identifier for the dataset.
        function_name_da1 (str): Name of the DA1 function to query. Defaults to "resistorIV".
        cell_meta_keys (list): List of metadata keys to include in the query.
        x_col (str): Column name to use as the x-axis in the plot.
        y_col (str): Column name to use as the y-axis in the plot.
        group_by (list or None): List of columns to group data by. If None, the data is not grouped.
        figsize (tuple): Tuple specifying the width and height of the figure. Defaults to (12, 8).
        title_fontsize (int): Font size for the subplot titles. Defaults to 14.
        label_fontsize (int): Font size for the axis labels. Defaults to 12.
        tick_fontsize (int): Font size for the axis tick labels. Defaults to 10.

    Returns:
        AnalysisFunctionOutput: An object containing the following:
            - `output` (dict): A dictionary representation of the DataFrame with slope and intercept for each group.
            - `meta` (dict): Metadata including analysis IDs.
            - `summary_plot` (bytes): The summary plot as a PNG image.
            - `supplementary_plots` (dict): A dictionary of supplementary plots (empty in this implementation).
            - `die_id` (str): The ID of the die used in the analysis.

    Raises:
        ValueError: If the required columns are missing in the dataset or if the group_by columns are not present.

    Example:
        >>> result = da1_slope_with_group_by(
                wafer_name="Wafer123",
                die_id="Die456",
                dataset_id="Dataset789",
                x_col="length_Sq",
                y_col="resistance",
                group_by=["current_carry_width"]
            )
        >>> print(result.output)  # Outputs the slope and intercept for each group
    """
    # Retrieve data using the specified DA1 function
    da1_df, analyses = get_da1_data(
        die_id, dataset_id, function_name_da1, cell_meta_keys
    )

    # Generate scatter plots with linear fits for each group
    main_fig, da2_df = plot_and_fit_data_with_subplots(
        df=da1_df,
        x_col=x_col,  # Column name for x-axis
        y_col=y_col,  # Column name for y-axis
        group_by=group_by,  # List of columns to group by
        figsize=figsize,
        title_fontsize=title_fontsize,
        label_fontsize=label_fontsize,
        tick_fontsize=tick_fontsize,
    )

    # Placeholder for supplementary plots (currently empty)
    supplementary_plots = {}

    # Return the results as an AnalysisFunctionOutput
    return AnalysisFunctionOutput(
        output=da2_df.to_dict(orient="list"),
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
        },
        summary_plot=matplotlib_fig_to_png(main_fig),
        supplementary_plots=supplementary_plots,
        die_id=die_id,
    )
