import numpy as np
import pandas as pd

from matplotlib import pyplot as plt
from matplotlib.ticker import EngFormatter
import textwrap

from maskhub import models
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_dict_to_png_dict
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.core import configs

import matplotlib.transforms as transforms

from lmfit.models import LinearModel
from typing import Optional


def _fit_square_resistance(df):

    # If there is resistance data available for multiple lengths, fit square resistance
    if len(df['nwLength_sq'].unique()) > 1:

        # Load data
        lengths_sq = df['nwLength_sq'].values
        resistances = df['resistance'].values

        # Perform linear fit, and get slope (Rsq) and standard error of slope
        fit = LinearModel().fit(resistances, x=lengths_sq)
        rsq = fit.params['slope'].value
        rsq_SEm = fit.params['slope'].stderr  # Standard error of slope

        # Collect results into a single-row dataframe and return
        df_results = {
            'Rsq_ohms': rsq,
            'Rsq_std': rsq_SEm,
            'Rsq_fit': fit,
        }

    else:
        df_results = {
            'Rsq_ohms': np.nan,
            'Rsq_std': np.nan,
            'Rsq_fit': None,
        }

    return df_results


def _compute_w_el(row, r_sq_Ohm_ref, r_sq_err_Ohm_ref):

    # Load variables
    width_detector = row['width_detector_um']
    r_sq_Ohm = row['r_sq_Ohm']
    r_sq_err_Ohm = row['r_sq_err_Ohm']

    if not np.isnan(r_sq_Ohm_ref):
        # Compute w_el and its error
        w_el = (r_sq_Ohm_ref/r_sq_Ohm) * width_detector
        w_el_std = np.abs(w_el) * np.sqrt((r_sq_err_Ohm_ref/r_sq_Ohm_ref)**2 + (r_sq_err_Ohm/r_sq_Ohm)**2)
        w_el_columns = pd.Series({'w_el_um': w_el, 'w_el_err_um': w_el_std})
    else:
        w_el_columns = pd.Series({'w_el_um': np.nan, 'w_el_err_um': np.nan})

    return w_el_columns


def _get_da2_results(da2_input: pd.DataFrame, width_ref_um: Optional[float] = None):
    # Initialize list to be populated with dicts and iterate over unique widths
    rsq_per_unique_width = []
    for width_detector_um, df in da2_input.groupby('width_detector_um'):

        # Compute Rsq for a given width
        fit_rsq = _fit_square_resistance(df)

        # Summarize results for width in dict and append to list
        rsq_per_unique_width.append({
            'width_detector_um': width_detector_um,
            'Count': len(df),
            'r_sq_Ohm': fit_rsq['Rsq_ohms'],
            'r_sq_err_Ohm': fit_rsq['Rsq_std'],
            'r_sq_fit': fit_rsq['Rsq_fit'],
        })

    # Convert list of dicts to dataframe and return
    df_da2_results = pd.DataFrame(rsq_per_unique_width)

    # Unless manually specified, get the reference width as the largest width with a Rsq calculated (which means there
    # was data available at multiple lengths)
    if width_ref_um is None:
        width_ref_um = df_da2_results.loc[df_da2_results['r_sq_Ohm'].notna(), 'width_detector_um'].max()

    # Get properties at reference width
    ref_r_sq_Ohm = df_da2_results.loc[df_da2_results['width_detector_um'] == width_ref_um, 'r_sq_Ohm'].values[0]
    ref_r_sq_err_Ohm = df_da2_results.loc[df_da2_results['width_detector_um'] == width_ref_um, 'r_sq_err_Ohm'].values[0]
    ref_r_sq_fit = df_da2_results.loc[df_da2_results['width_detector_um'] == width_ref_um, 'r_sq_fit'].values[0]

    # Compute electric widths
    df_da2_results = df_da2_results.join(df_da2_results.apply(_compute_w_el, axis=1,
                                                              args=(ref_r_sq_Ohm, ref_r_sq_err_Ohm)))

    # Make a smaller dict containing only the Rsq properties at the reference width
    r_sq_at_ref_width = {
        'r_sq_Ohm': ref_r_sq_Ohm,
        'r_sq_err_Ohm': ref_r_sq_err_Ohm,
        'r_sq_fit': ref_r_sq_fit,
        'width_ref_um': width_ref_um,
    }

    return df_da2_results, r_sq_at_ref_width


def _analyze(da2_input: pd.DataFrame, width_ref_um: Optional[float] = None):
    """
    Takes in input dataframe containing DA1 data and computes square resistance and electric widths.

    Args:
        da2_input: input dataframe containing da1 data
        width_ref_um: Manually specified reference width

    Returns:
        resistance per square in Ohms,
        the average electric width , i.e the the actual width of the devices  based
            on IV data,  averaged over devices i.e. repeats
        the average electric width for each individual device.
    """

    # Combine `die_x` and `die_y` columns in to a single `die` column
    da2_input["die"] = list(zip(da2_input["die_x"], da2_input["die_y"]))

    # Electric widths
    df_da2_results, r_sq_at_ref_width = _get_da2_results(da2_input, width_ref_um=width_ref_um)

    return df_da2_results, r_sq_at_ref_width


def _get_figure(
    da2_input: pd.DataFrame,
    da2_input_all: pd.DataFrame,
    df_da2_results: pd.DataFrame,
    r_sq_at_ref_width: pd.DataFrame,
    figure_info_str: dict,
    max_resistance_Ohm_str: str,
    non_latest_exists: bool,
    execution_flags: list,
):
    """
    Produce the summary plot
    """

    # Set up subplots
    fig = plt.figure(tight_layout=True, figsize=(12.8, 9.6))
    gs = fig.add_gridspec(6, 2)
    ax1 = fig.add_subplot(gs[0:2, 0])
    ax2 = fig.add_subplot(gs[2:4, 0], sharex=ax1)
    ax3 = fig.add_subplot(gs[4:6, 0], sharex=ax1)
    ax4 = fig.add_subplot(gs[2:, 1])
    axsf = [ax1, ax2, ax3, ax4]

    # Apply grid
    for ax in axsf:
        ax.grid(alpha=0.5)
        ax.set_axisbelow(True)
        ax.tick_params(labelbottom=True)

    # To maintain x-axis consistency, define a new df column containing an x_pos index
    sorted_unique_widths = np.array(sorted(da2_input_all['width_detector_um'].unique()))
    mapping = {val: i for i, val in enumerate(sorted_unique_widths)}
    da2_input['width_detector_xtick_pos'] = da2_input['width_detector_um'].map(mapping)
    da2_input_all['width_detector_xtick_pos'] = da2_input_all['width_detector_um'].map(mapping)
    df_da2_results['width_detector_xtick_pos'] = df_da2_results['width_detector_um'].map(mapping)

    # Associate each device length with a color
    sorted_unique_lengths = np.array(sorted(da2_input['nwLength_sq'].unique()))
    color_by_length = {val: f'C{i}' for i, val in enumerate(sorted_unique_lengths)}

    # Panel 0: Device Yield status
    axsf[0].set_title('Device Yield status by width', fontsize='medium')
    color_map = {'Good': 'green', 'Open / Immeasurably large R': "#D24848", 'Connected but non-linear': "#FB8E2E",
                 f'R > {max_resistance_Ohm_str}': "#E3D320"}
    stack_order = ['Good', f'R > {max_resistance_Ohm_str}', 'Connected but non-linear', 'Open / Immeasurably large R']
    yield_status_counts = da2_input_all.groupby(['width_detector_xtick_pos',
                                                 'yield_status']).size().unstack(fill_value=0)
    ids = yield_status_counts.index.values  # actual ID values
    bottom = np.zeros(len(ids))
    for yield_status in stack_order:
        if yield_status in yield_status_counts.columns:
            axsf[0].bar(ids + 1, yield_status_counts[yield_status],
                        bottom=bottom, label=yield_status, color=color_map[yield_status])
            bottom += yield_status_counts[yield_status]
    max_count_per_width = (
        da2_input_all.groupby(['width_detector_xtick_pos']).size().reset_index(name='count')['count'].max()
    )
    axsf[0].set_ylim(0, 2*max_count_per_width)
    axsf[0].set_ylabel("Count")
    handles, labels = axsf[0].get_legend_handles_labels()
    axsf[0].legend(handles[::-1], labels[::-1])

    if non_latest_exists:
        axsf[0].text(0.050, 0.925, 'Duplicate measurements found in dataset,\nusing only latest per device',
                     ha='left', va='top', fontsize=7.5,
                     bbox=dict(facecolor='none', edgecolor='gray', boxstyle='round,pad=0.6'),
                     transform=axsf[0].transAxes)

    # Panel 1: Resistance at each width
    axsf[1].set_ylabel('$R$')
    axsf[1].yaxis.set_major_formatter(EngFormatter('Ω'))
    for idx, (length_sq, df) in enumerate(da2_input.groupby('nwLength_sq')):
        axsf[1].scatter(df['width_detector_xtick_pos'] + 1, df['resistance'],
                        color=color_by_length[length_sq], s=10**2,
                        edgecolors='black', linewidths=0.5, alpha=0.60,
                        label=f'{length_sq:.0f} squares')

    # Panel 2: Electrical widths
    pos = axsf[2].get_position()
    axsf[2].set_position([pos.x0, pos.y0, pos.width, pos.height * 0.75])
    df_da2_results['w_el_to_nom'] = df_da2_results['w_el_um'].values / df_da2_results['width_detector_um'].values
    axsf[2].set_ylabel('$W_{el}$ / $W_{nominal}$')
    axsf[2].plot(df_da2_results['width_detector_xtick_pos'] + 1,
                 df_da2_results['w_el_to_nom'].values,
                 marker='o', markersize=12, markeredgecolor='k', linestyle="None")

    # Add labels above points
    for i, (x, y, rel, err) in enumerate(zip(df_da2_results["width_detector_xtick_pos"] + 1,
                                             (1e-6)*df_da2_results["w_el_um"],
                                             df_da2_results["w_el_to_nom"].values,
                                             (1e-6)*df_da2_results["w_el_err_um"])):
        if not np.isnan(y):
            y_str = EngFormatter("m", places=0).format_data(y)
            err_str = EngFormatter("m", places=0).format_data(err)
            label_fontsize = 8
            if rel > 0 and rel < 2:
                label_y_pos = rel + 0.2 if rel < 1.8 else rel - 0.2
                axsf[2].text(x, label_y_pos, f"{y_str}\n±{err_str}",
                             ha='center', va='bottom', fontsize=label_fontsize, zorder=2)
            elif rel < 0:
                axsf[2].text(x, 1.1, f"{y_str}\n±{err_str}",
                             ha='center', va='bottom', fontsize=label_fontsize, zorder=2)
                axsf[2].text(x, 0.05, "↓",
                             ha='center', va='bottom', fontweight='bold', fontsize=14,
                             transform=transforms.blended_transform_factory(axsf[2].transData, axsf[2].transAxes),
                             zorder=2)
            elif rel > 2:
                axsf[2].text(x, 1.1, f"{y_str}\n±{err_str}",
                             ha='center', va='bottom', fontsize=label_fontsize, zorder=2)
                axsf[2].text(x, 0.95, "↑",
                             ha='center', va='top', fontweight='bold', fontsize=14,
                             transform=transforms.blended_transform_factory(axsf[2].transData, axsf[2].transAxes),
                             zorder=2)
        else:
            axsf[2].text(x, 0.5, "Insufficient data / yield",
                         ha='center', va='center', rotation=90, fontsize=9,
                         transform=transforms.blended_transform_factory(axsf[2].transData, axsf[2].transAxes),
                         zorder=2)

    # Restrict y-axis to a reasonable range
    axsf[2].set_ylim(0, 2)

    # Indicate unity ratio
    axsf[2].axhline(1, zorder=-1, alpha=0.35, color='k', linestyle='dotted')

    # Panel 3: Rsq fit for reference width
    axsf[3].set_xlabel('Length (squares)')
    axsf[3].set_ylabel('$R$')
    axsf[3].yaxis.set_major_formatter(EngFormatter('Ω'))
    width_ref_str = EngFormatter("m", places=1).format_data(1e-6*r_sq_at_ref_width['width_ref_um'])
    r_sq_ohm_str = EngFormatter("Ω", places=1).format_data(r_sq_at_ref_width['r_sq_Ohm'])
    r_sq_ohm_std_str = EngFormatter("Ω", places=0).format_data(r_sq_at_ref_width['r_sq_err_Ohm'])
    axsf[3].set_title(f'Rsq = {r_sq_ohm_str} (Reference width: {width_ref_str})', fontsize='x-large', fontweight='bold')

    # Plot data for reference width
    data_ref_width = da2_input[da2_input['width_detector_um'] == r_sq_at_ref_width['width_ref_um']]
    for length, df in data_ref_width.groupby('nwLength_sq'):
        axsf[3].scatter(df['nwLength_sq'], df['resistance'], color=color_by_length[length], s=10**2, zorder=2,
                        edgecolors='black', linewidths=0.5, alpha=0.60)

    # Plot Rsq fit for reference width
    fit = r_sq_at_ref_width['r_sq_fit']
    eval_lims = [data_ref_width['nwLength_sq'].min(), data_ref_width['nwLength_sq'].max()]
    eval_range = np.linspace(*eval_lims, 2)
    axsf[3].plot(eval_range, fit.eval(x=eval_range), color='k', zorder=1, linewidth=2,
                 label=f'{width_ref_str} (reference): Rsq = {r_sq_ohm_str} ± {r_sq_ohm_std_str}')

    # Legend Panel 3
    axsf[3].legend(loc='upper left')

    # Text box with info
    fig.text(0.550, 0.950, '\n\n\n'.join(list(figure_info_str.keys())),
             fontfamily="monospace", ha='left', va='top', fontweight='bold', fontsize='large')
    fig.text(0.550, 0.950, '\n' + '\n\n\n'.join(list(figure_info_str.values())),
             fontfamily="monospace", ha='left', va='top', fontsize='large')

    # Detector length legend
    handles, labels = axsf[1].get_legend_handles_labels()
    fig.text(0.960, 0.950, 'Device lengths',
             fontfamily="monospace", size='large', fontweight='bold', ha='right', va='top')
    fig.legend(handles, labels, loc="upper right", bbox_to_anchor=(0.960, 0.935))

    # Top-right flag information
    if len(execution_flags) == 0:
        fig.text(
            0.98, 0.98, "No flags",
            transform=fig.transFigure, ha="right", va="top", fontfamily="monospace", fontsize=9
        )
    else:
        fig.text(
            0.98, 0.98, "* Flagged *",
            transform=fig.transFigure, ha="right", va="top", fontfamily="monospace", fontsize=9,
            color="#9E5D18"
        )

    # General figure formatting
    axsf[1].set_title('Individual device resistances (Showing only devices with Yield status = Good)',
                      fontsize='medium')
    axsf[2].set_title('Electric widths $W_{el}$', fontsize='medium')
    axsf[0].set_xlabel('')
    axsf[1].set_xlabel('')
    axsf[2].set_xlabel('Current carry width (nominal / design)')
    width_ticklabels_formatted = [EngFormatter("m", places=0).format_data(1e-6*x) for x in sorted_unique_widths]
    axsf[2].set_xticks(np.arange(len(sorted_unique_widths)) + 1)
    axsf[0].set_xticklabels(width_ticklabels_formatted, rotation=20, ha='right')
    axsf[1].set_xticklabels(width_ticklabels_formatted, rotation=20, ha='right')
    axsf[2].set_xticklabels(width_ticklabels_formatted, rotation=20, ha='right')
    fig.text(0.02, 0.98, f'MaskHub v{configs.VERSION}', ha='left', va='top', fontfamily='monospace', fontsize=9)
    fig.suptitle('')

    plt.close()
    return fig


def _get_figure_all_rsq(
    da2_input: pd.DataFrame,
    df_da2_results: pd.DataFrame,
    r_sq_at_ref_width: pd.DataFrame,
    metadata: dict,
):
    # Use 4 columns
    num_cols = 4

    # calculate number of rows needed
    num_widths = len(df_da2_results)
    num_rows = int(np.ceil(num_widths/num_cols))

    # Ensure no extreme figure sizes are created
    if num_widths > 100:
        raise ValueError("Too many widths")

    # Set up figure
    fig, axs = plt.subplots(nrows=num_rows, ncols=num_cols, squeeze=False, tight_layout=True,
                            figsize=(12.8, num_rows*3.2), sharex='all')
    axsf = axs.flatten()
    for ax in axsf:
        ax.grid()
        ax.set_axisbelow(True)
        ax.set_xlabel('Length (squares)')
        ax.set_ylabel('$R$')
        ax.yaxis.set_major_formatter(EngFormatter('Ω'))

    # Disable unused panels
    num_excess_panels = num_cols * num_rows - num_widths
    for i in np.arange(num_excess_panels) + 1:
        axsf[-i].set_axis_off()

    # Associate each device length with a color
    sorted_unique_lengths = np.array(sorted(da2_input['nwLength_sq'].unique()))
    color_by_length = {val: f'C{i}' for i, val in enumerate(sorted_unique_lengths)}

    # Try plotting all non-reference fits too
    for i, (width, df_width) in enumerate(da2_input.groupby('width_detector_um')):
        # Indicate width in panel title
        width_str = EngFormatter("m", places=0).format_data(1e-6*width)
        axsf[i].set_title(f'Width: {width_str}', fontsize='medium')
        for length, df in df_width.groupby('nwLength_sq'):
            axsf[i].scatter(df['nwLength_sq'], df['resistance'], color=color_by_length[length], zorder=2,
                            edgecolors='black', linewidths=0.5, alpha=0.60)

    # Fits if performed
    for i, (width, df_width) in enumerate(df_da2_results.groupby('width_detector_um')):
        if not np.isnan(df_width['r_sq_Ohm'].values[0]):

            # Get labels for width
            r_sq_ohm_str = EngFormatter("Ω", places=1).format_data(df_width['r_sq_Ohm'].values[0])
            r_sq_ohm_std_str = EngFormatter("Ω", places=0).format_data(df_width['r_sq_err_Ohm'].values[0])

            # Prepare fit plotting
            fit = df_width['r_sq_fit'].values[0]
            df_width_da1 = da2_input[da2_input['width_detector_um'] == width]
            eval_lims = [df_width_da1['nwLength_sq'].min(), df_width_da1['nwLength_sq'].max()]
            eval_range = np.linspace(*eval_lims, 2)

            # Draw the evaluated fit
            title = axsf[i].get_title()
            axsf[i].set_title(title + f'\n{r_sq_ohm_str} ± {r_sq_ohm_std_str}', fontsize='medium')
            axsf[i].plot(eval_range, fit.eval(x=eval_range), zorder=1, color='k')

    plt.close()
    return fig


def _get_cell_metadata(device_id: str, mask_id: int):
    """
    device dimension metadata
    Args:
        device_id:
        mask_id:

    Returns:
        cell metadata
    """
    cell = (
        models.Cell.query.join(models.Mask)
        .filter(models.Mask.id == mask_id)
        .filter(models.Cell.name == device_id)
        .one()
    )
    return cell.meta


def _get_analysis_dataframe(analysis, function_name):
    """
    From a single analysis object, collect relevant information into a single-row dataframe `df`, to be returned.
    """

    # Start creating `df` by choosing selected keys of interest from the analysis output, namely the resistance and the
    # r_squared (coefficient of determination) associated with the fit yielding the resistance.

    if function_name == 'resistorIV':
        da1_data = {
            "resistance": analysis.output['resistance'],
            "r_squared": analysis.output['r_squared'],
        }
    elif function_name == 'detectors_resistor_iv':
        da1_data = {
            "resistance": analysis.output['resistance_Ohm'],
            "r_squared": analysis.output['resistance_fit_r_squared'],
            'current_measure_ptp_A': analysis.output['current_measure_ptp_A']
        }

    # Next, append the width and length of the device to `da1_data`.
    # This information is available in the device metadata.
    # Use the below lines of code to go from the analysis object to retrieving the device metadata as a dict.
    measurement = models.Measurement.query.get(analysis.measurement_id)
    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    mask_name = measurement.device.cell.mask.name
    device_metadata = _get_cell_metadata(device_id, mask_id)

    # Extract measured temperature
    test_station_metadata = measurement.test_meta['test_station_metadata']
    if 'temperature_user1_k' in test_station_metadata:
        temperature_measure_K = test_station_metadata['temperature_user1_k']
    elif 'temperature_chuck_k' in test_station_metadata:
        temperature_measure_K = test_station_metadata['temperature_chuck_k']
    else:
        temperature_measure_K = np.nan

    # Extract target temperature
    test_run_metadata = measurement.test_meta['test_run']
    if 'temperature_k' in test_run_metadata:
        temperature_target_K = test_run_metadata['temperature_k']
    else:
        temperature_target_K = np.nan

    # Extract teststation name
    test_station_name = measurement.teststation.name

    # Obtain device width. Want to store the width as `width_detector` in units of μm, so apply factor of
    # 1e-3 if metadata has it in nanometer.
    if "current_carry_width" in device_metadata:
        width_detector_um = device_metadata["current_carry_width"]
    elif "current_carry_width_nm" in device_metadata:
        width_detector_um = 1e-3 * device_metadata["current_carry_width_nm"]
    else:
        raise ValueError("Neither 'current_carry_width' nor 'current_carry_width_nm' found in device_metadata")
    da1_data["width_detector_um"] = width_detector_um

    # Look for the length in squares in device metadata. The key used to store this information varies.
    nwLength_sq = next((device_metadata[k] for k in ['nwLength_sq', 'length_sq'] if k in device_metadata), None)
    if nwLength_sq is None:
        if 'length' in device_metadata:
            length_um = device_metadata['length']
            nwLength_sq = length_um / width_detector_um
        else:
            raise ValueError("Neither 'nwLength_sq', 'length_sq' nor 'length' found in device_metadata")
    da1_data["nwLength_sq"] = nwLength_sq

    # Add `pitch` and `parallel_wires` to `da1_data`, if they exist in `device_metadata`.
    # Otherwise, set these values to zero.
    da1_data['pitch'] = device_metadata.get('pitch', 0)
    da1_data['parallel_wires'] = device_metadata.get('parallel_wires', 0)

    # Add other metadata to `df`
    da1_data |= {
        'mask_id': mask_id,
        'mask_name': mask_name,
        'measurement_id': measurement.id,
        'measurement_type_name': measurement.type,
        'device_id': device_id,
        'device_group_id': device_metadata["device_group_id"],
        'temperature_measure_K': temperature_measure_K,
        'temperature_target_K': temperature_target_K,
        'run_id': measurement.run_id,
        'test_station_name': test_station_name
    }

    # Return the single-row `df`
    return pd.DataFrame([da1_data])


def _get_da1_analyses(die_id, dataset_id, function_name):

    analyses = (
        models.Analysis.query.join(
            models.Measurement,
            models.Measurement.id == models.Analysis.measurement_id
        )
        .join(models.measurement_dataset_association,
              models.measurement_dataset_association.c.measurement_id == models.Measurement.id)
        .filter(models.Analysis.is_bad == False)  # noqa
        .filter(models.Analysis.is_latest == True)  # noqa
        .filter(models.Analysis.function_name == function_name)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .filter(models.Measurement.die_id == die_id)
        .all()
    )
    return analyses


def _get_da1_analyses_from_mid_list(mid_list, function_name):

    analyses = (
        models.Analysis.query.join(
            models.Measurement,
            models.Measurement.id == models.Analysis.measurement_id
        )
        .filter(models.Analysis.is_bad == False)  # noqa
        .filter(models.Analysis.is_latest == True)  # noqa
        .filter(models.Analysis.function_name == 'resistorIV')
        .filter(models.Measurement.id.in_(mid_list))
        .all()
    )

    return analyses


def _prepare_fig_info_str(mask_name, wafer_name, die_x, die_y, dataset_id,
                          temperature_analysis_info_str, measurement_ids_manual_list,
                          truncate_at_num_mids=32):

    if measurement_ids_manual_list is None:
        die_str = f'({die_x}, {die_y})'
        figure_info_str = {
            'Mask:': f'{mask_name}',
            'Wafer/Die:': f'{wafer_name} {die_str}',
            'Dataset ID:': f'{dataset_id}',
            'Measured temperature:': temperature_analysis_info_str,
        }
    else:
        # Truncate if necessary
        if len(measurement_ids_manual_list) > truncate_at_num_mids:
            mids_display = measurement_ids_manual_list[:truncate_at_num_mids]
            mids_display_str = ', '.join([str(x) for x in mids_display]) + ' ...'
        else:
            mids_display_str = ', '.join([str(x) for x in measurement_ids_manual_list])
        figure_info_str = {'Measurement IDs:': textwrap.fill(mids_display_str, width=35)}
    return figure_info_str


def _get_da1_data(analyses, function_name):
    """
    Iterates through a list of analysis objects, generating a single-row dataframe for each one, then concatenates them
    into a single aggregate dataframe which is returned.
    """
    df_list = []
    for analysis in analyses:
        df_list.append(_get_analysis_dataframe(analysis, function_name))
    return pd.concat(df_list, axis=0)


def _analyze_temperature_measure(da2_input):

    temperature_measure_arr = da2_input['temperature_measure_K'].values

    if not np.any(np.isnan(temperature_measure_arr)):
        median = np.median(temperature_measure_arr)
        median_str = EngFormatter("K", places=2).format_data(median)
        ptp_str = EngFormatter("K", places=2).format_data(np.ptp(temperature_measure_arr))
        ptp_percentage = 100 * np.ptp(temperature_measure_arr)/np.median(temperature_measure_arr)
        if ptp_percentage >= 5:
            ptp_percentage_str = f'{ptp_percentage:.2f}% of median; Flagged'
            flags = ['LARGE_TEMPERATURE_VARIABILITY']
        elif (ptp_percentage > 1) and (ptp_percentage < 5):
            ptp_percentage_str = f'{ptp_percentage:.2f}% of median; OK'
            flags = []
        else:
            ptp_percentage_str = '<1% of median; OK'
            flags = []
        temperature_info_str = f'Median {median_str}, range {ptp_str}\n(range is {ptp_percentage_str})'
        return {
            'temperature_measure_median_K': float(median),
            'temperature_info_str': temperature_info_str,
            'flags': flags
        }

    else:
        # NaN found in array of measured temperature. This means that for at least one input measurement, the function
        # was unable to find measured temperature in metadata. In this case, do not compute median, return None, and
        # raise a flag.
        flags = ['METADATA_MISSING_(MEASURED_TEMPERATURE)']
        return {
            'temperature_measure_median_K': None,
            'temperature_info_str': 'Metadata missing; Flagged',
            'flags': flags
        }


def _analyze_temperature_target(da2_input):

    temperature_target_arr = da2_input['temperature_target_K'].values

    if not np.isnan(temperature_target_arr).any() and np.allclose(temperature_target_arr, temperature_target_arr[0]):
        # Target temperature was found in all measurement metadata, and is the same for all measurement.
        return {
            'temperature_target_K': float(temperature_target_arr[0]),
            'flags': []
        }
    else:
        # Either metadata was not found, or it is different among measurements. Return None and flag
        return {
            'temperature_target_K': None,
            'flags': ['METADATA_MISSING_OR_DIFFERENT_(TARGET_TEMPERATURE)']
        }


def _get_yield_status(row,
                      i_floor_A,
                      r_squared_min,
                      max_resistance_Ohm,
                      max_resistance_Ohm_str):
    if row['current_measure_ptp_A'] < i_floor_A:
        yield_status = 'Open / Immeasurably large R'
    elif row['r_squared'] < r_squared_min:
        yield_status = 'Connected but non-linear'
    elif row['resistance'] > max_resistance_Ohm:
        yield_status = f'R > {max_resistance_Ohm_str}'
    else:
        yield_status = 'Good'
    return yield_status


def iv_rsq_da2(
        die_id: int,
        dataset_id: int = None,
        function_name: str = "detectors_resistor_iv",
        width_ref_um: Optional[float] = None,
        i_floor_A: float = 100e-9,
        r_squared_min: float = 0.98,
        max_resistance_Ohm: float = 1e6,
        measurement_ids_manual_list: Optional[list] = None,
):
    """
    Compute resistance per square and average electrical width

    This function does the following:
        - the input is da1 analysis of IV data augmented with device metadata. (da2_input)
        - the above data could be at room temp or at cryo.
        - the function then uses _analyze function to obtain
            - R_sq (the resistance per square in Ohms) for a wafer die (using _get_R_sq)
            - R_sq is computed for devices with reference width. Unless the reference width is manually specified with
              argument `width_ref_um`, the largest width with data for multiple lengths is used
            - The electrical width for each width
            - It also plots the the quality of da1 data, Rsq value and the average electric width vs nominal width.
            - A supplemental plot shows the Rsq for each available input width
        - Resistances from DA1 analyses above 10 MΩ will not be used in this DA2 analysis
        - Devices with non-zero `parallel_wires` will not be used in this DA2 analysis

    Note that the function currently assumes voltage-bias measurements.

    Args:
        die_id:                 Die id, specifying what data is to be analyzed
        dataset_id:             Dataset id, specifying what data is to be analyzed
        function_name:          Placeholder argument for allowing another DA1 input function than the default
                                `detectors_resistor_iv`.
        width_ref_um:           This argument can be used to manually specify what width to use for calculating Rsq.
                                If the argument is not provided, the largest width with a length split available will
                                be used.
        i_floor_A:              Yield handling: Measurements with current span below `i_floor_A` are given yield status
                                "Open / Immeasurably large R".
        r_squared_min:          Yield handling: Measurements that pass the `i_floor_A` check, but has resistance fit
                                R^2 below `r_squared_min` are given yield status "Connected but non-linear"
        max_resistance_Ohm:     Yield handling: Lastly, after passing `i_floor_A` and `r_squared_min` tests, resistances
                                above `max_resistance_Ohm` are given status "R > {max_resistance_Ohm}"
        measurement_ids_manual_list:
                        For testing purposes, a list of measurement IDs can be given in this argument, and the DA2
                        analysis will performed on those measurements, ignoring the die_id and dataset_id args.

    Returns:
        The output dict stores the average electric width , i.e the the actual width of the devices based on IV data,
        averaged over devices i.e. repeats, of the same nominal width using _get_wel_single)

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                "r_sq_Ohm": float,          # Square resistance, of devices with reference width
                "r_sq_err_Ohm": float,      # Standard error of fit for square resistance
                "width_ref_um": float,      # The reference width used for r_sq
                "yield_at_width_ref":       # The ratio of number of measurements with yield status "Good" (used for
                                            # fit) at ref. width to the total number of measurements at ref. width.
                                            # For example, a value of 1.0 means that all devices at the reference width
                                            # had yield status "Good", and was used for the `r_sq_Ohm` fit.
                "wafer_id": str,            # Wafer name, output for convenient reference
                "die": list,                # Die list [die_x, die_y], output for convenient reference
                "temperature_measure_median_K": Optional[float],
                                            # Median of measured temperatures, as extracted from measurement metadata.
                                            # If metadata is not found, None.
                "temperature_target_K": Optional[float],
                                            # If target temperature is found in metadata of all input measurements,
                                            # returns that value. If it is not found, or different measurements have
                                            # different target temperatures, return None.
                "test_station_names": List[str],
                                            # List of the names of unique test stations from incoming measurements.
            }

        Analysis meta:

            {
                "measurement_ids": List[int],   # IDs of measurements used in the DA2 analysis
                "analysis_ids": List[int],      # IDs of DA1 analyses used in the DA2 analysis
                "df_da2_wel": dict,             # Table containing R_sq computed for each width, as well as
                                                # electrical widths for each width
                "execution_flags" List[str]     # Analysis flags. See section below for possible flags.
            }

        Possible flags in `meta[execution_flags]`:

            {

                `LARGE_TEMPERATURE_VARIABILITY`,    # The range of measured temperatures is >5% of the median
                `METADATA_MISSING_OR_DIFFERENT_(TARGET_TEMPERATURE)`,
                                                    # The incoming measurements had different values of target
                                                    # temperature, or this metadata was missing from at least one
                                                    # measurement.
                `METADATA_MISSING_(MEASURED_TEMPERATURE)`,
                                                    # For at least one incoming measurement, measured temperature
                                                    # was not found in its metadata.
                `MULTIPLE_STATIONS`,                # The incoming measurements was taken at multiple stations.
                `NON-LATEST_MEASUREMENTS_IN_DATASET`    # Multiple measurements of the same device were found for
                                                        # at least one device (only latest measurement will be used)
            }

    """

    # Collect all the DA1 analysis object that the aggregate analysis will be performed on
    if measurement_ids_manual_list is None:
        analyses = _get_da1_analyses(die_id, dataset_id, function_name)
    else:
        analyses = _get_da1_analyses_from_mid_list(measurement_ids_manual_list, function_name)
        # Use an arbitrary `die_id` if using `measurement_ids_manual_list`
        die_id = models.Measurement.query.get(measurement_ids_manual_list[0]).die.id

    # From all the analysis objects, generate a single dataframe `da2_input`, where all data relevant for this DA2 is
    # collected
    da2_input = _get_da1_data(analyses, function_name)

    # Add some metadata to da2_input
    die = models.Die.query.get(die_id)
    die_x = die.x
    die_y = die.y
    wafer_name = die.wafer.name
    da2_input["die_x"] = die_x
    da2_input["die_y"] = die_y
    da2_input["wafer_id"] = wafer_name

    # For compatability with specific historical tapeout(s), drop rows with finite `parallel_wires`
    da2_input = da2_input[da2_input['parallel_wires'] == 0]

    # Filter to latest measurement per die
    da2_input["measurement_is_latest"] = da2_input.groupby('device_id')['measurement_id'].rank(method="first",
                                                                                               ascending=False) == 1
    if len(da2_input[da2_input["measurement_is_latest"] == False]) > 0:  # noqa (pandas syntax)
        non_latest_exists = True
        flags_non_latest = ["NON-LATEST_MEASUREMENTS_IN_DATASET"]
    else:
        non_latest_exists = False
        flags_non_latest = []
    da2_input = da2_input[da2_input['measurement_is_latest'] == True]  # noqa (pandas syntax)

    # __________ Yield handling   ____________________________________________________________________________________ #

    # Add column yield status
    max_resistance_Ohm_str = EngFormatter("Ω", places=1).format_data(max_resistance_Ohm)
    da2_input['yield_status'] = da2_input.apply(lambda row: _get_yield_status(row,
                                                                              i_floor_A,
                                                                              r_squared_min,
                                                                              max_resistance_Ohm,
                                                                              max_resistance_Ohm_str), axis=1)

    # Only analyze good data
    da2_input_all = da2_input.copy()
    da2_input = da2_input[da2_input['yield_status'] == 'Good']

    # ________________________________________________________________________________________________________________ #

    # Compute R_sq and w_el for all data
    df_da2_results, r_sq_at_ref_width = _analyze(da2_input, width_ref_um=width_ref_um)
    width_ref_um = r_sq_at_ref_width['width_ref_um']
    n_all_ref = da2_input_all[da2_input_all['width_detector_um'] == width_ref_um]
    n_good_ref = da2_input[da2_input['width_detector_um'] == width_ref_um]
    yield_at_width_ref = len(n_good_ref)/len(n_all_ref)

    # Compute measured temperatures
    temperature_measure_analysis = _analyze_temperature_measure(da2_input_all)
    temperature_target_analysis = _analyze_temperature_target(da2_input_all)

    # Evaluate test station metadata
    test_station_name_unique = list(da2_input_all['test_station_name'].unique())
    test_station_flags = ['MULTIPLE_STATIONS'] if (len(test_station_name_unique) > 1) else []

    # Collect flags from different parts of analysis
    flag_lists = [
        temperature_measure_analysis['flags'],
        temperature_target_analysis['flags'],
        test_station_flags,
        flags_non_latest
    ]
    execution_flags = [item for sublist in flag_lists for item in sublist]

    # Produce summary figure for analysis
    figure_info_str = _prepare_fig_info_str(da2_input_all['mask_name'].iloc[0], wafer_name, die_x, die_y, dataset_id,
                                            temperature_measure_analysis['temperature_info_str'],
                                            measurement_ids_manual_list)
    fig = _get_figure(da2_input,
                      da2_input_all,
                      df_da2_results,
                      r_sq_at_ref_width,
                      figure_info_str,
                      max_resistance_Ohm_str,
                      non_latest_exists,
                      execution_flags)
    metadata_for_figure = {'wafer_name': wafer_name, 'die_str': f'({die_x}, {die_y})', 'dataset_id': dataset_id}
    supp_fig = _get_figure_all_rsq(da2_input, df_da2_results, r_sq_at_ref_width, metadata_for_figure)

    # Before returning output, remove excess columns from dicts that are unsuitable for Maskhub
    del r_sq_at_ref_width["r_sq_fit"]
    del df_da2_results["r_sq_fit"]
    del df_da2_results["width_detector_xtick_pos"]

    # Rename columns for clarity
    df_da2_results = df_da2_results.rename(columns={'r_sq_Ohm': 'r_sq_for_width_Ohm',
                                                    'r_sq_err_Ohm': 'r_sq_err_for_width_Ohm'})

    # Convert data types to ensure output is considered valid by Maskhub
    output = {k: (None if isinstance(v, float) and np.isnan(v) else float(v)) for k, v in r_sq_at_ref_width.items()}

    # For user convenience and backward compatability, add some metadata to the output field
    # These fields should be the same for all DA1 input analyses, so retrieve them from iloc 0
    output['wafer_id'] = da2_input_all.iloc[0]['wafer_id']
    output['die'] = [int(da2_input_all.iloc[0]['die_x']), int(da2_input_all.iloc[0]['die_y'])]
    output['temperature_measure_median_K'] = temperature_measure_analysis['temperature_measure_median_K']
    output['temperature_target_K'] = temperature_target_analysis['temperature_target_K']
    output['test_station_names'] = test_station_name_unique
    output['yield_at_width_ref'] = yield_at_width_ref

    return AnalysisFunctionOutput(
        output=output,
        meta={
            "measurement_ids": [analysis.measurement_id for analysis in analyses],
            "analysis_ids": [analysis.id for analysis in analyses],
            "df_da2_wel": df_da2_results.replace(np.nan, None).to_dict("list"),
            "execution_flags": execution_flags,
        },
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots=matplotlib_fig_dict_to_png_dict({'all_rsq': supp_fig}),
        die_id=die_id,
    )
