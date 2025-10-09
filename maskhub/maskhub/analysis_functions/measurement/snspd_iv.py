import numpy as np
import matplotlib.pyplot as plt
from functools import partial
from matplotlib.ticker import EngFormatter
from lmfit.models import LinearModel
import datetime

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub import models
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    metadata_header_str,
    extract_common_metadata,
)

from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)
from maskhub.core import configs

from maskhub.analysis_functions.utils.snspd_iv import flags
from maskhub.analysis_functions.utils.snspd_iv.hysteresis import analyze_and_plot_hysteresis

shades_of_blue = ['#1f77b4', '#29C6CF', '#70BBFF', '#465ACC', '#17C2FF']

ANALYSIS_CONFIG = {
    'version': 'v0.2.1',
}


def _midpoints(array):
    return (array[1:] + array[:-1]) / 2


def _round_to_power_of_10(x, mode='round'):
    log10_x = np.log10(x)
    if mode == 'floor':
        return 10 ** np.floor(log10_x)
    elif mode == 'ceil':
        return 10 ** np.ceil(log10_x)
    elif mode == 'round':
        return 10 ** np.round(log10_x)
    else:
        raise ValueError("Invalid mode. Use 'round', 'floor', or 'ceil'.")


def _analysis_has_flag(analysis_state, flags):
    return set(analysis_state['flags']) & set(flags)


def _download_data(analysis_state):
    analysis_state['measurement'] = models.Measurement.query.get(analysis_state['measurement_id'])
    analysis_state['df_downloaded'] = measurement_to_dataframe(analysis_state['measurement'])
    analysis_state['metadata'] = extract_common_metadata(analysis_state['measurement'], extended_search=True)

    return


def _validate_setpoints(analysis_state):

    # Load variables from input
    df = analysis_state['df_downloaded']

    if df['voltage_source_V'].iloc[0] == 0:
        if (df["voltage_source_V"] >= 0).all():
            analysis_state['sweep_type'] = 'single_sided_positive'
            _validate_setpoints_single_sided(analysis_state, side='positive')
        elif (df["voltage_source_V"] <= 0).all():
            analysis_state['sweep_type'] = 'single_sided_negative'
            _validate_setpoints_single_sided(analysis_state, side='negative')
        else:
            analysis_state['flags'].append('INVALID_SETPOINTS')
            analysis_state['flag_messages']['INVALID_SETPOINTS'] = 'Source voltages start at 0 V but have mixed signs'
    else:
        analysis_state['sweep_type'] = 'double_sided'
        _validate_setpoints_double_sided(analysis_state)


def _validate_setpoints_single_sided(analysis_state, side):

    # Load variables from input
    df = analysis_state['df_downloaded']

    if side == 'positive':
        expected_max_point_idx = int((len(df) - 1) / 2)
        actual_max_idx = df["voltage_source_V"].idxmax()
        if expected_max_point_idx != actual_max_idx:
            analysis_state['flags'].append('INVALID_SETPOINTS')
            analysis_state['flag_messages']['INVALID_SETPOINTS'] = ('Source voltages are all positive, but max value'
                                                                    'does not occur halfway through setpoints')
        else:

            # Perform voltage offset subtraction
            offset = np.mean([df['voltage_snspd_measure_V'].values[0], df['voltage_snspd_measure_V'].values[-1]])
            df['voltage_snspd_measure_V'] -= offset

            # Add information text about offset subtraction
            formatted_voltage_offset = EngFormatter("V", places=1).format_data(offset)
            offset_str = f'Subtracted voltage offset: {formatted_voltage_offset}'
            analysis_state['info_text'].append(offset_str)

            # Split up measurement dataframe
            df_az1 = df.iloc[:actual_max_idx].copy()
            df_tz2 = df.iloc[actual_max_idx+1:].copy()

            analysis_state |= {'df_az1': df_az1, 'df_tz2': df_tz2}

    elif side == 'negative':
        raise NotImplementedError

    else:
        raise ValueError("`side` must be specified as either `positive` or `negative`")


def _validate_setpoints_double_sided(analysis_state, invert_third_quadrant=True):
    """
    Before proceeding with analysis, run a series of checks to ensure setpoints conform to
    a standard format.
    """

    # Unpack input
    df = analysis_state['df_downloaded']
    vs_all = df['voltage_source_V'].values

    # Confirm `df` is not empty
    if len(vs_all) == 0:
        analysis_state['flags'].append('INVALID_SETPOINTS')
        analysis_state['flag_messages']['INVALID_SETPOINTS'] = 'Expected non-zero length dataframe'
        return

    # Confirm that measurements contains both positive and negative source voltages
    if np.min(vs_all) != -np.max(vs_all):
        analysis_state['flags'].append('INVALID_SETPOINTS')
        analysis_state['flag_messages']['INVALID_SETPOINTS'] = 'Source voltages are not symmetric around 0 V'
        return

    # In the expected data format, the vsource setpoint array is typically ramped up to a max value,
    # then swept back down. The max value is not repeated. Therefore, the sepoints array is expected to have odd length.
    if len(vs_all) % 2 == 0:
        analysis_state['flags'].append('INVALID_SETPOINTS')
        analysis_state['flag_messages']['INVALID_SETPOINTS'] = 'Expected odd number of `voltage_source_V` setpoints'
        return

    # Split the data set up between first and second part
    cutoff = len(vs_all)//2

    # Voltage offset subtraction
    offset_point1_idx = cutoff//2
    offset_point2_idx = (cutoff//2) + 1
    offset = np.mean([df['voltage_snspd_measure_V'].values[offset_point1_idx],
                      df['voltage_snspd_measure_V'].values[offset_point2_idx]])
    df['voltage_snspd_measure_V'] -= offset

    # Add information text about offset subtraction
    formatted_voltage_offset = EngFormatter("V", places=1).format_data(offset)
    offset_str = f'Subtracted voltage offset: {formatted_voltage_offset}'
    analysis_state['info_text'].append(offset_str)

    # Split up vsource array and confirm that the setpoints are equal
    vs_all_first = vs_all[:cutoff]
    vs_all_second = vs_all[cutoff + 1:]
    if not np.array_equal(vs_all_first, vs_all_second[::-1]):
        analysis_state['flags'].append('INVALID_SETPOINTS')
        analysis_state['flag_messages']['INVALID_SETPOINTS'] = ('Voltage source setpoints asymmetric between '
                                                                'ramp up and down')
        return

    # Split up array between first and second.
    # The way this is currently done means that the dfx frames will have opposite parity to
    # the `cutoff` integer.
    df_first = df.iloc[1:cutoff].copy()
    df_second = df.iloc[cutoff+1:-1].copy()

    if len(df_first) != len(df_second):
        analysis_state['flags'].append('INVALID_SETPOINTS')
        analysis_state['flag_messages']['INVALID_SETPOINTS'] = 'Number of data points unequal between ramp up and down'
        return

    # For both parts, split up further into TZ and AZ branches (toward zero, away from zero)
    tz_az_cutoff = cutoff//2
    returned_frames = []
    for df_part in [df_first, df_second]:
        if cutoff % 2 == 1:
            tz_part = df_part.iloc[:tz_az_cutoff].copy()
        else:
            tz_part = df_part.iloc[:tz_az_cutoff-1].copy()  # Drop middle point if present
        az_part = df_part.iloc[tz_az_cutoff:].copy()
        tz_part = tz_part.reset_index(drop=True)
        az_part = az_part.reset_index(drop=True)
        returned_frames += [tz_part, az_part]

    # Collect dataframes
    df_tz1, df_az1, df_tz2, df_az2 = returned_frames

    # If enabled, re-cast third quadrant data (TZ1 and AZ2) IV signs of positive bias
    if invert_third_quadrant:
        for df in [df_tz1, df_az2]:
            df *= -1

    # Add resulting dfs to analysis state
    analysis_state |= {
        'df_tz1': df_tz1,
        'df_az1': df_az1,
        'df_tz2': df_tz2,
        'df_az2': df_az2,
    }

    return


def _append_quantities(analysis_state, hide_resistance_below_imeasure_A=1e-6):
    # For a list of dataframes with IV data, this function appends columns corresponding to resistance (`R`)
    # and power.

    if analysis_state['sweep_type'] == 'double_sided':
        list_of_dfs = [analysis_state[df] for df in ['df_tz1', 'df_az1', 'df_tz2', 'df_az2']]
    elif analysis_state['sweep_type'] == 'single_sided_positive':
        list_of_dfs = [analysis_state[df] for df in ['df_az1', 'df_tz2']]

    for df in list_of_dfs:
        # Compute power, P = I*V
        p = df['voltage_snspd_measure_V'].values * df['current_measure_A'].values
        df['power_W'] = p

        # Compute resistance, R = V/I
        # Small values are hidden with NaNs to avoid distorting the plots
        r = df['voltage_snspd_measure_V'].values / df['current_measure_A'].values
        imeasure = df['current_measure_A']
        below_thresh_idxs_tz = np.where(np.abs(imeasure) < hide_resistance_below_imeasure_A)[0]
        r[below_thresh_idxs_tz] = np.nan
        df['resistance_Ohm'] = r

    return


def _breakpoints_by_iv_distance(df, i_scale_factor=1e4, thresh_percentile=0.95):
    """
    Adapted from `split_at_jumps` from `pnrd_iv`.
    Splits IV data based on size of jump between adjacent points at given percentile.
    The current array is divided by 1e-4 to help equalize the contribitions from I and V.
    """

    # Load arrays
    imeasure = df['current_measure_A'].values
    vmeasure = df['voltage_snspd_measure_V'].values

    if len(df) < 1:
        return np.array([]), None
    elif len(df) == 1:
        return np.array([True]), None

    imeasure_scaled = i_scale_factor * imeasure
    iv = np.array([imeasure_scaled, vmeasure]).T
    d = np.linalg.norm(iv[1:] - iv[:-1], axis=1)
    thresh = 2 * np.quantile(d, thresh_percentile) - np.quantile(d, 1 - thresh_percentile)
    breakpoints = np.argwhere(d > thresh).flatten() + 1

    return breakpoints


def _breakpoints_by_nonmono(df, close_plots=True):

    # Learn ramp direction from diff between first two points of vsource
    ramp_direction = int(np.sign(np.diff(df['voltage_source_V'].values[0:2])[0]))

    # Load arrays
    vsource = df['voltage_source_V'].values
    vmeasure = df['voltage_snspd_measure_V'].values
    imeasure = df['current_measure_A'].values

    # Set up figure
    fig, axs = plt.subplots(1, 2, squeeze=False, figsize=(10, 4.8), tight_layout=True)
    axsf = axs.flatten()
    [ax.grid(which='both') for ax in axsf]

    # Start by plotting vmeasure against icurrent
    axsf[0].plot(imeasure, vmeasure, '.', markersize=5)

    # Compute and plot diff of current
    imeasure_diff = np.diff(imeasure)
    axsf[1].plot(_midpoints(vsource), imeasure_diff, '.')

    # Find points arrived at nonmonotonically
    if ramp_direction == 1:
        triggered_points = np.where(imeasure_diff < 0)[0]
    else:
        triggered_points = np.where(imeasure_diff > 0)[0]

    # In the diff panel, add a horizontal line
    axsf[1].axhline(0, color='k', linewidth=2)

    # Encircle triggered points in diff panel
    axsf[1].plot(_midpoints(vsource)[triggered_points], imeasure_diff[triggered_points],
                 'o', color='green', alpha=0.5, markersize=10)

    # Encircle triggered points in raw data panel
    breakpoints = triggered_points + 1
    for idx in breakpoints:
        axsf[0].plot(imeasure[idx], vmeasure[idx], 'o', color='green', markersize=10, alpha=0.5)

    # Plot formatting
    axsf[1].set_xlabel('voltage_source_V', fontfamily='monospace')
    axsf[1].set_ylabel('np.diff(current_measure_A)', fontfamily='monospace')
    axsf[0].set_xlabel('current_measure_A', fontfamily='monospace')
    axsf[0].set_ylabel('voltage_snspd_measure_V', fontfamily='monospace')

    axsf[0].xaxis.set_major_formatter(EngFormatter('A'))
    axsf[0].yaxis.set_major_formatter(EngFormatter('V'))
    axsf[1].xaxis.set_major_formatter(EngFormatter('V'))
    axsf[1].yaxis.set_major_formatter(EngFormatter('A'))

    if close_plots:
        plt.close()

    breakpoints = [int(x) for x in breakpoints]
    return breakpoints, fig


def _masks_from_breakpoints(breakpoints, source_length):
    """
    Takes an array of length L containing indices of the first index of each intended cluster,
    and produces a list of masks accordingly. The masks are to be used with an array also of length L.
    """

    if len(breakpoints) == 0:
        masks = [[True] * source_length]
    else:
        masks = []
        idxs_splits = np.split(np.arange(source_length), breakpoints)
        for idxs in idxs_splits:
            mask = np.zeros(source_length, dtype=bool)
            mask[idxs] = True
            masks.append(mask)

    return masks


def _endpoints_and_delta_r_from_masks(resistances, currents, masks):

    # If there is only one mask, it means no clusters were found, and this function should return empty arrays
    if len(masks) == 1:
        endpoints = np.array([])
        delta_r = np.array([])
        return endpoints, delta_r

    elif len(masks) > 1:

        # Current endpoints
        masks_arr = np.array(masks)
        last_indices = masks_arr.shape[1] - 1 - masks_arr[:, ::-1].argmax(axis=1)
        endpoints = currents[last_indices][:-1]

        # ΔR
        start_indices = [np.where(mask)[0][0] for mask in masks]
        end_indices = [np.where(mask)[0][-1] for mask in masks]
        delta_r = resistances[start_indices[1:]] - resistances[end_indices[:-1]]

        return endpoints, delta_r


def _setup_summary_fig(analysis_state):

    # Set up figure
    fig, axs = plt.subplots(6, 4, squeeze=False, constrained_layout=True,
                            figsize=(23.4, 17),
                            height_ratios=[1.5, 2, 3, 2, 1, 1],
                            width_ratios=[2, 1, 2, 1],
                            )
    axsf = axs.flatten()
    [ax.grid(zorder=0) for ax in axsf]
    fig.patch.set_linewidth(1)
    fig.patch.set_edgecolor('black')

    # Only some subplots are used, turn off others
    for ax in axs[0, :]:
        ax.set_axis_off()
    for ax in axs[:, 1]:
        ax.set_axis_off()
    for ax in axs[:, 3]:
        ax.set_axis_off()
    axs[2, 1].set_axis_on()
    axs[2, 3].set_axis_on()
    axs[3, 1].set_axis_on()
    axs[3, 3].set_axis_on()

    # Suppress redunant labels
    axs[2, 2].set_xlabel('')
    axs[2, 2].tick_params(labelbottom=False)
    axs[3, 2].tick_params(labelbottom=False)
    axs[4, 2].tick_params(labelbottom=False)

    # Titles
    axs[1, 0].set_title('Positive bias')
    axs[1, 2].set_title('Negative bias')

    # Manually share x-axes where applicable
    for ax in axs[3:, 0]:
        ax.sharex(axs[2, 0])
    for ax in axs[3:, 2]:
        ax.sharex(axs[2, 2])

    # Standard header
    fig.text(0.980, 0.990, metadata_header_str(analysis_state['metadata'], analysis_state['measurement_id']),
             fontfamily="monospace", ha='right', va='top', size='small',
             bbox=dict(boxstyle="square", ec='black', fc='white'))

    # Additional metadata box
    fig.text(0.800, 0.990, _additional_metadata_str(analysis_state),
             fontfamily="monospace", ha='right', va='top', size='small',
             bbox=dict(boxstyle="square", ec='black', fc='white'))

    return fig, axs


def _analyze_quadrant(df_az, df_tz,
                      main_latch_delta_r_thresh_Ohm=100,
                      i_hs_noise_source_below_A=5e-6,
                      i_hs_num_stds=2,
                      ):
    """
    Performs IV analysis of a single quadrant, including clustering and determining main FOMs.
    """

    # Load arrays
    imeasure_az = df_az['current_measure_A'].values
    vmeasure_az = df_az['voltage_snspd_measure_V'].values
    r_az = df_az['resistance_Ohm'].values
    imeasure_tz = df_tz['current_measure_A'].values
    vmeasure_tz = df_tz['voltage_snspd_measure_V'].values
    r_tz = df_tz['resistance_Ohm'].values

    # __________ Cluster AZ/Latch branch   ___________________________________________________________________________ #

    # Initial clustering: AZ/Latch branch
    bpts_iv_distance = _breakpoints_by_iv_distance(df_az)
    bpts_nonmono, _ = _breakpoints_by_nonmono(df_az)
    bpts_both = sorted(list(set.union(set(bpts_nonmono), set(bpts_iv_distance))))

    # Temp change
    # masks_az_initial = _masks_from_breakpoints(bpts_both, len(df_az))
    masks_az_initial = _masks_from_breakpoints(bpts_iv_distance, len(df_az))

    # Search for further clustering within the first AZ clustering, using a finer search
    mask_az_first = masks_az_initial[0]
    df_first_az_cluster = df_az.iloc[mask_az_first]
    vmeasure_first_az_cluster = df_first_az_cluster['voltage_snspd_measure_V'].values
    imeasure_first_az_cluster = df_first_az_cluster['current_measure_A'].values
    i_scale_factor_fine = np.ptp(vmeasure_first_az_cluster)/np.ptp(imeasure_first_az_cluster)
    breakpoints = _breakpoints_by_iv_distance(df_first_az_cluster,
                                              i_scale_factor=i_scale_factor_fine,
                                              thresh_percentile=0.95)
    sub_masks = _masks_from_breakpoints(breakpoints, len(df_first_az_cluster))

    # False-pad the pre-latch submasks for compatability with dataframe arrays
    post_latch_npts = len(df_az) - len(sub_masks[0])
    sub_masks = [np.concatenate([mask, np.zeros(post_latch_npts, dtype=bool)]) for mask in sub_masks]
    clusters_from_fine_search = len(sub_masks)  # For tracking, will be >=1
    masks_az_all = sub_masks + masks_az_initial[1:]

    # __________ Cluster TZ/Hotspot branch   _________________________________________________________________________ #

    bpts_iv_distance = _breakpoints_by_iv_distance(df_tz)
    bpts_nonmono, _ = _breakpoints_by_nonmono(df_tz)
    bpts_both = sorted(list(set.union(set(bpts_iv_distance), set(bpts_nonmono))))
    masks_tz = _masks_from_breakpoints(bpts_both, len(df_tz))

    # __________ Compute auxillary quantities   ______________________________________________________________________ #

    endpoints_az, delta_r_az = _endpoints_and_delta_r_from_masks(r_az, imeasure_az, masks_az_all)
    endpoints_tz, delta_r_tz = _endpoints_and_delta_r_from_masks(r_tz, imeasure_tz, masks_tz)
    # __________ Determine Main latch   ______________________________________________________________________________ #

    # Here, `main_latch_mask_idx` will describe the index of the mask immediately following the latch designated as main
    # latch event.

    # Ignore the first mask
    # Start by setting main_latch_mask_id to np.nan, will get overwritten if delta_r condition is passed
    main_latch_mask_idx = np.nan
    for i in range(1, len(masks_az_all)):
        if np.any(r_az[masks_az_all[i]] > main_latch_delta_r_thresh_Ohm):
            main_latch_mask_idx = i
            break

    # If main latch was not found, skip rest of analysis
    if np.isnan(main_latch_mask_idx) or len(vmeasure_az[masks_az_all[0]]) < 2:
        output_dict = {
            'masks_az': masks_az_all,
            'masks_tz': masks_tz,
            'delta_r_az': delta_r_az,
            'delta_r_tz': delta_r_tz,
            'delta_R_mainlatch': np.nan,
            'endpoints_az': endpoints_az,
            'endpoints_tz': endpoints_tz,
            'clusters_from_fine_search': clusters_from_fine_search,
            'main_latch_mask_idx': main_latch_mask_idx,
            'ihs_thresh_idx': np.nan,
            'rline_fit_output': np.nan,
            'i_latch_main': np.nan,
            'ihs_thresh': np.nan,
            'iopmain_thresh': np.nan,
        }
        return output_dict

    # Compute resulting main latch current
    i_latch_main = imeasure_az[masks_az_all[main_latch_mask_idx - 1]][-1]

    # __________ Compute ΔR values   _________________________________________________________________________________ #

    # Get the main latch ΔR specifically
    if not np.isnan(main_latch_mask_idx):
        delta_R_mainlatch = delta_r_az[main_latch_mask_idx - 1]

    # __________ Fit line resistance   _______________________________________________________________________________ #

    # Perform linear fit
    fit = LinearModel().fit(vmeasure_az[masks_az_all[0]],
                            x=imeasure_az[masks_az_all[0]])

    # Collect fit results for output
    rline_fit_output = [fit.params['slope'].value,
                        fit.params['intercept'].value,
                        fit.rsquared,
                        fit]

    # __________ Compute i_hs_threshold  _____________________________________________________________________________ #

    # Find ihs based on threshold, using the Rline fit
    slope, intercept, _, _ = rline_fit_output
    vmeasure_tz_bg_subtracted = vmeasure_tz - (intercept + slope * imeasure_tz)

    # Subtract noise
    vmeasure_tz_low_currents = vmeasure_tz[imeasure_tz < i_hs_noise_source_below_A]
    if len(vmeasure_tz_low_currents) > 1:
        variation_to_subtract = i_hs_num_stds * np.std(vmeasure_tz_low_currents)
    else:
        # If there's less than two data points, use the standard deviation of the two last points
        variation_to_subtract = i_hs_num_stds * np.std(vmeasure_tz[-10:])
    vmeasure_tz_bg_subtracted -= variation_to_subtract

    # Find and plot Ihs_thresh
    imeasure_tz_below_thresh = np.where(vmeasure_tz_bg_subtracted < 0)[0]
    if len(imeasure_tz_below_thresh) > 0:
        ihs_thresh_idx = np.min(imeasure_tz_below_thresh)
        ihs_thresh = imeasure_tz[ihs_thresh_idx]
    else:
        ihs_thresh_idx = np.nan
        ihs_thresh = np.nan

    # __________ Compute iopmain_thresh  _____________________________________________________________________________ #

    iopmain_thresh = i_latch_main - ihs_thresh

    # __________ Return results   ____________________________________________________________________________________ #

    output_dict = {
        'masks_az': masks_az_all,
        'masks_tz': masks_tz,
        'delta_r_az': delta_r_az,
        'delta_r_tz': delta_r_tz,
        'delta_R_mainlatch': delta_R_mainlatch,
        'endpoints_az': endpoints_az,
        'endpoints_tz': endpoints_tz,
        'clusters_from_fine_search': clusters_from_fine_search,
        'main_latch_mask_idx': main_latch_mask_idx,
        'ihs_thresh_idx': ihs_thresh_idx,
        'rline_fit_output': rline_fit_output,
        'i_latch_main': i_latch_main,
        'ihs_thresh': ihs_thresh,
        'iopmain_thresh': iopmain_thresh,
    }

    return output_dict


def _plot_p_ax(ax, df_az, df_tz, analysis_state, bias_label):

    # Options
    top_row_markerlinewidth = 0.25

    # Process inputs
    masks_az = analysis_state[bias_label]['masks_az']
    masks_tz = analysis_state[bias_label]['masks_tz']
    clusters_from_fine_search = analysis_state[bias_label]['clusters_from_fine_search']

    # Load arrays
    p_tz = df_tz['power_W'].values
    r_tz = df_tz['resistance_Ohm'].values
    p_az = df_az['power_W'].values
    r_az = df_az['resistance_Ohm'].values

    # Plot Latch/AZ clusters from fine search
    for i, mask in enumerate(masks_az[:clusters_from_fine_search]):
        ax.scatter(p_az[mask], r_az[mask],
                   s=18**2, marker='.', edgecolor='k', linestyle=(0, (5, 1)),
                   linewidth=top_row_markerlinewidth,
                   color=shades_of_blue[i % len(shades_of_blue)], zorder=2)

    # Plot Latch/AZ clusters from coarse search
    az_color_offset = 0 if clusters_from_fine_search == 0 else 1
    for i, mask in enumerate(masks_az[clusters_from_fine_search:]):
        ax.scatter(p_az[mask], r_az[mask],
                   s=18**2, marker='.', edgecolor='k', linestyle='solid',
                   linewidth=top_row_markerlinewidth,
                   color=f'C{i + az_color_offset}', zorder=2)

    # Plot Hotspot/TZ branch clusters
    for i, mask in enumerate(masks_tz):
        ax.scatter(p_tz[mask], r_tz[mask], s=14**2, marker='^',
                   linestyle='solid', edgecolor='k', linewidth=top_row_markerlinewidth)

    # Plot formatting
    ax.set_ylabel('$R$')
    ax.yaxis.set_major_formatter(EngFormatter('Ω'))
    ax.set_xlabel('$P$')
    ax.xaxis.set_major_formatter(EngFormatter('W'))

    return


def _plot_iv_ax(ax, df_az, df_tz, analysis_state, bias_label):

    # Process inputs
    masks_az = analysis_state[bias_label]['masks_az']
    masks_tz = analysis_state[bias_label]['masks_tz']
    clusters_from_fine_search = analysis_state[bias_label]['clusters_from_fine_search']

    # Load arrays from dataframe
    vmeasure_tz = df_tz['voltage_snspd_measure_V'].values
    imeasure_tz = df_tz['current_measure_A'].values
    vmeasure_az = df_az['voltage_snspd_measure_V'].values
    imeasure_az = df_az['current_measure_A'].values

    # Graphics settings
    marker_linewidth = 0.25

    # Plot Latch/AZ clusters from fine search
    for i, mask in enumerate(masks_az[:clusters_from_fine_search]):
        ax.scatter(imeasure_az[mask], vmeasure_az[mask],
                   s=18**2, marker='.', edgecolor='k', linestyle=(0, (5, 1)),
                   linewidth=marker_linewidth,
                   color=shades_of_blue[i % len(shades_of_blue)], zorder=2)

    # Plot Latch/AZ clusters from coarse search
    az_color_offset = 0 if clusters_from_fine_search == 0 else 1
    for i, mask in enumerate(masks_az[clusters_from_fine_search:]):
        ax.scatter(imeasure_az[mask], vmeasure_az[mask],
                   s=18**2, marker='.', edgecolor='k', linestyle='solid',
                   linewidth=marker_linewidth,
                   color=f'C{i + az_color_offset}', zorder=2)

    # Plot a guideline connecting all Latch/AZ branch data points
    ax.plot(imeasure_az, vmeasure_az, 'darkgray', linewidth=3, zorder=6, linestyle=(0, (1, 1)))

    # Plot Hotspot/TZ branch clusters
    for mask in masks_tz:
        ax.scatter(imeasure_tz[mask], vmeasure_tz[mask], s=14**2, marker='^',
                   linestyle='solid', edgecolor='k', linewidth=marker_linewidth)

    # Plot a guideline connecting all Hotspot/TZ branch data points
    ax.plot(imeasure_tz, vmeasure_tz, '#333333', linewidth=2, zorder=5)

    # Add dummy markers for legend
    ax.scatter([], [], s=12**2, marker='^', edgecolor='k', linestyle='solid',
               linewidth=2*marker_linewidth, color='white',
               label='Hotspot branch')
    ax.scatter([], [], s=18**2, marker='.', edgecolor='k', linestyle='solid',
               linewidth=2*marker_linewidth, color='white',
               label='Switch branch')

    # __________ Draw FOMs, if present   _____________________________________________________________________________ #

    # Draw main latch
    i_latch_main = analysis_state[bias_label]['i_latch_main']
    if not np.isnan(i_latch_main):
        ax.axvline(i_latch_main, linewidth=3.5, color='C0', zorder=7, alpha=0.5,
                   label='$I_{latch, main}$' + f' = {EngFormatter("A", places=2).format_data(i_latch_main)}')

    # Draw threshold-based hotspot current
    ihs_thresh = analysis_state[bias_label]['ihs_thresh']
    if not np.isnan(ihs_thresh):
        ax.axvline(ihs_thresh, linewidth=3.5, color='C1', zorder=7, alpha=0.5,
                   label='$I_{hs}^{thresh}$' + f' = {EngFormatter("A", places=2).format_data(ihs_thresh)}')

    # Compute Iop and draw vertical span
    iopmain_thresh = analysis_state[bias_label]['iopmain_thresh']
    if not np.isnan(iopmain_thresh):
        iopmain_thresh_str = EngFormatter("A", places=2).format_data(iopmain_thresh)
        ax.axvspan(ihs_thresh, i_latch_main, color='gray', zorder=-1, alpha=0.25,
                   label='$\Delta I _{op, main}$ = ' + iopmain_thresh_str)

    # Axis formatting
    ax.yaxis.set_major_formatter(EngFormatter('V'))
    ax.set_ylabel('voltage_snspd_measure_V', fontfamily='monospace')
    ax.set_xlabel('current_measure_A', fontfamily='monospace')

    return


def _plot_r_axs(axs, df_az, df_tz, analysis_state, bias_label):

    # Graphics settings
    top_row_markerlinewidth = 0.25
    full_range_nbins = 100

    # Process inputs
    masks_az = analysis_state[bias_label]['masks_az']
    masks_tz = analysis_state[bias_label]['masks_tz']
    delta_r_az = analysis_state[bias_label]['delta_r_az']
    delta_r_tz = analysis_state[bias_label]['delta_r_tz']
    clusters_from_fine_search = analysis_state[bias_label]['clusters_from_fine_search']

    # Load arrays
    imeasure_tz = df_tz['current_measure_A'].values
    r_tz = df_tz['resistance_Ohm'].values
    imeasure_az = df_az['current_measure_A'].values
    r_az = df_az['resistance_Ohm'].values

    # Plot R and ΔR for Latch/AZ clusters, fine search
    for i, mask in enumerate(masks_az[:clusters_from_fine_search]):
        axs[0].scatter(imeasure_az[mask], r_az[mask],
                       s=18**2, marker='.', edgecolor='k', linestyle=(0, (5, 1)),
                       linewidth=top_row_markerlinewidth,
                       color=shades_of_blue[i % len(shades_of_blue)], zorder=2)

        if i < len(delta_r_az):
            axs[1].scatter(imeasure_az[mask][-1], delta_r_az[i],
                           color=shades_of_blue[i % len(shades_of_blue)], alpha=0.75,
                           marker='.', s=1.5*18**2, linewidth=top_row_markerlinewidth, edgecolor='black')

    # Plot R and ΔR for Latch/AZ clusters, coarse search
    az_color_offset = 0 if clusters_from_fine_search == 0 else 1
    for i, mask in enumerate(masks_az[clusters_from_fine_search:]):
        axs[0].scatter(imeasure_az[mask], r_az[mask],
                       s=18**2, marker='.', edgecolor='k', linestyle='solid',
                       linewidth=top_row_markerlinewidth,
                       color=f'C{i + az_color_offset}', zorder=2)

        j = clusters_from_fine_search + i
        if j < len(delta_r_az):
            axs[1].scatter(imeasure_az[mask][-1], delta_r_az[j],
                           color=f'C{i + az_color_offset}', alpha=0.75,
                           marker='.', s=1.5*18**2, linewidth=top_row_markerlinewidth, edgecolor='black')

    # Indicate main latch ΔR
    delta_R_mainlatch = analysis_state[bias_label]['delta_R_mainlatch']
    if not np.isnan(delta_R_mainlatch):
        delta_R_mainlatch_str = EngFormatter("Ω", places=3).format_data(delta_R_mainlatch)
        axs[1].axhline(delta_R_mainlatch, color='C0', zorder=0,
                       label=f'Main latch:\n$\Delta R$ = {delta_R_mainlatch_str}')

    # Produce legend for ΔR figure
    analysis_state['fig'].legend(*axs[1].get_legend_handles_labels(),
                                 bbox_to_anchor=(1.010, 1.000),
                                 loc='upper left',
                                 borderaxespad=0,
                                 prop={'size': 'small'},
                                 bbox_transform=axs[1].transAxes)

    # Plot a guideline connecting the Latch/AZ branch data points
    axs[0].plot(imeasure_az, r_az, 'darkgray', linewidth=3, zorder=6, linestyle=(0, (1, 1)))

    # Plot Hotspot/TZ clusters
    for i, mask in enumerate(masks_tz):
        axs[0].scatter(imeasure_tz[mask], r_tz[mask], s=14**2, marker='^',
                       linestyle='solid', edgecolor='k', linewidth=top_row_markerlinewidth)

        if i < len(delta_r_tz) - 1:
            axs[1].scatter(imeasure_tz[mask][-1], -delta_r_tz[i],
                           color=f'C{i}', marker='^', s=1.5*14**2, alpha=0.75,
                           linewidth=top_row_markerlinewidth, edgecolor='black')

    # Plot a guideline connecting the Hotspot/TZ branch data points
    axs[0].plot(imeasure_tz, r_tz, '#333333', linewidth=2, zorder=5)

    # For visual reference, plot all ΔR
    size, alpha = 4, 0.25
    axs[1].scatter(imeasure_az[:-1], np.diff(r_az),
                   s=size**2, color='black', edgecolors='none', alpha=alpha, zorder=0)
    axs[1].scatter(imeasure_tz[:-1], -np.diff(r_tz),
                   s=size**2, color='pink', edgecolors='none', alpha=2*alpha, zorder=0)

    # Prepare bin edges for histograms
    min_imeasure = min(imeasure_az.min(), imeasure_tz.min())
    max_imeasure = max(imeasure_az.max(), imeasure_tz.max())
    bin_edges = np.linspace(min_imeasure, max_imeasure, full_range_nbins + 1)

    # Make a histogram of Latch/AZ branch cluster endpoints
    imeasure_az_last_points = imeasure_az[[np.where(mask)[0][-1] for mask in np.array(masks_az)]]
    axs[2].hist(imeasure_az_last_points[:-1][:clusters_from_fine_search - 1],
                bins=bin_edges, color='black', edgecolor='gray', alpha=0.75,
                label="Latch branch: Before main latch")
    axs[2].hist(imeasure_az_last_points[:-1][clusters_from_fine_search - 1:],
                bins=bin_edges, color='lightgray', edgecolor='gray', alpha=0.75,
                label="Latch branch: After main latch")

    # Make a histogram of Hotspot/TZ branch cluster endpoints
    imeasure_tz_last_points = imeasure_tz[[np.where(mask)[0][-1] for mask in np.array(masks_tz)]]
    axs[2].hist(imeasure_tz_last_points[:-1], color='pink', edgecolor='gray', bins=bin_edges,
                label="Hotspot branch", zorder=2, alpha=0.8)

    # Legend for histogram
    analysis_state['fig'].legend(*axs[2].get_legend_handles_labels(),
                                 bbox_to_anchor=(1.010, 1.000),
                                 loc='upper left',
                                 borderaxespad=0,
                                 prop={'size': 'small'},
                                 bbox_transform=axs[2].transAxes)

    # Plot formatting
    axs[0].set_ylabel('$R$')
    axs[0].yaxis.set_major_formatter(EngFormatter('Ω'))
    axs[1].set_ylabel('$\Delta R$')
    axs[1].set_yscale('log')
    ylim = axs[1].get_ylim()
    axs[1].set_ylim([_round_to_power_of_10(ylim[0], mode='floor'),
                     _round_to_power_of_10(ylim[1], mode='ceil')])
    axs[1].yaxis.set_major_formatter(EngFormatter('Ω'))
    axs[2].set_xlabel('current_measure_A', fontfamily='monospace')
    axs[2].xaxis.set_major_formatter(EngFormatter('A'))
    axs[2].set_ylabel('Jump count')
    axs[0].set_xlabel('current_measure_A', fontfamily='monospace')

    return


def _plot_first_coarse_cluster(ax, df_az, analysis_state, bias_label):

    # Process inputs
    masks_az = analysis_state[bias_label]['masks_az']
    clusters_from_fine_search = analysis_state[bias_label]['clusters_from_fine_search']

    # Load arrays
    imeasure_az = df_az['current_measure_A'].values
    vmeasure_az = df_az['voltage_snspd_measure_V'].values

    # Graphics settings
    marker_linewidth = 0.25

    # Plot Latch/AZ clusters from fine search
    for i, mask in enumerate(masks_az[:clusters_from_fine_search]):
        ax.scatter(imeasure_az[mask], vmeasure_az[mask],
                   s=18**2, marker='.', edgecolor='k', linestyle=(0, (5, 1)),
                   linewidth=marker_linewidth,
                   color=shades_of_blue[i % len(shades_of_blue)], zorder=2)

    # Plot Rline fit, if performed
    rline_fit_output = analysis_state[bias_label]['rline_fit_output']
    # TODO: Clearer if statement
    # if isinstance(rline_fit_output, float) and not np.isnan(rline_fit_output):
    if isinstance(rline_fit_output, list):
        _, _, _, fit = rline_fit_output
        imeasure_fit = imeasure_az[masks_az[0]]
        ax.plot(imeasure_fit, fit.eval(x=imeasure_fit), color='red')

        # Assemble fit quality string
        fit_SEk = fit.params['slope'].stderr
        residuals = fit.residual
        mse = np.mean(residuals**2)
        dw_stat = np.sum(np.diff(residuals)**2) / np.sum(residuals**2)
        fit_quality_str = 'MSE: ' + EngFormatter("V$^2$", places=2).format_data(mse)
        fit_quality_str += ', R$^2$ = ' + f'{fit.rsquared:.3f}'
        fit_quality_str += ', Durbin-Watson = ' + f'{dw_stat:.3f}'

        # Assemble r_str
        r_str = EngFormatter("Ω", places=3).format_data(fit.params['slope'].value)
        fit_SEk_str = EngFormatter("Ω", places=1).format_data(fit_SEk)
        ax.set_title('$R$ = ' + f'{r_str} $\\pm$ {fit_SEk_str}\n{fit_quality_str}', size='small')

    # Figure formatting
    ax.xaxis.set_major_formatter(EngFormatter('A'))
    ax.yaxis.set_major_formatter(EngFormatter('V'))
    ax.set_xlabel('current_measure_A', fontfamily='monospace')
    ax.set_ylabel('voltage_snspd_measure_V', fontfamily='monospace')

    return


def _plot_raw_data(analysis_state):

    # Load input
    fig = analysis_state['fig']
    df_downloaded = analysis_state['df_downloaded']

    # Show raw data in top-right corner
    ax_raw = fig.add_axes([0.880, 0.860, 0.100, 0.090])
    ax_raw.grid()
    ax_raw.plot(df_downloaded['current_measure_A'].values,
                df_downloaded['voltage_snspd_measure_V'].values,
                color='black', marker='.')
    ax_raw.set_title('Raw data', size='medium')
    ax_raw.set_xlabel('current_measure_A', fontfamily='monospace', fontsize=8)
    ax_raw.set_ylabel('voltage_snspd_measure_V', fontfamily='monospace', fontsize=8)
    ax_raw.xaxis.set_major_formatter(EngFormatter('A'))
    ax_raw.yaxis.set_major_formatter(EngFormatter('V'))


def _analyze_resistance_double_sided(analysis_state, ax_rds):

    # Get both hotspots from both sides
    vmeasure_az1 = analysis_state['df_az1']['voltage_snspd_measure_V'].values
    imeasure_az1 = analysis_state['df_az1']['current_measure_A'].values
    masks_az1 = analysis_state['pos_bias']['masks_az']
    vmeasure_az1_fit = vmeasure_az1[masks_az1[0]]
    imeasure_az1_fit = imeasure_az1[masks_az1[0]]

    vmeasure_az2 = analysis_state['df_az2']['voltage_snspd_measure_V'].values
    imeasure_az2 = analysis_state['df_az2']['current_measure_A'].values
    masks_az2 = analysis_state['neg_bias']['masks_az']
    vmeasure_az2_fit = vmeasure_az2[masks_az2[0]]
    imeasure_az2_fit = imeasure_az2[masks_az2[0]]

    # Rotate AZ2 (negative bias) back to third quadrant
    vmeasure_az2_fit = -vmeasure_az2_fit
    imeasure_az2_fit = -imeasure_az2_fit

    # Combine negative and positive bias
    vmeasure_fit = np.concatenate((vmeasure_az2_fit, vmeasure_az1_fit))
    imeasure_fit = np.concatenate((imeasure_az2_fit, imeasure_az1_fit))

    # Perform fit
    fit = LinearModel().fit(vmeasure_fit, x=imeasure_fit)

    # Assemble r_str
    r_str = EngFormatter("Ω", places=2).format_data(fit.params['slope'].value)
    fit_SEk = fit.params['slope'].stderr
    fit_SEk_str = EngFormatter("Ω", places=1).format_data(fit_SEk)

    # Assemble fit quality string
    residuals = fit.residual
    mse = np.mean(residuals**2)
    dw_stat = np.sum(np.diff(residuals)**2) / np.sum(residuals**2)
    fit_quality_str = 'MSE: ' + EngFormatter("V$^2$", places=2).format_data(mse)
    fit_quality_str += ', R$^2$ = ' + f'{fit.rsquared:.3f}'
    fit_quality_str += ', D-W = ' + f'{dw_stat:.3f}'

    # Plot results
    ax_rds.grid()
    ax_rds.xaxis.set_major_formatter(EngFormatter('A'))
    ax_rds.yaxis.set_major_formatter(EngFormatter('V'))
    ax_rds.set_xlabel('current_measure_A', fontfamily='monospace', fontsize=8)
    ax_rds.set_ylabel('voltage_snspd_measure_V', fontfamily='monospace', fontsize=8)
    ax_rds.plot(imeasure_fit, vmeasure_fit, '.')
    ax_rds.plot(imeasure_fit, fit.eval(x=imeasure_fit), color='red')
    ax_rds.set_title('Double-sided: $R$ = ' + f'{r_str} $\\pm$ {fit_SEk_str}\n{fit_quality_str}', size='small')

    return fit


def _analyze_data(analysis_state):
    # Analyze data as applicable depending on measurement sweep type
    if analysis_state['sweep_type'] == 'double_sided':
        _analyze_both_quadrants(analysis_state)
    elif analysis_state['sweep_type'] == 'single_sided_positive':
        _analyze_first_quadrant(analysis_state)


def _analyze_first_quadrant(analysis_state):

    # Data exists only for positive bias
    analysis_state |= {'pos_bias': {}, }

    # Load dataframes
    df_az, df_tz = analysis_state['df_az1'], analysis_state['df_tz2']
    column_idx = 0
    bias_label = 'pos_bias'

    # Perform analysis
    analysis_state[bias_label] |= _analyze_quadrant(df_az, df_tz, **analysis_state['analysis_parameters'])

    # Draw figures
    _plot_p_ax(analysis_state['axs'][1, column_idx], df_az, df_tz, analysis_state, bias_label)
    _plot_iv_ax(analysis_state['axs'][2, column_idx], df_az, df_tz, analysis_state, bias_label)
    _plot_r_axs(analysis_state['axs'][3:, column_idx], df_az, df_tz, analysis_state, bias_label)
    _plot_first_coarse_cluster(analysis_state['axs'][3, column_idx + 1], df_az, analysis_state, bias_label)
    analyze_and_plot_hysteresis(analysis_state,
                                analysis_state['axs'][2, column_idx],
                                analysis_state['axs'][2, column_idx + 1],
                                df_az, df_tz, bias_label)

    # Mark that analysis has now been performed
    analysis_state['analysis_performed'] = True


def _analyze_both_quadrants(analysis_state):

    # Same analysis for first quadrant (positive bias, label `pos_bias`) and third quadrant (negative bias, label
    # `neg_bias`)
    analysis_state |= {
        'pos_bias': {},
        'neg_bias': {},
    }

    # Perform the same analysis for each quadrant
    dataframes = [[analysis_state['df_az1'], analysis_state['df_tz2']],
                  [analysis_state['df_az2'], analysis_state['df_tz1']]]
    column_idxs = [0, 2]
    bias_labels = ['pos_bias', 'neg_bias']
    quadrant_properties = [dataframes, column_idxs, bias_labels]

    # Iterate over the quadrants
    for dfs, column_idx, bias_label in zip(*quadrant_properties):

        # Load dataframes
        df_az, df_tz = dfs

        # Perform analysis
        analysis_state[bias_label] |= _analyze_quadrant(df_az, df_tz, **analysis_state['analysis_parameters'])

        # Draw figures
        _plot_p_ax(analysis_state['axs'][1, column_idx], df_az, df_tz, analysis_state, bias_label)
        _plot_iv_ax(analysis_state['axs'][2, column_idx], df_az, df_tz, analysis_state, bias_label)
        _plot_r_axs(analysis_state['axs'][3:, column_idx], df_az, df_tz, analysis_state, bias_label)
        _plot_first_coarse_cluster(analysis_state['axs'][3, column_idx + 1], df_az, analysis_state, bias_label)
        analyze_and_plot_hysteresis(analysis_state,
                                    analysis_state['axs'][2, column_idx],
                                    analysis_state['axs'][2, column_idx + 1],
                                    df_az, df_tz, bias_label)

    # Mark that analysis has now been performed
    analysis_state['analysis_performed'] = True


def _fetch_additional_metadata(analysis_state):
    """
    Fetch additional cell metadata, not captured by `extract_common_metadata`
    """

    meta = analysis_state['metadata']
    msmt = analysis_state['measurement']

    if msmt.device.cell.mask.id in [1252, 1298]:
        meta['current_carry_width_m'] = 1e-9 * msmt.device.cell.meta.get('current_carry_width_nm', np.nan)
        meta['nw_length_m'] = 1e-6 * msmt.device.cell.meta.get('length_nm', np.nan)
        meta['nw_length_square'] = meta['nw_length_m'] / meta['current_carry_width_m']

        # For TNG1, the manifest (column `L_nH`) specifies expected inductor inductance in nH, assuming L_sq of 50 pH
        meta['inductor_length_square'] = msmt.device.cell.meta.get('L_nH', np.nan) / (1e-3 * 50)

    else:
        # If mask ID not captured by the above, assume metadata is given on EBL format
        meta['current_carry_width_m'] = 1e-6 * msmt.device.cell.meta.get('current_carry_width', np.nan)
        meta['nw_length_m'] = 1e-6 * msmt.device.cell.meta.get('nw_length', np.nan)
        meta['nw_length_square'] = msmt.device.cell.meta.get('length_sq', np.nan)
        meta['inductor_length_square'] = msmt.device.cell.meta.get('L_sq', np.nan)

    # Only applicable to EBL
    meta['dose_uccm2'] = msmt.device.cell.meta.get('Dose', np.nan)

    return


def _str_from_meta(meta, key, unit=None, places=1):
    if key in meta:
        value = meta[key]
        if value is not None and (not isinstance(value, float) or not np.isnan(value)):
            if unit is None:
                key_str = str(meta[key])
            else:
                key_str = EngFormatter(unit, places=places).format_data(value)
        else:
            key_str = '[Not found]'

    else:
        key_str = '[Not found]'

    return key_str


def _additional_metadata_str(analysis_state):

    meta = analysis_state['metadata']

    # Get output str
    run_id_str = _str_from_meta(meta, 'run_id')
    mask_name_str = _str_from_meta(meta, 'mask_name')
    dose_str = _str_from_meta(meta, 'dose_uccm2') + ' μC/cm2'
    inductor_length_square_str = _str_from_meta(meta, 'inductor_length_square', unit='■')
    current_carry_width_m_str = _str_from_meta(meta, 'current_carry_width_m', unit='m')

    # Wire length given both in meter and square
    nw_length_m_str = _str_from_meta(meta, 'nw_length_m', unit='m')
    nw_length_square_str = _str_from_meta(meta, 'nw_length_square', unit='■')
    nw_length_str = f'{nw_length_m_str} ({nw_length_square_str})'

    substrings = [
        f"Run ID: {run_id_str}",
        f"Mask: {mask_name_str}",
        f"Dose: {dose_str}",
        f"Inductor length: {inductor_length_square_str}",
        f"Current carry width: {current_carry_width_m_str}",
        f"Wire length: {nw_length_str}",
    ]

    L = [len(s) for s in substrings]

    return "\n".join([
        f"{substrings[0]:{max(L[:2])}}   {substrings[2]:{max(L[2:4])}}   {substrings[4]:{max(L[4:])}}",
        f"{substrings[1]:{max(L[:2])}}   {substrings[3]:{max(L[2:4])}}   {substrings[5]:{max(L[4:])}}",
    ])


def _print_analysis_info(analysis_state):

    # Start info text with header
    header_lines = [f"MaskHub v{configs.VERSION}"]

    # Detected sweep type
    sweep_type_pretty_names = {
        'double_sided': 'Double-sided',
        'single_sided_positive': 'Single-sided (positive)',
        'single_sided_negative': 'Single-sided (negative)',
    }
    header_lines.append(f'Measurement sweep type: {sweep_type_pretty_names[analysis_state["sweep_type"]]}')

    # Timestamp string
    header_lines.append(f'Analysis executed: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')

    # Prepare flag string
    flags_str = 'Flags: '
    if len(analysis_state['flags']) == 0:
        flags_str += 'None'
    else:
        flags_str += ', '.join(analysis_state['flags'])
    header_lines.append(flags_str)

    # Prepare sweep range string
    vsource_min = analysis_state['df_downloaded']['voltage_source_V'].min()
    vsource_min_str = EngFormatter("V", places=1).format_data(vsource_min)
    vsource_max = analysis_state['df_downloaded']['voltage_source_V'].max()
    vsource_max_str = EngFormatter("V", places=1).format_data(vsource_max)
    sweep_len = len(analysis_state['df_downloaded'])
    sweep_str = f'V_source range: {vsource_min_str}, {vsource_max_str}, npts = {sweep_len}'
    header_lines.append(sweep_str)

    # Expected resistance string, if wire length in squares metadata is available
    # nw_length_square = analysis_state['metadata']['nw_length_square']
    nw_length_square = analysis_state['metadata'].get('nw_length_square', np.nan)
    if not np.isnan(nw_length_square):
        assumed_rsq_range_Ohm = np.array([50, 500])  # Rough estimate of square resistance, for reference
        assumed_rsq_range_Ohm_str = [EngFormatter("Ω", places=0).format_data(r) for r in assumed_rsq_range_Ohm]
        expected_r_range = nw_length_square * assumed_rsq_range_Ohm
        expected_r_range_str = [EngFormatter("Ω", places=0).format_data(r) for r in expected_r_range]
        expected_r_str = (f'Expected normal-state device $R$: '
                          f'{expected_r_range_str[0]} to {expected_r_range_str[1]} '
                          f'(R_sq between {assumed_rsq_range_Ohm_str[0]} and {assumed_rsq_range_Ohm_str[1]})')
    else:
        expected_r_str = 'Expected normal-state device $R$: N/A (`length_sq` not found in metadata)'
    header_lines.append(expected_r_str)

    # Append information text from previous analysis steps
    all_info_text = header_lines + analysis_state['info_text']

    # Analysis metadata in upper-left corner
    analysis_state['fig'].text(0.010, 0.990, '\n'.join(all_info_text),
                               ha='left', va='top', fontfamily='monospace')


def _check_post_analysis_flags(analysis_state):

    # Check for a number of flags based on analysis outcome
    flags.no_switching(analysis_state)
    flags.main_latch_not_largest(analysis_state)
    flags.main_latch_not_first(analysis_state)

    if analysis_state['sweep_type'] == 'double_sided':
        flags.asym_i_bias(analysis_state)
        flags.asym_i_latch(analysis_state)
        flags.asym_i_hs(analysis_state)

    return


def _list_of_floats(arr):
    """
    Convert an array or list of int/float/np.int64/np.float64 into a list of floats, and None if empty.
    Also, convert any NaN entries to None
    The purpose of this function is to ensure valid Maskhub outputs
    """
    if len(arr) == 0:
        return None
    else:
        return [None if np.isnan(x) else float(x) for x in arr]


def _prepare_output(analysis_state):
    """
    Collect all data to be returned by analysis function.
    Also, ensure conformity to Maskhub rules for types (e.g., use lists instead of numpy arrays)
    """

    # Create shorthand for output dict
    output = analysis_state['output']

    # Determine FOMs to output based on sweep type
    if analysis_state['sweep_type'] == 'double_sided':
        bias_labels = ['pos_bias', 'neg_bias']
    elif analysis_state['sweep_type'] == 'single_sided_positive':
        bias_labels = ['pos_bias']
    elif analysis_state['sweep_type'] == 'single_sided_positive':
        bias_labels = ['neg_bias']
    else:
        raise ValueError(f'Unknown sweep type: {analysis_state["sweep_type"]}')

    # Add quadrant-specific output
    for bias_label in bias_labels:

        # To avoid long output names, use e.g. "pos" instead of "pos_bias" in the output dict keys
        bias_str = bias_label[:3]

        # Create shorthands for bias dict
        bias_dict = analysis_state[bias_label]

        # Append direct analysis outputs
        i_latch_main = bias_dict['i_latch_main']
        if not np.isnan(i_latch_main):
            output[f'i_latch_main_{bias_str}_A'] = float(i_latch_main)
        i_hs_thresh = bias_dict['ihs_thresh']
        if not np.isnan(i_hs_thresh):
            output[f'i_hs_thresh_{bias_str}_A'] = float(i_hs_thresh)
        i_op_main = bias_dict['iopmain_thresh']
        if not np.isnan(i_op_main):
            output[f'i_op_main_{bias_str}_A'] = float(i_op_main)

        # The following outputs applicable only if both i_latch_main and i_hs_thresh were found
        if (not np.isnan(i_latch_main)) and (not np.isnan(i_hs_thresh)):

            # ΔR of main latch
            output[f'i_latch_main_deltaR_{bias_str}_Ohm'] = float(bias_dict['delta_R_mainlatch'])

            # Relative operation window
            output[f'i_op_rel_{bias_str}'] = float(i_op_main/i_latch_main)

            # Ratio of i_hs_thresh to i_latch_main, denoted by the letter c
            c = i_hs_thresh / i_latch_main
            output[f'c_{bias_str}'] = float(c)

            # Quantities related to rline fit
            output[f'r_line_{bias_str}_Ohm'] = float(bias_dict['rline_fit_output'][0])
            output[f'r_line_{bias_str}_r2'] = float(bias_dict['rline_fit_output'][2])

            # Quantities for `resistance_sc_ohm` (double-sided if available)
            output['resistance_sc_Ohm'] = float(analysis_state['resistance_sc_Ohm'])
            output['resistance_sc_err_Ohm'] = float(analysis_state['resistance_sc_err_Ohm'])

            # Cluster endpoints and ΔR
            i_latch_all = bias_dict['endpoints_az']
            output[f'i_latch_all_{bias_str}_A'] = _list_of_floats(i_latch_all)
            delta_r_az = bias_dict['delta_r_az']
            output[f'i_latch_all_deltaR_{bias_str}_Ohm'] = _list_of_floats(delta_r_az)
            i_hs_all = bias_dict['endpoints_tz']
            output[f'i_hs_all_{bias_str}_A'] = _list_of_floats(i_hs_all)
            delta_r_tz = bias_dict['delta_r_tz']
            output[f'i_hs_all_deltaR_{bias_str}_Ohm'] = _list_of_floats(delta_r_tz)

            # i_latch with largest ΔR
            output[f'i_latch_largest_deltaR_{bias_str}_Ohm'] = float(delta_r_az.max())

            # Minimum latch current (may of may not be same as main latch)
            i_latch_min = i_latch_all[0]
            output[f'i_latch_min_{bias_str}_A'] = float(i_latch_min)

            # Difference between main latch and min latch (zero if they coincide)
            delta_i_latch = i_latch_main - i_latch_min
            output[f'delta_i_latch_{bias_str}_A'] = float(delta_i_latch)

            # Relative range of i_latch
            output[f'i_latch_range_rel_{bias_str}'] = float(delta_i_latch/i_latch_main)

            # Hysteresis-related FOMs
            output[f'hyst_power_{bias_str}_W'] = float(bias_dict['hyst_power'])
            if 'i_hs_hyst' in bias_dict.keys():
                i_hs_hyst = bias_dict['i_hs_hyst']
                output[f'i_hs_hyst_{bias_str}_A'] = float(i_hs_hyst)
                i_op_main_hyst = float(i_latch_main - i_hs_hyst)
                output[f'i_op_main_hyst_{bias_str}_A'] = float(i_op_main_hyst)

            # The following outputs are only appended if there are a finite amount of i_hs between i_hs_thresh
            # and i_latch main (i_op_main)
            i_hs_in_i_op_main = i_hs_all[(i_hs_all > i_hs_thresh) & (i_hs_all < i_latch_main)]
            if len(i_hs_in_i_op_main) > 0:

                # Max i_hs, below main latch. N.B. "below main latch", despite the name (not global max of i_hs)
                i_hs_max = i_hs_all[i_hs_all < i_latch_main].max()
                output[f'i_hs_max_{bias_str}_A'] = float(i_hs_max)

                # Min i_hs above i_hs_thresh
                i_hs_min = i_hs_all[i_hs_all > i_hs_thresh].min()
                output[f'i_hs_min_{bias_str}_A'] = float(i_hs_min)

                # Difference between i_hs_max and i_hs_thresh
                delta_i_hs = i_hs_max - i_hs_thresh
                output[f'delta_i_hs_{bias_str}_A'] = float(delta_i_hs)

                # Difference between i_hs_max and i_hs_thresh
                delta_i_hs_to_i_latch_main = delta_i_hs / i_latch_min
                output[f'delta_i_hs_to_i_latch_main_{bias_str}_A'] = float(delta_i_hs_to_i_latch_main)

                # Relative range of i_hs
                output[f'i_hs_range_rel_{bias_str}'] = float(delta_i_hs/i_hs_max)

                # Minimum operation window
                i_op_min = i_latch_min - i_hs_max
                output[f'i_op_min_{bias_str}_A'] = float(i_op_min)

                # Ratio of operation suppression, i_op_min to i_op_main
                output[f'i_op_suppression_{bias_str}'] = float(i_op_min/i_op_main)

                # Median i_hs
                i_hs_thresh_and_all = np.insert(i_hs_all, 0, i_hs_thresh)
                i_hs_median = np.median(i_hs_thresh_and_all)
                output[f'i_hs_median_{bias_str}_A'] = float(i_hs_median)

                # If main latch is first latch, output "potential"-related FOMs
                if bias_dict['main_latch_mask_idx'] == 1:
                    i_latch_potential = i_hs_median / c
                    output[f'i_latch_potential_{bias_str}_A'] = float(i_latch_potential)
                    output[f'i_op_potential_{bias_str}_A'] = float(i_latch_potential - i_hs_median)

    return


def _handle_best_resistance_fit(analysis_state):

    # Draw RDS axis on main figure
    fig = analysis_state['fig']
    ax_rds = fig.add_axes([0.880, 0.715, 0.100, 0.085])  # For reference: left, bottom, width, height

    if analysis_state['sweep_type'] == 'double_sided':
        # Perform double-sided contact resistance fit
        fit = _analyze_resistance_double_sided(analysis_state, ax_rds)

    elif analysis_state['sweep_type'] == 'single_sided_positive':
        ax_rds.set_title('Double-sided resistance fit', fontsize='medium')
        ax_rds.text(0.5, 0.5, 'N/A (Single-sided sweep)', ha='center', transform=ax_rds.transAxes)
        fit = analysis_state['pos_bias']['rline_fit_output'][3]

    else:
        raise NotImplementedError(f'Resistance fit not implemented for sweep type {analysis_state["sweep_type"]}')

    # Save outputs from applicable fit object to analysis state
    analysis_state['resistance_sc_Ohm'] = fit.params['slope'].value
    analysis_state['resistance_sc_err_Ohm'] = fit.params['slope'].stderr


def snspd_iv(
        measurement_id: int,
        main_latch_delta_r_thresh_Ohm: float = 100.0,
        i_hs_noise_source_below_A: float = 1.5e-6,
        i_hs_num_stds: float = 5.0,
        developer_mode: bool = False,
) -> AnalysisFunctionOutput:
    """
    IV analysis including fallbacks for various failure modes, and per-cluster analysis. Based on the existing analysis
    function `pnrd_iv`.

    Args:
        measurement_id:                   Measurement ID to be analyzed
        main_latch_delta_r_thresh_Ohm:    Threshold determining which latch event to designate as the main event.
        i_hs_noise_source_below_A:        Current below which to sample noise for determining i_hs_threshold
        i_hs_num_stds:                    i_hs_threshold is found as the first data point encountered, as bias is ramped
                                          down toward zero, where the measured voltage falls within a tolerance around
                                          the fitted r_line, where the tolerance is given by `i_hs_num_stds` number of
                                          standard deviations as sampled from voltages measured below bias currents of
                                          `i_hs_noise_source_below_A`.
        developer_mode:                   Only used during local development, otherwise leave as False

    Returns:
        The Analysis output given the measurement id.
        The :code:`output` fields is specified as follows:
        :code:`output`: ::
            {
                "i_latch_main_pos_A": float,                # Main latch event, defined as the last data point before
                                                            # the jump into the cluster containing the first point with
                                                            # R larger than `main_latch_delta_r_thresh_Ohm`. The `pos`
                                                            # label in the key indicates that this quantity applies to
                                                            # positive-bias data. Same applies to outputs listed below.
                "i_hs_thresh_pos_A": float,                 # Threshold-based hotspot current.
                "i_op_main_pos_A": float,                   # Difference between i_main_latch and i_hs_threshold
                "i_hs_hyst_pos_A": float,                   # Hysteresis-based hotspot current.
                "i_op_hyst_pos_A": float,                   # Difference between i_main_latch and i_hs_hyst
                "i_latch_main_deltaR_pos_Ohm": float,       # ΔR associated with main latch
                "i_op_rel_pos": float,                      # i_op_main / i_latch_main
                "c_pos": float,                             # i_hs_thresh / i_latch_main
                "r_line_pos_Ohm": float,                    # Fitted resistance in the superconducting state
                "r_line_pos_r2": float,                     # R2-value associated with aforementioned fit
                "i_latch_all_pos_A": List[float],           # List of all latch currents
                "i_latch_all_deltaR_pos_Ohm": List[float],  # List of all ΔR associated with latch currents
                "i_hs_all_pos_A": List[float],              # List of all hotspot currents
                "i_hs_all_deltaR_pos_Ohm": List[float],     # List of all ΔR associated with hotspot currents
                "i_latch_largest_deltaR_pos_Ohm": float,    # Largest ΔR of all latch currents
                "i_latch_min_pos_A": float,                 # First latch current as bias is ramped up
                "delta_i_latch_pos_A": float,               # i_latch_main - i_latch_min
                "i_latch_range_rel_pos": float,             # delta_i_latch / i_latch_main
                "i_hs_max_pos_A": float,                    # Largest i_hs within i_op_main [1]
                "i_hs_min_pos_A": float,                    # Smallest i_hs within i_op_main [1]
                "delta_i_hs_pos_A": float,                  # i_hs_max - i_hs_thresh [1]
                "i_hs_range_rel_pos": float,                # delta_i_hs / i_hs_max [1]
                "i_op_min_pos_A": float,                    # i_latch_min - i_hs_max [1]
                "i_op_suppression_pos": float,              # i_op_min / i_op_main [1]
                "i_hs_median_pos_A": float,                 # Median of all i_hs within i_op_main, including
                                                            # i_hs_thresh [1]
                "i_latch_potential_pos_A", float            # i_hs_median / c [1, 2]
                "i_op_potential_pos_A", float               # i_latch_potential - i_hs_median [1, 2]
                "hyst_power_pos_W": float,                  # Area under ΔV(I) where ΔV is V_ramp_down - V_ramp_up at
                                                            # the same bias current.
                ...                                         # Outputs with "neg" instead of "pos" in the key are same as
                                                            # described above, for negative bias data.
                "analysis_performed": bool,                 # Bool indicating whether main analysis step was performed
            }

            [1] These outputs only applicable if any `i_hs` present within `i_op_main`
            [2] These outputs only applicable if main latch is first latch

    Metadata:
        The analysis function has the following metadata output.
        :code:`meta`: ::
            {
                "execution_flags": List[str],               # Flags, see below.
                "version": str,                             # The analysis function version (SemVer notation)
            }

    List of flags:
        The analysis function can raise the following flags (strings in meta['execution_flags']).
            {
                "INVALID_SETPOINTS",               # The analysis function could not determine how bias was swept [1]
                "NO_SWITCHING",                    # No latching current was found by the analysis function
                "MAIN_LATCH_NOT_LARGEST",          # The main latch event was not associated with the largest ΔR
                "MAIN_LATCH_NOT_FIRST",            # There were latch events before the main latching current
                "ASYM_I_BIAS",                     # Significant difference in the current sweep range between positive
                                                   # and negative bias
                "ASYM_I_LATCH",                    # Significant difference in detected latching current between
                "ASYM_I_HS",                       # Significant difference in detected hotspot current (threshold-
                                                   # based) between positive and negative bias
            }

            [1] If this flag is raised, the main analysis step will be skipped.

    Owner:
        Oscar Erlandsson (oerlandsson@psiquantum.com)
    """

    # Collect specified analysis parameters
    analysis_parameters = {
        'main_latch_delta_r_thresh_Ohm': main_latch_delta_r_thresh_Ohm,
        'i_hs_noise_source_below_A': i_hs_noise_source_below_A,
        'i_hs_num_stds': i_hs_num_stds,
    }

    # Initialize analysis state
    analysis_state = {
        'measurement_id': measurement_id,
        'analysis_parameters': analysis_parameters,
        'flags': [],
        'flag_messages': {},
        'info_text': [],
        'output': {},
        'analysis_performed': False,
    }

    # Download measurement, dataframe and metadata
    _download_data(analysis_state)

    # Fetch additional metadata not captured by `extract_common_metadata`
    _fetch_additional_metadata(analysis_state)

    # Set up summary fig
    analysis_state |= dict(zip(['fig', 'axs'], _setup_summary_fig(analysis_state)))

    # Plot raw data in upper-right corner
    _plot_raw_data(analysis_state)

    # Define break conditions for analysis pipeline
    break_flags_before_validation = []  # Changing behavior to always attempt analysis
    break_flags_before_appending = ['INVALID_SETPOINTS']
    break_flags_before_analysis = []  # Changing behavior to always attempt analysis
    all_break_flags = break_flags_before_validation + break_flags_before_appending + break_flags_before_analysis

    break_condition_before_validation = partial(_analysis_has_flag, flags=break_flags_before_validation)
    break_condition_before_appending = partial(_analysis_has_flag, flags=break_flags_before_appending)
    break_condition_before_analysis = partial(_analysis_has_flag, flags=break_flags_before_analysis)

    # Define pipeline steps and associated break conditions
    processing_steps = [
        (break_condition_before_validation, _validate_setpoints),
        (break_condition_before_appending, _append_quantities),
        (break_condition_before_analysis, _analyze_data),
    ]

    # Execute analysis pipeline
    for break_condition, process in processing_steps:
        if break_condition(analysis_state):
            breaking_flag = next((item for item in analysis_state['flags'] if item in all_break_flags), None)
            break_message = analysis_state['flag_messages'][breaking_flag]
            for ax in [analysis_state['axs'][2, 0], analysis_state['axs'][2, 2]]:
                ax.text(0.5, 0.5, f'Analysis aborted due to flag `{breaking_flag}`\n\n{break_message}',
                        size='large', ha='center', va='center', transform=ax.transAxes)
            break
        process(analysis_state)

    # If analysis was performed, inspect result and add applicable flags
    if analysis_state['analysis_performed']:
        _check_post_analysis_flags(analysis_state)

    # Add info text in upper-left corner
    _print_analysis_info(analysis_state)

    # Handle best resistance fit, depending on sweep type
    _handle_best_resistance_fit(analysis_state)

    # Add FOMs to analysis output
    _prepare_output(analysis_state)

    # Add bool output indicating whether main analysis step was performed
    # This is done to ensure the analysis always has at least one output, as required by Maskhub
    analysis_state['output']['analysis_performed'] = analysis_state['analysis_performed']

    # Output and close figure
    if not developer_mode:
        summary_plot_fig = analysis_state['fig']
        plt.close(analysis_state['fig'])
    else:
        # Use a dummy fig as summary plot, to maintain interactivity of actual figure
        dummy_fig, _ = plt.subplots()
        plt.close(dummy_fig)
        summary_plot_fig = dummy_fig

    return AnalysisFunctionOutput(
        output=analysis_state['output'],
        meta={'execution_flags': analysis_state['flags'], 'version': ANALYSIS_CONFIG['version']},
        summary_plot=matplotlib_fig_to_png(summary_plot_fig, layout_engine=None),
        measurement_id=measurement_id,
    )
