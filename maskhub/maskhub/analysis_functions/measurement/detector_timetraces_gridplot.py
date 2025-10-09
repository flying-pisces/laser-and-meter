import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import EngFormatter
from typing import List, Union
import matplotlib.transforms as transforms
import matplotlib.colors as mcol
import matplotlib.cm as cm

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)

from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)


def _bold_tex_string(text):
    # Since spaces disappear when using inline TeX to make parts
    # of a Matplotlib text bold, this helper function turns each word
    # in the input `text` bold separately, and then joins them
    # with spaces.
    return ' '.join(['$\\bf{%s}$' % part for part in text.split(' ')])


def _generate_grid_trace_fig(measurement_id: int,
                             measurement,
                             df,
                             column_param: str,
                             row_param: str,
                             fig_type: str = 'overview',
                             dg_dims_pos=None,
                             fixed_dims=False,
                             snspd_voltage_range=None):
    """
    Generates a grid displaying several measured time traces.

    Args:
        measurement_id: The MID, needed to include in the standardized figure header.
        measurement: measurement object, for extracting metadata.
        df: The data to be plotted in grid form.
        column_param: Name of the quantity to plot as columns in the grid (typically 'optical_attenuation_dB')
        row_param: Name of the quantity to plot as row in the grid (typically 'voltage_source_V')
        fig_type: Either 'overview' (more data, less information) or 'detailed' (less data, more information)
        dg_dims_pos: Information about the location in the data set of data used for detailed view.
        fixed_dims: If included, fixes the number of rows and columns in grid.
                    If not, this is determined by the contents of `df`
        snspd_voltage_range: If included, fixes the `voltage_snspd_measure_V` color scale accordingly. If not,
                             is uses the min and max `voltage_snspd_measure_V` in `df`.

    Returns:
        A single Matplotlib figure object.

    """

    # Determine figure parameters based on specified type.
    if fig_type == 'overview':
        draw_sidebar = False
        subplots_right_edge = 0.900
    elif fig_type == 'detail':
        draw_sidebar = True
        subplots_right_edge = 0.672

    # Parameters related to plot
    max_number_of_drawn_column_labels = 10
    subplots_left_edge = 0.125
    xpos_sidebar = 0.750  # Shared position for sidebar elements

    # Convenient shorthands
    subplots_center_xpos = np.mean([subplots_left_edge, subplots_right_edge])

    # List the unique values corresponding to each column and row.
    # Sorting not necessary since we have already ensured this in outer processing
    column_values = list(np.sort(df[column_param].unique()))
    row_values = list(np.sort(df[row_param].unique()))

    # Determine the minimum and maximum measured voltage, used to set yaxis limits
    # for all plot windows.
    min_ch1_voltage = df['ch1_voltage'].min()
    max_ch1_voltage = df['ch1_voltage'].max()

    # Determine the minimum and maximum time_s, used to set xaxis limits
    # for all plot windows, including some padding.
    xaxis_padding_fraction = 0.1
    min_time_s_raw = df['time_s'].min()
    max_time_s_raw = df['time_s'].max()
    span_time_s = max_time_s_raw - min_time_s_raw
    max_time_s = max_time_s_raw + 0.5 * xaxis_padding_fraction * span_time_s
    min_time_s = min_time_s_raw - 0.5 * xaxis_padding_fraction * span_time_s

    # Unless supplied as an optional parameter, determine the minimum and maximum
    # `voltage_snspd_measure_V`, used for the color scale of data points.
    if snspd_voltage_range is None:
        min_snspd_voltage = df['voltage_snspd_measure_V'].min()
        max_snspd_voltage = df['voltage_snspd_measure_V'].max()
    else:
        min_snspd_voltage, max_snspd_voltage = snspd_voltage_range

    # Based on the measurement type, determine whether to draw trigger level and channel.
    measurement_type_name = measurement.test_meta['test_run']['measurement_type_name']
    if measurement_type_name == 'DS1 Time Trace Laser Trigger':
        draw_trigger_level = False
        trigger_info_text = 'Triggered on laser'
    else:
        # Assume that all measurement types other than `DS1 Time Trace Laser Trigger` are triggered on detector
        draw_trigger_level = True

    # If applicable, extract trigger level information from metadata
    if draw_trigger_level:
        # Normally, trigger-related metadata is stored in measurement.test_meta['test_conditions']['TestMethod'].
        # However, for at least one `Snspd Time Trace` (MID 9003549), the trigger metadata is instead in
        # measurement.test_meta['test_conditions']['SnspdTimeTrace']. So accomodate this situation.
        # Also the trigger_channel key is not always present, replace with N/A if it's not.

        test_conditions = measurement.test_meta['test_conditions']
        test_method_dict = test_conditions.get("TestMethod", test_conditions.get("SnspdTimeTrace"))

        if test_method_dict:
            trigger_level = test_method_dict["trigger_level"]
            trigger_channel = str(test_method_dict.get("trigger_channel", "N/A"))
            # In some cases (e.g., MID 9779930), the trigger level is a list with a single entry - whereas normally
            # it's just a float (e.g., MID 10208950). For the former case, extract to float.
            if type(trigger_level) is list:
                trigger_level = trigger_level[0]
            trigger_info_text = f'Trigger level\n({1e3 * trigger_level:.0f} mV, Ch. {trigger_channel})'
        else:
            trigger_info_text = "Trigger level\nNot found in metadata"

    # Create custom color map, blue to red, reflecting the SNSPD voltage range
    # Adapted from: https://stackoverflow.com/a/25996834
    cm1 = mcol.LinearSegmentedColormap.from_list("MyCmapName", ["b", "r"])
    cnorm = mcol.Normalize(vmin=min_snspd_voltage, vmax=max_snspd_voltage)
    cpick = cm.ScalarMappable(norm=cnorm, cmap=cm1)
    cpick.set_array([])

    # Determine the grid dimensions based on arguments provided
    if fixed_dims is False:
        grid_xdim, grid_ydim = [len(column_values), len(row_values)]
    else:
        grid_xdim, grid_ydim = fixed_dims

    # Prior to creating plot, update rcParams (will be restored to defaults upon figure closure)
    plt.rcParams['xtick.labelbottom'] = False
    plt.rcParams['ytick.labelleft'] = False

    # Create the plot. Turning off `squeeze` means that `axs` will always be 2D,
    # even if either `num_attenuations` or `num_voltages` is 1. This is useful
    # because then those cases don't need to be distinguished.
    fig, axs = plt.subplots(grid_ydim, grid_xdim,
                            sharex='all', sharey='all',
                            figsize=(6.400, 4.800),
                            squeeze=False)
    axsf = axs.flatten()

    # Remove spacing between subplots
    plt.subplots_adjust(wspace=0, hspace=0)

    # Add margins for figure elements outside of subplots
    fig.subplots_adjust(top=0.840, bottom=0.155, left=subplots_left_edge, right=subplots_right_edge)

    # Compute sequence for plot ordering
    grid_idxs = np.arange(grid_xdim*grid_ydim).reshape(grid_ydim, -1)
    plot_order = grid_idxs[0:len(row_values), 0:len(column_values)].flatten()

    for ax_idx, [_, df_sel] in zip(plot_order, df.groupby([row_param, column_param])):

        # Find mean `average_snspd_voltage` for color scale
        average_snspd_voltage = np.mean(df_sel['voltage_snspd_measure_V'].values)

        # Plot the time trace
        axsf[ax_idx].plot(df_sel['time_s'].values, df_sel['ch1_voltage'].values, '.',
                          markersize=0.5, color=cpick.to_rgba(average_snspd_voltage))

        # Indicate trigger level with a dashed line
        if draw_trigger_level:
            axsf[ax_idx].axhline(trigger_level, color='#B5AC00', linestyle='--', label=trigger_info_text)

        # In the detail view, add a label showing the average measured current for the data in this window
        if fig_type == 'detail':
            average_current = np.mean(df_sel['current_measure_A'].values)
            axsf[ax_idx].text(0.900, 0.925, f'{1e6 * average_current:.1f}',
                              transform=axsf[ax_idx].transAxes,
                              ha='right', va='top', fontsize='small',
                              family='monospace', color='#2B2B2B')

    # Create row labels
    # Use blended coordinate system for correct label positioning.
    for i, ax in enumerate(axs[:, -1][:len(row_values)]):
        trans = transforms.blended_transform_factory(fig.transFigure, ax.transAxes)
        ax.text(subplots_right_edge + 0.008, 0.500, f'{row_values[i]:.0f}', transform=trans,
                ha='left', va='center', family='monospace')

    # Create column labels
    # If there isn't space for individual column labels, draw an evenly sampled
    # selection above the subplots.
    if grid_xdim <= max_number_of_drawn_column_labels:
        # For correct positioning regardless of number of
        # voltages in the data set, use a blended coordinate system with x from the
        # current `ax` and y from the figure.

        for i, ax in enumerate(axs[0, :][:len(column_values)]):
            trans = transforms.blended_transform_factory(ax.transAxes, fig.transFigure)
            ax.text(0.500, 0.8425, f'{column_values[i]:.2f}', transform=trans,
                    ha='center', va='bottom', family='monospace')

    else:
        each_subplot_width = (subplots_right_edge - subplots_left_edge) / grid_xdim
        sparse_column_label_positions = np.linspace(subplots_left_edge + 0.5 * each_subplot_width,
                                                    subplots_right_edge - 0.5 * each_subplot_width,
                                                    max_number_of_drawn_column_labels)

        # Slightly adjust position of first and last labels
        edge_label_padding = 0.0125
        sparse_column_label_positions[0] += edge_label_padding
        sparse_column_label_positions[-1] -= edge_label_padding

        selected_columns_for_labels_idx = np.array([int(i) for i in np.linspace(0,
                                                                                grid_xdim - 1,
                                                                                max_number_of_drawn_column_labels)])

        for i, idx in enumerate(selected_columns_for_labels_idx):
            fig.text(sparse_column_label_positions[i], 0.8425, f'{column_values[idx]:.2f}', ha='center',
                     va='bottom', family='monospace')

    # Handle axes formatting. Since sharex, sharey is set to `all`, use axs[0, 0] to set the formatting.
    axs[0, 0].set_xlim(np.array([min_time_s, max_time_s]))
    axs[0, 0].set_ylim(np.array([min_ch1_voltage, max_ch1_voltage]))

    # xlabel on bottom row, middle column
    axs[-1, grid_xdim // 2].set_xlabel('time_s', fontsize='small')

    # ylabel on leftmost column, middle row
    axs[grid_ydim // 2, 0].set_ylabel('ch1_voltage', fontsize='small')

    # Remove some padding if axis label is on same panel as tick labels
    if grid_ydim <= 2:
        axs[grid_ydim // 2, 0].yaxis.labelpad = -20
    if grid_xdim <= 2:
        axs[-1, 0].xaxis.labelpad = -20

    # Show the tick labels
    axs[-1, 0].tick_params(labelbottom=True)
    axs[-1, 0].tick_params(labelleft=True)

    # Tick labels shown only on bottom left plot. First handle xticks
    axs[-1, 0].set_xticks(np.array([df_sel['time_s'].min(), df_sel['time_s'].max()]))
    axs[-1, 0].tick_params(axis='x', labelrotation=90)
    axs[-1, 0].xaxis.set_major_formatter(EngFormatter("s", places=1))

    # Tick font size
    axs[-1, 0].tick_params(axis='x', which='both', labelsize='small')

    # To prevent label overlap, give them different horizontal alignments
    for label, ha in zip(axs[-1, 0].xaxis.get_majorticklabels(), ['right', 'left']):
        label.set_ha(ha)

    # Handle yticks
    axs[-1, 0].set_yticks([min_ch1_voltage, max_ch1_voltage])
    axs[-1, 0].yaxis.set_major_formatter(EngFormatter("V", places=1))

    # Tick font size
    axs[-1, 0].tick_params(axis='y', which='both', labelsize='small')

    # Prevent clutter by distinct vertical alignments
    for label, va in zip(axs[-1, 0].yaxis.get_majorticklabels(), ['top', 'bottom']):
        label.set_va(va)

    # Draw figure header text
    fig.patches.extend([plt.Rectangle((0.675, 0.885), 0.305, 0.110,
                                      fill=True, edgecolor='black', facecolor='white', zorder=5,
                                      transform=fig.transFigure, figure=fig)])
    if fig_type == 'overview':
        fig.text(0.970, 0.990, _bold_tex_string('Overview grid'), ha='right', va='top', fontsize=8.5, zorder=6)
        fig.text(0.970, 0.950, 'All data are displayed.', ha='right', va='top', fontsize='small', zorder=6)
    elif fig_type == 'detail':
        # Determine index of this detail view
        number_of_detail_views = np.prod(dg_dims_pos[0])
        detail_view_idx = (dg_dims_pos[1][0] + 1) + dg_dims_pos[1][1] * dg_dims_pos[0][0]

        detail_view_header_str = _bold_tex_string(f'Detail grid ({detail_view_idx} of {number_of_detail_views})')
        fig.text(0.970, 0.990, detail_view_header_str, ha='right', va='top', zorder=6, fontsize=8.5)
        if number_of_detail_views == 1:
            fig.text(0.970, 0.950, 'This detail grid\ncontains all data.',
                     ha='right', va='top', fontsize='small', zorder=6)
        else:
            fig.text(0.970, 0.950, 'A subset of data\nis displayed.', ha='right', va='top', fontsize='small', zorder=6)

        # Create a map indicating the location of the current detail view
        # Placing first the gray map rectangle
        dg_map_size = 0.060 * np.array([1, (640/480)])
        dg_map_bottom_left_corner = (0.685, 0.900)
        dg_map_top_edge = dg_map_bottom_left_corner[1] + dg_map_size[1]

        # Placing green indicator rectangle on top of the map
        dg_indicator_size = dg_map_size / np.array(dg_dims_pos[0])
        dg_indicator_bottom_left_corner_x = dg_map_bottom_left_corner[0] + dg_dims_pos[1][0] * dg_indicator_size[0]
        dg_indicator_bottom_left_corner_y = dg_map_top_edge - (1 + dg_dims_pos[1][1]) * dg_indicator_size[1]
        dg_indicator_bottom_left_corner = (dg_indicator_bottom_left_corner_x, dg_indicator_bottom_left_corner_y)

        # Draw both map and indicator.
        fig.patches.extend([plt.Rectangle(dg_map_bottom_left_corner, *dg_map_size,
                                          fill=True, edgecolor='black', facecolor='gray', zorder=7,
                                          transform=fig.transFigure, figure=fig)])

        fig.patches.extend([plt.Rectangle(dg_indicator_bottom_left_corner, *dg_indicator_size,
                                          fill=True, edgecolor='black', facecolor='green', zorder=8,
                                          linewidth=1, transform=fig.transFigure, figure=fig)])

    # Add column header
    fig.text(subplots_center_xpos, 0.885, column_param, ha='center',
             fontfamily='monospace', weight='bold', size='small')

    # Add row header
    fig.text(subplots_right_edge + 0.0405, 0.500, row_param,
             rotation=270, fontfamily='monospace', weight='bold', va='center', size='small')

    if draw_sidebar:
        # Add colorbar to indicate `voltage_snspd_measure_V`
        cbar_ax = fig.add_axes([xpos_sidebar, 0.610, 0.025, 0.200])
        cbar = fig.colorbar(cpick, cax=cbar_ax, format=EngFormatter("V", places=1))
        cbar.set_label(label="voltage_snspd_measure", fontsize='x-small')
        cbar.set_ticks(np.array([min_snspd_voltage, max_snspd_voltage]))
        cbar.ax.tick_params(labelsize='small')

        # Add legend indicating trigger level
        if draw_trigger_level:
            handles, labels = axs[0, 0].get_legend_handles_labels()
            fig.legend(handles, labels, bbox_to_anchor=(xpos_sidebar, 0.550),
                       loc="upper left", frameon=False, prop={'size': 'small'})
        else:
            fig.text(xpos_sidebar, 0.510, trigger_info_text, ha='left', size='small')

        # Determine whether the number of traces per panel is uniform
        # and add this information to figure.
        traces_nums = np.array([len(df_sel['trace_n'].unique())
                                for _, df_sel
                                in df.groupby(['optical_attenuation_dB', 'voltage_source_V'])])

        # Check if the values are uniform and draw information
        if (traces_nums == traces_nums[0]).all():
            traces_label = f'Traces per panel: {traces_nums[0]}'
        else:
            traces_label = 'Traces per panel: Irregular'
        fig.text(xpos_sidebar, 0.435, traces_label, ha='left', size='small')

        # Add text box with information about the graph. Component strings are joined
        # by newlines, the list(filter) logic discards empty strings.
        info_str_currents = 'Numbers in panels are mean\n`current_measure` in $\mu$A, for\nthat panel.'
        info_str_combined = '\n'.join(list(filter(None, [info_str_currents])))
        props = dict(boxstyle='round', facecolor='white')
        fig.text(xpos_sidebar, 0.400, info_str_combined, fontsize='x-small', va='top', ha='left', bbox=props)

    # Add standard header
    metadata = extract_common_metadata(measurement, extended_search=True)
    mdata_str = metadata_header_str(metadata, measurement_id)
    title = fig.suptitle(mdata_str, x=0.02, ha='left', fontfamily="monospace")
    title.set_fontsize('small')

    plt.close()
    plt.rcdefaults()
    return fig


def _generate_all_detail_grids(measurement_id, measurement, df, column_param, row_param):
    """
    Create all detail grid figures for dataset. The parameters `detail_max_columns` and `detail_max_rows`
    specify the max size of each detail grid and several figures will be created accordingly, all returned
    as a flattened list of Matplotlib figure objects.
    """
    detail_max_columns = 8
    detail_max_rows = 10

    detail_grid_xdim = int(np.ceil(len(df.groupby(column_param))/detail_max_columns))
    detail_grid_ydim = int(np.ceil(len(df.groupby(row_param))/detail_max_rows))
    detail_grid = np.empty(shape=(detail_grid_ydim, detail_grid_xdim), dtype=object)

    # Create sorted arrays with row and column values
    sorted_row_param_values = np.sort(list(df.groupby(row_param).groups.keys()))
    sorted_column_param_values = np.sort(list(df.groupby(column_param).groups.keys()))

    # Fix dimensionality of detailed view, for consistency
    fixed_dims = [np.min([detail_max_columns, len(df.groupby(column_param))]),
                  np.min([detail_max_rows, len(df.groupby(row_param))])]

    # Compute measured voltage range
    min_snspd_voltage = df['voltage_snspd_measure_V'].min()
    max_snspd_voltage = df['voltage_snspd_measure_V'].max()
    snspd_voltage_range = [min_snspd_voltage, max_snspd_voltage]

    # Produce the detailed view
    for dgx in range(detail_grid_xdim):
        for dgy in range(detail_grid_ydim):
            # Prepare `detail_grid` information to pass to `_generate_grid_trace_fig`
            dg_dims_pos = [[detail_grid_xdim, detail_grid_ydim], [dgx, dgy]]

            # Determine what column values enter into current view
            vcv_start_idx = dgx*detail_max_columns
            vcv_end_idx = (dgx+1)*detail_max_columns
            view_column_values = sorted_column_param_values[vcv_start_idx:vcv_end_idx]

            # Determine what row values enter into current view
            vrv_start_idx = dgy*detail_max_rows
            vrv_end_idx = (dgy+1)*detail_max_rows
            view_row_values = sorted_row_param_values[vrv_start_idx:vrv_end_idx]

            # Retrieve this data from the dataframe
            df_sel = df.loc[(df[column_param].isin(view_column_values)) & (df[row_param].isin(view_row_values))]
            detail_grid[dgy, dgx] = _generate_grid_trace_fig(measurement_id, measurement, df_sel,
                                                             column_param, row_param, fig_type='detail',
                                                             fixed_dims=fixed_dims, dg_dims_pos=dg_dims_pos,
                                                             snspd_voltage_range=snspd_voltage_range)

    grid_trace_fig_detail_list = detail_grid.flatten()
    return grid_trace_fig_detail_list


def detector_timetraces_gridplot(
    measurement_id: int,
    xy_params: Union[List[str], None] = None,
):
    """
    Create a grid plot visualizing timetraces.

    Args:
        xy_params: Either None or a length-2 list containing the names of measurement quantities to plot as columns
                   and rows in the grid, respectively. By default, xy_params is None, and in this case the analysis
                   function picks voltage bias for the columns and attenuation for the rows, with the exact names
                   depending on the measurement.

    Returns:
        xy_params: The xy_params used by the analysis function. Same as the input unless the input is None.
    """

    measurement = models.Measurement.query.get(measurement_id)
    df = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement, extended_search=True)

    if xy_params is None:
        if "voltage_source_V" in df.columns:
            x_param = "voltage_source_V"
        else:
            raise ValueError("`xy_params` was set to None but `voltage_source_V` was not found in the measurement")
        if "attenuation_dB" in df.columns:
            y_param = "attenuation_dB"
        elif "optical_attenuation_dB":
            y_param = "optical_attenuation_dB"
        else:
            raise ValueError("`xy_params` was set to None but neither `attenuation_dB` nor `optical_attenuation_dB`"
                             " was found in the measurement")
        xy_params = [x_param, y_param]

    # Sort the dataframe based on x and y params
    df.sort_values(by=[x_param, y_param, 'trace_n', 'time_s']).reset_index()

    # Create a grid-style view based on the first two groupby parameters (if there are at least two)
    # Create overview grid figure
    mainfig = _generate_grid_trace_fig(measurement_id, measurement, df, xy_params[0], xy_params[1], fig_type='overview')
    # Create detailed grid figures
    grid_trace_figs_detail = _generate_all_detail_grids(measurement_id, measurement, df, xy_params[0], xy_params[1])
    supp_figs = {}
    for i, detail_fig in enumerate(grid_trace_figs_detail):
        supp_figs[f'grid_trace_fig_detail_{i+1}'] = detail_fig

    # Return output and figures
    return AnalysisFunctionOutput(
        output={'xy_params': xy_params},
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supp_figs, layout_engine=None),
        meta=metadata,
    )
