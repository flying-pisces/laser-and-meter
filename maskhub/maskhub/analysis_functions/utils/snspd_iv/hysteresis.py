import numpy as np
from scipy.interpolate import interp1d
from scipy.integrate import simpson
from matplotlib.ticker import EngFormatter
from matplotlib.ticker import MaxNLocator

HYSTERESIS_CONFIG = {
    'HYSTERESIS_NPTS_FACTOR': 2,
    'SAMPLE_HYST_BG_BELOW_A': 1.5e-6,
    'HYST_TRIGGER_LINE_STD_FACTOR': 10,
}


def _split_into_monotonic_segments(arr_x, arr_y):
    """
    Split into monotonic segments
    """
    segments = []
    start_idx = 0

    for i in range(1, len(arr_x)):
        if (arr_x[i] > arr_x[i - 1] and arr_x[i - 1] < arr_x[start_idx]) or \
           (arr_x[i] < arr_x[i - 1] and arr_x[i - 1] > arr_x[start_idx]):
            # End of a segment
            segments.append((arr_x[start_idx:i], arr_y[start_idx:i]))
            start_idx = i

    # Add the final segment
    segments.append((arr_x[start_idx:], arr_y[start_idx:]))
    return segments


def _build_interp_functions(segments):
    """
    Build interpolation functions for each segment
    """
    interp_funcs = []
    for x_seg, y_seg in segments:
        interp_funcs.append(interp1d(x_seg, y_seg, kind='linear', bounds_error=False, fill_value=np.nan))
    return interp_funcs


def _combined_interp_func(interp_funcs, overlap_rule='max'):
    """
    Define the interpolation function with overlap_rule
    """
    if overlap_rule not in ('max', 'min'):
        raise ValueError("Invalid overlap_rule. Use 'max' or 'min'.")

    def func(x):
        y_vals = np.array([f(x) for f in interp_funcs])  # Evaluate all segments at x
        valid_y_vals = np.nan_to_num(y_vals, nan=-np.inf if overlap_rule == 'max' else np.inf)
        if overlap_rule == 'max':
            return np.max(valid_y_vals, axis=0)  # Take the maximum value at each x
        elif overlap_rule == 'min':
            return np.min(valid_y_vals, axis=0)  # Take the minimum value at each x

    return func


def analyze_and_plot_hysteresis(analysis_state, iv_ax, hyst_ax, df_az, df_tz, bias_label):

    # Import data
    imeasure_az = df_az['current_measure_A'].values
    vmeasure_az = df_az['voltage_snspd_measure_V'].values
    imeasure_tz = df_tz['current_measure_A'].values
    vmeasure_tz = df_tz['voltage_snspd_measure_V'].values

    # Create the interp functions for latch
    segments = _split_into_monotonic_segments(imeasure_az, vmeasure_az)
    interp_funcs = _build_interp_functions(segments)
    i_latch_interp = _combined_interp_func(interp_funcs, overlap_rule='min')

    # Create the interp functions for hotspot
    segments = _split_into_monotonic_segments(imeasure_tz, vmeasure_tz)
    interp_funcs = _build_interp_functions(segments)
    i_hotspot_interp = _combined_interp_func(interp_funcs, overlap_rule='max')

    # Compute Hysteresis ΔV
    hyst_npts = HYSTERESIS_CONFIG['HYSTERESIS_NPTS_FACTOR'] * len(imeasure_az)
    i_eval = np.linspace(imeasure_az.min(), imeasure_az.max(), hyst_npts)
    delta_v_hyst = i_hotspot_interp(i_eval) - i_latch_interp(i_eval)

    # Compute i_hs_hyst
    i_eval_low = i_eval[i_eval < HYSTERESIS_CONFIG['SAMPLE_HYST_BG_BELOW_A']]
    if len(i_eval_low) > 2:  # Changed from 10
        # Sample noise at low currents
        delta_v_hyst_low = i_hotspot_interp(i_eval_low) - i_latch_interp(i_eval_low)
        delta_v_hyst_low = delta_v_hyst_low[np.isfinite(delta_v_hyst_low)]  # TODO: Improve structure here
        trigger_level = HYSTERESIS_CONFIG['HYST_TRIGGER_LINE_STD_FACTOR'] * np.std(delta_v_hyst_low)
        hyst_ax.axhline(trigger_level, color='k', linestyle='--')

        # Find `i_hs_hyst` as the first point to cross the trigger level
        triggered_point_idx = np.argmax(delta_v_hyst > trigger_level)
        i_hs_hyst = i_eval[triggered_point_idx]
        hyst_ax.axvline(i_hs_hyst, color='k', linestyle='--')

        # Indicate hysteresis-based trigger level on IV axis
        iv_ax.axvline(i_hs_hyst, linewidth=3.5, color='#5C1082', zorder=7, alpha=0.5, linestyle='dotted',
                      label='$I_{hs}^{hyst}$' + f' = {EngFormatter("A", places=2).format_data(i_hs_hyst)}')

        # Add result to analysis state
        analysis_state[bias_label]['i_hs_hyst'] = i_hs_hyst

    else:
        pass  # Too few points to evaluate. TODO: Improve how this is handled

    # Area under delta_v_hyst as function of i_eval
    hyst_power = simpson(np.nan_to_num(delta_v_hyst, nan=0.0, posinf=0.0, neginf=0.0), x=i_eval)

    # Fill area to indicate hysteresis in IV plot
    iv_ax.fill_between(i_eval, i_latch_interp(i_eval), i_hotspot_interp(i_eval),
                       where=(i_hotspot_interp(i_eval) > i_latch_interp(i_eval)), color='purple', alpha=0.35,
                       )

    legend = iv_ax.legend(loc='upper left', prop={'size': 'small'})
    legend.set_zorder(8)

    # Plot ΔV on separate axis
    hyst_ax.plot(i_eval, delta_v_hyst, linewidth=2, color='#5C1082')
    hyst_ax.fill_between(i_eval, delta_v_hyst, 0, color='purple', alpha=0.35,
                         label=f'Hysteresis {EngFormatter("W", places=2).format_data(hyst_power)}',)

    # Append result to analysis state
    analysis_state[bias_label]['hyst_power'] = hyst_power

    # Figure formatting
    hyst_ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    hyst_ax.yaxis.set_major_formatter(EngFormatter('V'))
    hyst_ax.xaxis.set_major_formatter(EngFormatter('A'))
    hyst_ax.set_xlabel('current_measure_A', fontfamily='monospace')
    hyst_ax.set_ylabel('ΔV hysteresis')
    hyst_ax.legend()

    return
