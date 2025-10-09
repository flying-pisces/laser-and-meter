import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from maskhub.core import configs
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub import models
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    metadata_header_str,
    extract_common_metadata,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)

from matplotlib.ticker import MaxNLocator
from typing import Tuple, List, Optional
from scipy.spatial import ConvexHull
from itertools import islice
from matplotlib.ticker import EngFormatter


def _download_data(analysis_state):
    analysis_state['measurement'] = models.Measurement.query.get(analysis_state['measurement_id'])
    analysis_state['df_downloaded'] = measurement_to_dataframe(analysis_state['measurement'])
    analysis_state['metadata'] = extract_common_metadata(analysis_state['measurement'], extended_search=True)

    return


def _find_minimal_rectangle(
    df: pd.DataFrame,
    col_name_x: str,
    col_name_y: str,
    col_name_status: str
) -> Optional[Tuple[List[float], List[float]]]:
    """
    This function was developed with ChatGPT.
    Finds the axis-aligned rectangle that includes the maximum number of True-status points
    and excludes all False-status points.

    Args:
        df: DataFrame containing x, y coordinates and status.
        col_name_x: Column name for x-values.
        col_name_y: Column name for y-values.
        col_name_status: Column name for boolean status.

    Returns:
        A tuple of ([min_x, max_x], [min_y, max_y]) if such a rectangle exists, else None.
    """
    true_points = df[df[col_name_status]].loc[:, [col_name_x, col_name_y]].to_numpy()
    false_points = df[~df[col_name_status]].loc[:, [col_name_x, col_name_y]].to_numpy()

    best_rect = None
    max_true_in_rect = -1

    for i in range(len(true_points)):
        for j in range(i + 1, len(true_points)):
            x_min, x_max = sorted([true_points[i][0], true_points[j][0]])
            y_min, y_max = sorted([true_points[i][1], true_points[j][1]])

            if np.any(
                (false_points[:, 0] >= x_min) & (false_points[:, 0] <= x_max) &
                (false_points[:, 1] >= y_min) & (false_points[:, 1] <= y_max)
            ):
                continue

            inside_true = (
                (true_points[:, 0] >= x_min) & (true_points[:, 0] <= x_max) &
                (true_points[:, 1] >= y_min) & (true_points[:, 1] <= y_max)
            )
            count = np.sum(inside_true)

            if count > max_true_in_rect:
                max_true_in_rect = count
                best_rect = ([x_min, x_max], [y_min, y_max])

    return best_rect


def _mark_points_within_rectangle(
    df: pd.DataFrame,
    rect: Tuple[List[float], List[float]],
    col_name_x: str,
    col_name_y: str,
    col_name_count_rate: str,
    min_cr_for_linearity: float = 1.0
) -> pd.DataFrame:
    """
    This function was developed with ChatGPT.
    Adds a boolean column 'within_rectangle' indicating whether each point lies within
    the specified rectangle.

    Args:
        df: DataFrame containing x and y coordinates.
        rect: Tuple of ([min_x, max_x], [min_y, max_y]) defining the rectangle.
        col_name_x: Column name for x-values.
        col_name_y: Column name for y-values.

    Returns:
        DataFrame with an added 'within_rectangle' boolean column.
    """
    x_bounds, y_bounds = rect
    within = (
        (df[col_name_x] >= x_bounds[0]) & (df[col_name_x] <= x_bounds[1]) &
        (df[col_name_y] >= y_bounds[0]) & (df[col_name_y] <= y_bounds[1]) &
        (df[col_name_count_rate] >= min_cr_for_linearity)
    )
    df['within_rectangle'] = within
    return df


def _convex_hull_true(df: pd.DataFrame, x: str, y: str, status: str) -> np.ndarray:
    """
    This function was developed with ChatGPT.
    Compute convex hull of points where status=True.

    Args:
        df: DataFrame with x, y coordinates and a boolean status column.
        x, y: Column names for coordinates.
        status: Column name for status flag.

    Returns:
        Array of hull vertices in order (Nx2).
    """
    pts = df[df[status]].loc[:, [x, y]].to_numpy()
    if len(pts) < 3:
        return pts
    hull = ConvexHull(pts)
    return pts[hull.vertices]


def _generate_fig_supp_slopes(analysis_state):
    # Load data from analysis state
    df_bright = analysis_state['df_bright']

    # Settings for plot
    size_of_grid = 10

    # Secondary quantities
    max_number_of_plots = size_of_grid ** 2

    # Generate figure
    fig, axs = plt.subplots(size_of_grid, size_of_grid,
                            figsize=(18, 16), squeeze=False, sharex=True, sharey=True, tight_layout=True)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid()
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor('black')

    # Iterate over bias groups
    for i, (key, df_group) in enumerate(islice(df_bright.groupby('voltage_source_V'), max_number_of_plots)):

        # Gather data
        key_str = EngFormatter("V", places=1).format_data(key)
        df_group_within_thresh = df_group[df_group['within_thresh']]

        axsf[i].plot(df_group['attenuation_dB'].values, df_group['count_rate_measured_cps'].values, '.')
        axsf[i].plot(df_group_within_thresh['attenuation_dB'].values,
                     df_group_within_thresh['count_rate_measured_cps'].values,
                     'o', color='green', alpha=0.5)
        axsf[i].set_title(key_str)  # Relative axis coordinates
        axsf[i].axhline(1.0, color='k')

        # Annotate with slopes
        for xi, yi, label in zip(df_group['attenuation_dB'].values,
                                 df_group['count_rate_measured_cps'].values,
                                 df_group['cr_log10_diff_left_per_dB']):
            axsf[i].annotate(f"{label:.2f}", (xi, yi), rotation=90, fontsize=7.5, va='top', ha='right')

        for xi, yi, label in zip(df_group['attenuation_dB'].values,
                                 df_group['count_rate_measured_cps'].values,
                                 df_group['cr_log10_diff_right_per_dB']):
            axsf[i].annotate(f"{label:.2f}", (xi, yi), rotation=90, fontsize=7.5, va='bottom', ha='left', color='C1')

        # Formatting
        axsf[0].set_xticks([df_bright['attenuation_dB'].min() - 5.0,
                            df_bright['attenuation_dB'].max() + 5.0])
        axsf[0].xaxis.set_major_formatter(EngFormatter('', places=0))
        axsf[0].yaxis.set_major_formatter(EngFormatter(''))
        axsf[0].set_ylim([1e-1, 2e9])
        axsf[0].set_yticks([1, 1e3, 1e6, 1e9])
        axsf[0].set_yscale('log')

    number_of_bias_setpoints = len(df_bright.groupby('voltage_source_V'))
    if number_of_bias_setpoints > max_number_of_plots:
        fig.suptitle(f'Warning: Measurement contains {number_of_bias_setpoints} bias setpoints, showing only '
                     f'first {max_number_of_plots}')

    plt.close()
    return fig


def _generate_main_fig(analysis_state):
    # Load data from analysis state
    df_analysis = analysis_state['df_analysis']
    linearity_found = analysis_state['linearity_found']
    min_cr_for_linearity = analysis_state['analysis_parameters']['min_cr_for_linearity']
    output = analysis_state['output']

    # Set up figure
    fig, axs = plt.subplots(squeeze=False)
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid()
        ax.set_axisbelow(True)
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor('black')
    axsf[0].xaxis.set_major_formatter(EngFormatter('A'))
    axsf[0].yaxis.set_major_formatter(EngFormatter(''))
    fig.subplots_adjust(top=0.80, right=0.75)

    # Plot
    for i, (key, df_group) in enumerate(df_analysis.groupby('attenuation_dB')):
        if key == 9999.0:
            axsf[0].plot(df_group['current_measure_A'].values,
                         df_group['count_rate_measured_cps'].values, '.',
                         color="#3D3D3D", marker='^', label='DCR')
        else:
            axsf[0].plot(df_group['current_measure_A'].values,
                         df_group['count_rate_measured_cps'].values, '.',
                         label=EngFormatter("dB", places=1).format_data(key))

        # Highlight points with slopes within tolerance
        df_group_within_thresh = df_group[df_group['within_thresh']]
        axsf[0].scatter(
            df_group_within_thresh['current_measure_A'].values,
            df_group_within_thresh['count_rate_measured_cps'].values,
            s=10**2,
            facecolors="green",
            edgecolors="black",
            alpha=0.5,
        )

    # Highlight linear region
    if linearity_found:
        # Load linearity quantities
        lin_min_rectangle = analysis_state['lin_min_rectangle']
        i_bias_span_bounds = lin_min_rectangle[0]
        convex_hull = _convex_hull_true(df_analysis, 'current_measure_A', 'count_rate_measured_cps', 'within_rectangle')
        axsf[0].axvspan(*i_bias_span_bounds,
                        linewidth=0.3, facecolor='green', edgecolor='black',
                        alpha=0.30, zorder=16)

        if len(convex_hull) >= 3:
            axsf[0].fill(convex_hull[:, 0],
                         convex_hull[:, 1],
                         facecolor='green', edgecolor='black', linewidth=0.5, alpha=0.50, zorder=20)

    # Formatting
    mdata_str = metadata_header_str(analysis_state['metadata'], analysis_state['measurement_id'])
    title = fig.suptitle(mdata_str, fontfamily="monospace", y=0.935)
    title.set_fontsize(title.get_fontsize() * min(1, fig.get_window_extent().width / title.get_window_extent().width))

    # Report max DCR
    if output['max_dcr']:
        max_dcr_value_str = EngFormatter(' CPS', sep='', places=2).format_data(output['max_dcr'])
        max_dcr_str = f'Max DCR: {max_dcr_value_str}'
    else:
        max_dcr_str = ''

    # Report outcome of linearity analysis
    if linearity_found:
        i_bias_span_A_str = EngFormatter("A", places=1).format_data(output['i_bias_span_lin_A'])
        max_cr_in_msmt_lin_str = EngFormatter(' CPS', sep='', places=2).format_data(output['max_cr_in_msmt_lin'])
        lin_str = f'Lin. bias span: {i_bias_span_A_str}; Max lin. CR: {max_cr_in_msmt_lin_str}'
    else:
        lin_str = 'Linearity not found'

    # Assemble
    axsf[0].set_title(f'{lin_str}; {max_dcr_str}', fontsize='medium')

    # Additional formatting
    axsf[0].set_yscale('log')
    axsf[0].axhline(min_cr_for_linearity, label='Min CR for\nlinearity', linestyle='--')
    axsf[0].set_xlabel('current_measure_A', fontfamily='monospace')
    axsf[0].set_ylabel('count_rate_measured_cps', fontfamily='monospace')
    if (
        (df_analysis['count_rate_measured_cps'].min() >= 0.1)
        and (df_analysis['count_rate_measured_cps'].max() <= 150e6)
    ):
        axsf[0].set_ylim([5e-2, 2e8])
    axsf[0].set_yticks([1e-1, 1e0, 1e3, 1e6, 1e8])
    axsf[0].set_yticklabels(["0", "$10^0$", "$10^3$", "$10^6$", "$10^8$"])
    axsf[0].legend(bbox_to_anchor=(1.04, 1), handletextpad=0.1, borderaxespad=0, loc='upper left')
    axsf[0].xaxis.set_major_locator(MaxNLocator(nbins=5))
    axsf[0].text(0.02, 0.98, f'MaskHub v{configs.VERSION}', transform=fig.transFigure,
                 ha='left', va='top', fontfamily='monospace', fontsize=9)

    # Export figure
    plt.close(fig)
    return fig


def _prepare_dataframes(analysis_state):
    df_analysis = analysis_state['df_downloaded'].copy()
    df_analysis['within_thresh'] = False
    df_analysis['within_rectangle'] = False
    df_analysis.loc[df_analysis['count_rate_measured_cps'] == 0.0, 'count_rate_measured_cps'] = 0.1
    df_bright = df_analysis[df_analysis['attenuation_dB'] != 9999.0]
    unique_atten_steps = np.unique(np.diff(np.sort(df_bright['attenuation_dB'].unique())))
    if len(unique_atten_steps) == 1:
        atten_step = unique_atten_steps[0]
    else:
        raise NotImplementedError(f"Measurement has multiple unique attenuation step sizes: {unique_atten_steps}")

    # Save auxillary frames to analysis state
    analysis_state |= {
        'df_analysis': df_analysis,
        'df_bright': df_bright,
        'atten_step': atten_step,
    }


def _find_linearity(analysis_state):

    # Load data from state
    df_analysis = analysis_state['df_analysis']
    df_bright = analysis_state['df_bright']
    atten_step = analysis_state['atten_step']
    min_cr_for_linearity = analysis_state['analysis_parameters']['min_cr_for_linearity']
    slope_tolerance = analysis_state['analysis_parameters']['slope_tolerance']

    # Process
    for _, df_group in df_bright.groupby('voltage_source_V'):

        # key_str = EngFormatter("A", places=1).format_data(key)
        df_group['cr_log10'] = np.log10(df_group['count_rate_measured_cps'].values)

        # Append left-sided slope
        df_group = df_group.sort_values("attenuation_dB", ascending=False)  # Left-sided slopes, descending order
        df_group['cr_log10_diff_left'] = -np.diff(df_group['cr_log10'].values,
                                                  append=np.nan)  # Add minus sign, last left-sided slope is nan
        df_group['cr_log10_diff_left_per_dB'] = df_group['cr_log10_diff_left'] / atten_step

        # Append right-sided slope
        df_group = df_group.sort_values("attenuation_dB", ascending=True)  # Right-sided slopes, ascending order
        # First right-sided slope is nan
        df_group['cr_log10_diff_right'] = np.diff(df_group['cr_log10'].values, append=np.nan)
        df_group['cr_log10_diff_right_per_dB'] = df_group['cr_log10_diff_right'] / atten_step

        # Consider a given point linear if either left or right slope is below threshold
        df_group['within_thresh'] = (
            ((np.abs(df_group['cr_log10_diff_left_per_dB'] - (-1) * 0.1) < slope_tolerance) |
                (np.abs(df_group['cr_log10_diff_right_per_dB'] - (-1) * 0.1) < slope_tolerance))
            & (df_group['count_rate_measured_cps'] >= min_cr_for_linearity)
        )

        # Write to original df, prepare filtered group view
        df_analysis.loc[df_group.index, "within_thresh"] = df_group["within_thresh"].astype(bool)
        df_bright.loc[df_group.index, "within_thresh"] = df_group["within_thresh"].astype(bool)
        df_bright.loc[df_group.index, "cr_log10_diff_left_per_dB"] = df_group["cr_log10_diff_left_per_dB"]
        df_bright.loc[df_group.index, "cr_log10_diff_right_per_dB"] = df_group["cr_log10_diff_right_per_dB"]

    # Compute minimal rectangle
    df_analysis['within_thresh'] = df_analysis['within_thresh'].astype(bool)
    df_bright['within_thresh'] = df_bright['within_thresh'].astype(bool)
    linearity_found = len(df_bright[df_bright['within_thresh']]) > 0
    if linearity_found:
        # Linear points exist
        lin_min_rectangle = _find_minimal_rectangle(df_bright[df_bright['count_rate_measured_cps'] >= 1],
                                                    'current_measure_A', 'attenuation_dB', 'within_thresh')
        if lin_min_rectangle:
            _mark_points_within_rectangle(df_analysis, lin_min_rectangle,
                                          'current_measure_A', 'attenuation_dB', 'count_rate_measured_cps')
        else:
            linearity_found = False
        analysis_state['lin_min_rectangle'] = lin_min_rectangle

    # Save useful quantities to analysis state
    analysis_state['linearity_found'] = linearity_found

    return


def _prepare_output(analysis_state):
    # Load data from analysis state
    df_analysis = analysis_state['df_analysis']
    linearity_found = analysis_state['linearity_found']
    output = analysis_state['output']

    # Choose value if output is not applicable
    na_output = None

    output['linearity_found'] = linearity_found

    # Add outputs
    if linearity_found:
        # Load variables associated with linearity analysis
        lin_min_rectangle = analysis_state['lin_min_rectangle']
        i_bias_span_bounds = lin_min_rectangle[0]
        attenuation_span_bounds = lin_min_rectangle[1]

        output['i_bias_span_lin_A'] = float(np.diff(i_bias_span_bounds)[0])
        output['i_bias_min_lin_A'] = float(np.min(i_bias_span_bounds))
        output['i_bias_max_lin_A'] = float(np.max(i_bias_span_bounds))
        output['attenuation_span_lin_dB'] = float(np.max(attenuation_span_bounds) - np.min(attenuation_span_bounds))
        output['attenuation_min_lin_dB'] = float(np.min(attenuation_span_bounds))
        output['attenuation_max_lin_dB'] = float(np.max(attenuation_span_bounds))

        max_cr_in_msmt_lin = df_analysis[df_analysis['within_rectangle']]['count_rate_measured_cps'].max()
        max_cr_in_msmt_lin = max_cr_in_msmt_lin if max_cr_in_msmt_lin != 0.1 else 0  # Report 0 for 0.1 (No counts)
        output['max_cr_in_msmt_lin'] = float(max_cr_in_msmt_lin)
    else:
        output['i_bias_span_lin_A'] = na_output
        output['i_bias_min_lin_A'] = na_output
        output['i_bias_max_lin_A'] = na_output
        output['attenuation_span_lin_dB'] = na_output
        output['attenuation_min_lin_dB'] = na_output
        output['attenuation_max_lin_dB'] = na_output
        output['max_cr_in_msmt_lin'] = na_output

    # Add max DCR
    df_dark = df_analysis[df_analysis['attenuation_dB'] == 9999.0]
    if len(df_dark) > 0:
        max_dcr = float(df_dark['count_rate_measured_cps'].max())
        max_dcr = max_dcr if max_dcr != 0.1 else 0  # Report 0 for 0.1 (No counts)
    else:
        max_dcr = na_output
    output['max_dcr'] = max_dcr

    # Add max CR per power
    for key, df_group in df_analysis.groupby('attenuation_dB'):
        if np.isclose(key, np.round(key)):
            max_cr = float(df_group['count_rate_measured_cps'].max())
            max_cr_lin = float(df_group[df_group['within_rectangle']]['count_rate_measured_cps'].max())
            max_cr = max_cr if max_cr != 0.1 else 0  # Report 0 for 0.1 (No counts)
            max_cr_lin = max_cr_lin if max_cr_lin != 0.1 else 0  # Report 0 for 0.1 (No counts)
            output[f'max_cr_{int(key)}_dB'] = max_cr if not np.isnan(max_cr) else na_output
            output[f'max_cr_lin_{int(key)}_dB'] = max_cr_lin if not np.isnan(max_cr_lin) else na_output

    return


def snspd_pcr(
        measurement_id,
        slope_tolerance=0.050,
        min_cr_for_linearity=1e3,
        skip_supplementary_figs=False,
) -> AnalysisFunctionOutput:
    """
    Function for analyzing PCR measurements of SNSPDs, focused on characterizing measurements that do not reach count
    rate saturation. The analysis finds linear regime by, grouping by sourced voltage bias, checking if the np.diff of
    log10(cr) as function of attenuation/step_size_in_dB, in either direction, and checks that it is within a treshold
    centered around -0.1. Next, the function finds the largest-area rectangle in current-bias-vs-attenuation space that
    only encloses points with within-tolerance slope, that also have CR > `min_cr_for_linearity`. Points within this
    rectangle are taken as the parameter space of lineariry.

    Note that internally, this function converts count rates of `0` to `0.1`. This is for numerical convenience, as
    the function processes logarithms and slopes, which leads to nan and infinities if `0` is involved. Furthermore,
    with current measurement instruments, the incoming CR data is in integers, which should mitigate the risk of
    confusing `0.1` with raw data. Still, these zeros could possibly be handled in a better way.

    Args:
        measurement_id:                   Measurement ID to be analyzed
        slope_tolerance:                  Require slopes of log10(cr) to be -0.1 ± slope_tolerance to classify as linear
        min_cr_for_linearity:             Minimum count rate to classify as linear regime. Default is 1e3 (1 kHz)
        skip_supplementary_figs:          If True, skips generating supplementary figures

    Returns:
        The Analysis output given the measurement id.
        The :code:`output` fields is specified as follows:
        :code:`output`: ::
            {
                'i_bias_span_lin_A': float                # Span of current bias where linear regime found
                'i_bias_min_lin_A': float                 # Minimum bias current with linear photoresponse
                'i_bias_max_lin_A': float                 # Maximum bias current with linear photoresponse
                'attenuation_span_lin_dB': float,         # Span of attenuation where linear regime found
                'attenuation_min_lin_dB': float,          # Smallest attenuation with linear regime
                'attenuation_max_lin_dB': float,          # Largest attenuation with linear regime
                'max_cr_in_msmt_lin': float,              # Max CR in linear regime at any attenuation
                'max_dcr': float                          # Max dark count rate in measurement (9999.0 dB attenuation)
                'max_cr_*_dB': float,                     # For integer attenuation values, max CR observed
                'max_cr_lin_*_dB': float,                 # For integer attenuation values, max CR observed in linear
                                                          # regime.
            }

    Owner:
        Oscar Erlandsson (oerlandsson@psiquantum.com)
    """

    # Collect specified analysis parameters
    analysis_parameters = {
        'slope_tolerance': slope_tolerance,
        'min_cr_for_linearity': min_cr_for_linearity,
        'skip_supplementary_figs': skip_supplementary_figs,
    }

    # Initialize analysis state
    analysis_state = {
        'measurement_id': measurement_id,
        'analysis_parameters': analysis_parameters,
        'output': {},
        'figs_supp': {}
    }

    # Download data
    _download_data(analysis_state)

    # Prepare auxillary DataFrames to process analysis on
    _prepare_dataframes(analysis_state)

    # Find regions of linearity
    _find_linearity(analysis_state)

    # Prepare outputs
    _prepare_output(analysis_state)

    # Produce main fig
    fig_main = _generate_main_fig(analysis_state)

    # Produce supplementary fig(s)
    if not skip_supplementary_figs:
        analysis_state['figs_supp']['slopes'] = _generate_fig_supp_slopes(analysis_state)

    return AnalysisFunctionOutput(
        output=analysis_state['output'],
        meta={'execution_flags': []},
        summary_plot=matplotlib_fig_to_png(fig_main, layout_engine=None),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state['figs_supp']),
        measurement_id=measurement_id,
    )
