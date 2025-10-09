import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import EngFormatter
from matplotlib.ticker import MaxNLocator

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)


def _longest_near_constant_segment(xarray, yarray, slope_threshold=1.5):
    """
    Finds longest near-constant region of y(x), with "near-constant"
    defined as segments where `abs(m) < slope_threshold` where `m`
    is the parameter from fit `y = m*x+b` to that segment.
    The intended use case is when x, y correspond to threshold voltage
    and log10(cps), respectively. In this case, slope_threshold is in
    units of decades/Volt.

    """
    if len(xarray) == len(yarray):
        array_len = len(xarray)
    else:
        raise ValueError("Input xarray and yarray must be the same size")

    # Initialize array segment_lengths, with the same length as xarray and yarray.
    # This array will be populated according to the following.
    # The value segment_lengths[i], shows how many points, starting at and including at index i,
    # falls within the slope_threshold.
    segment_lengths = np.zeros(array_len, dtype=int)

    # Make a nested loop, where `i` is idx of tested starting point,
    # and `j` is test segment length.
    for i in range(array_len - 1):
        for j in range(2, array_len - i):
            # Fit 1d line through segment
            coef = np.polyfit(xarray[i:i+j+1], yarray[i:i+j+1], 1)
            if np.abs(coef[0]) < slope_threshold:
                segment_lengths[i] = int(j)

    longest_segment_start = np.argmax(segment_lengths)
    longest_segment_length = segment_lengths[longest_segment_start]
    return [longest_segment_start, longest_segment_length]


def _analyze_all_traces(df, trigger_name, slope_threshold=1.5):
    """
    Analyzes traces for flatness and generates a figure. Traces are grouped by bias and attenuation.

    Args:
        df: Dataframe associated with measurement
        trigger_name: Name of quantity on independent axis
        slope_threshold: Maximum absolute slope for a segment to be labeled flat (usually in decades/Volt)

    Returns:
        fig: The supplementary multitrace figure
        flat_segments: The flat regions found while generating this figure, returned so they can be included
                       in the analysis output.
        finite_flats: Similar to above but only contains entries in the event a flat segment was found. Also includes
                      the groupby key of these traces. This format is used to compile various analysis output.
    """

    # Graphics settings
    right_bar_xpos = 0.715

    # Create the figure
    fig, axs = plt.subplots(2, 1, sharex='all', height_ratios=[10, 1], squeeze=False, figsize=(6.40, 4.80))
    fig.subplots_adjust(wspace=0, hspace=0)
    fig.subplots_adjust(right=right_bar_xpos)

    # Define groupby. For now, this is fixed to bias and attenuation
    groupby = ['voltage_source_V', 'attenuation_dB']
    grouped = df.groupby(groupby)

    # Initialize list for flatness finder
    flat_segments = grouped.ngroups * [[np.nan, np.nan]]
    finite_flats = []

    # Iterate through applied bias voltages Note that the iteration is through a sorted array,
    # which ensures a consistent ordering in the `flat_segments` output arrays.
    for i, [key, df_sel] in enumerate(grouped):

        # Load data from current group
        threshold_vals = df_sel[trigger_name].values
        cr_vals = df_sel['count_rate_measured_cps'].values
        cr_vals_log = np.log10(cr_vals)

        # Find flat regions
        longest_start_idx, longest_length = _longest_near_constant_segment(threshold_vals,
                                                                           cr_vals_log,
                                                                           slope_threshold=slope_threshold)

        # Prepare string describing current group
        group_str = EngFormatter("V", places=1).format_data(key[0])
        group_str += ', ' + EngFormatter("dB", places=1).format_data(key[1])

        # If flat regions are found, append start idx and length to the `flat_segments` list
        if longest_length != 0:
            flat_segments[i] = [threshold_vals[longest_start_idx],
                                threshold_vals[longest_start_idx+longest_length - 1]]
            finite_flats.append([list(float(x) for x in key),
                                 threshold_vals[longest_start_idx],
                                 threshold_vals[longest_start_idx+longest_length - 1]])
            axs[0, 0].plot(threshold_vals[longest_start_idx:longest_start_idx+longest_length+1],
                           cr_vals[longest_start_idx:longest_start_idx+longest_length+1],
                           linewidth=7.5, alpha=0.500, color=f'C{i}', zorder=1)

            flat_start_str = EngFormatter("V", places=0).format_data(threshold_vals[longest_start_idx])
            flat_end_str = EngFormatter("V", places=0).format_data(threshold_vals[longest_start_idx+longest_length-1])
            legend_label = group_str + f'\nFlat: {flat_start_str}$\leftrightarrow${flat_end_str}'

        else:
            legend_label = f'{group_str}\nNo flat segments'

        # Top panel (log yscale)
        axs[0, 0].plot(threshold_vals, cr_vals, '-o', color=f'C{i}', zorder=2, markersize=4,
                       label=legend_label)
        axs[0, 0].set_yscale('log')
        axs[0, 0].set_ylabel('CPS')
        axs[0, 0].grid(zorder=0)
        axs[0, 0].set_axisbelow(True)

        # Bottom panel (linear yscale, in order to show zero)
        axs[1, 0].plot(threshold_vals, cr_vals, color=f'C{i}')
        axs[1, 0].plot(threshold_vals, cr_vals, '.', color=f'C{i}', markersize=10)
        axs[1, 0].set_ylim([0, axs[0, 0].get_ylim()[0]])
        axs[1, 0].set_yticks([0])
        axs[1, 0].set_yticks([0])
        axs[1, 0].axhline(0, zorder=-1, alpha=0.5, color='gray')
        axs[1, 0].set_xlabel(trigger_name)
        axs[1, 0].grid(zorder=0)
        axs[1, 0].set_axisbelow(True)
        axs[1, 0].xaxis.set_major_formatter(EngFormatter('V'))
        axs[1, 0].xaxis.set_major_locator(MaxNLocator(nbins=5))

    # Add legend
    handles, labels = axs[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='upper left',
               bbox_to_anchor=(right_bar_xpos, 0.880), labelspacing=0.750,
               prop={'size': 'x-small'})

    axs[0, 0].text(0.960, 0.970, f'slope_threshold = {slope_threshold}',
                   ha='right', va='top', size='small', transform=axs[0, 0].transAxes,
                   bbox={"fc": "white", "ec": "gray", "boxstyle": "round", "alpha": 0.8})

    plt.close()
    return [fig, flat_segments, finite_flats]


def _find_min_max_overlap(finite_flat_list):
    if not finite_flat_list:
        return (
            [np.nan, np.nan, np.nan, np.nan],  # Longest
            [np.nan, np.nan, np.nan, np.nan],  # Shortest
            [np.nan, np.nan, np.nan, np.nan]   # Overlap
        )

    # Longest duration
    longest = max(finite_flat_list, key=lambda x: x[2] - x[1])
    longest_name, longest_start, longest_end = longest[0], longest[1], longest[2]
    longest_duration = longest_end - longest_start

    # Shortest duration
    shortest = min(finite_flat_list, key=lambda x: x[2] - x[1])
    shortest_name, shortest_start, shortest_end = shortest[0], shortest[1], shortest[2]
    shortest_duration = shortest_end - shortest_start

    # Overlap calculation
    overlap_start = max(item[1] for item in finite_flat_list)
    overlap_end = min(item[2] for item in finite_flat_list)
    overlap_duration = overlap_end - overlap_start if overlap_start < overlap_end else np.nan

    # Check whether an overlap was found
    if np.isnan(overlap_duration):
        overlap_start, overlap_end, overlap_duration, overlap_center = np.nan, np.nan, np.nan, np.nan
    else:
        overlap_center = np.mean([overlap_start, overlap_end])

    return (
        [shortest_name, shortest_start, shortest_end, shortest_duration],
        [longest_name, longest_start, longest_end, longest_duration],
        [overlap_start, overlap_end, overlap_duration, overlap_center]
    )


def pnrd_cr_threshold_flat(
    measurement_id: int,
    slope_threshold: float = 1.5,
) -> AnalysisFunctionOutput:
    """
    This analysis function identifies flat regions of measured count rate as a function of threshold voltage.
    This is done by finding the largest continuous segment with a slope of absolute value smaller than
    `slope_threshold`.

    Args:
        measurement_id
        slope_threshold: Maximum absolute slope for a segment to be labeled flat (usually in decades/Volt)

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "any_flatness_found": bool,         # True if any flat segments were found, otherwise False.
                "traces_with_flatness_ratio"        # The ratio of number of traces with flatness found to the total
                                                    # number of traces.
                "flat_segments_start": List[float], # List of start voltages (in units of V) for the flat segment, if
                                                    # any. If there is no flat segment, the entry is NaN. The order is
                                                    # given by the `voltage_source_V` and `attenuation_dB` outputs.
                "flat_segments_end": List[float],   # Same as above, for end end voltages.
                "flat_segments_length": List[float],# Same as above, for flat segment length. Zero (not NaN) in the case
                                                    # of no flat segment.
                "min_flat_group": List[float],      # The groupby key (list of values for `voltage_source_V`,
                                                    # `attenuation_dB`)
                                                    # of the trace with shortest (but finite) flat segment.
                "min_flat_start": float,            # Start voltage of flat segment for trace with shortest flat
                                                    # segment.
                "min_flat_end": float,              # End voltage of flat segment for trace with shortest flat segment.
                "min_flat_length": float,           # Length of flat segment for trace with shortest flat segment.
                "max_flat_group": List[float],      # Same as above for trace with longest flat segment.
                "max_flat_start": float,            # Same as above for trace with longest flat segment.
                "max_flat_end": float,              # Same as above for trace with longest flat segment.
                "max_flat_length": float,           # Same as above for trace with longest flat segment.
                "overlap_flat_start": float,        # Start voltage of overlapping flat segment, defined as the voltage
                                                    # interval where all traces with finite flat segments are flat.
                "overlap_flat_end": float,          # End voltage of overlapping flat segment.
                "overlap_flat_length": float,       # Length of overlapping flat segment.
                "overlap_flat_center": float,       # Center voltage of overlapping flat segment.
                "voltage_source_V": list,           # The values of `voltage_source_V` for per-group outputs.
                "attenuation_dB": list,             # The values of `attenuation_dB` for per-group outputs.
            }

    Owner:
        Oscar Erlandsson (oerlandsson@psiquantum.com)
    """

    # Load measurement
    measurement = models.Measurement.query.get(measurement_id)
    df = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement)

    # Determine what key to use for threshold voltage
    trigger_name = next(name for name in ["counter_voltage_threshold",
                                          "counter_voltage_threshold_V",
                                          "scope_trigger_level_V"] if name in df.columns)

    # Perform data analysis
    mainfig, flat_segments, finite_flats = _analyze_all_traces(df,
                                                               trigger_name,
                                                               slope_threshold=slope_threshold)

    # Compute smallest, largest and overlapping flat segments
    fmin, fmax, foverlap = _find_min_max_overlap(finite_flats)

    # Add standard header
    mdata_str = metadata_header_str(metadata, measurement_id)
    title = mainfig.suptitle(mdata_str, fontfamily="monospace")
    title.set_fontsize(
        title.get_fontsize() * min(1, mainfig.get_window_extent().width / title.get_window_extent().width)
    )

    # Compute flat segment lengths. If no flat segments were found, start and end are NaNs and length is 0
    flat_segments_start, flat_segments_end = np.array(flat_segments).T
    flat_segments_length = flat_segments_end - flat_segments_start
    flat_segments_length = np.nan_to_num(flat_segments_length, nan=0.0)

    # Export groupby information
    groupby = ["voltage_source_V", "attenuation_dB"]
    grouped = df.groupby(groupby)
    bias_keys = [key[0] for key in grouped.groups.keys()]
    atten_keys = [key[1] for key in grouped.groups.keys()]

    # Compute ratio of traces with flat segments found
    number_of_traces_with_flatness = len(finite_flats)
    total_number_of_traces = grouped.ngroups
    traces_with_flatness_ratio = float(number_of_traces_with_flatness/total_number_of_traces)

    # Compute a bool FOM indicating whether any flat segments were found
    any_flatness_found = bool(finite_flats)

    # Compile table columns
    table_columns = [
        'flat_segments_start',
        'flat_segments_end',
        'flat_segments_length',
        'voltage_source_V',
        'attenuation_dB',
    ]

    # Prepare output dict
    # Extra logic in the below is to ensure compatability with Maskhub (no NaN, no numpy arrays, etc)
    output = {
        "any_flatness_found": any_flatness_found,
        "traces_with_flatness_ratio": traces_with_flatness_ratio,
        "flat_segments_start": [float(x) if not np.isnan(x) else None for x in flat_segments_start],
        "flat_segments_end": [float(x) if not np.isnan(x) else None for x in flat_segments_end],
        "flat_segments_length": [float(x) for x in flat_segments_length],
        "min_flat_group": fmin[0],
        "min_flat_start": float(fmin[1]),
        "min_flat_end": float(fmin[2]),
        "min_flat_length": float(fmin[3]),
        "max_flat_group": fmax[0],
        "max_flat_start": float(fmax[1]),
        "max_flat_end": float(fmax[2]),
        "max_flat_length": float(fmax[3]),
        "overlap_flat_start": float(foverlap[0]) if not np.isnan(foverlap[0]) else None,
        "overlap_flat_end": float(foverlap[1]) if not np.isnan(foverlap[1]) else None,
        "overlap_flat_length": float(foverlap[2]) if not np.isnan(foverlap[2]) else None,
        "overlap_flat_center": float(foverlap[3]) if not np.isnan(foverlap[3]) else None,
        "voltage_source_V": [float(x) for x in bias_keys],
        "attenuation_dB": [float(x) for x in atten_keys],
        "table_columns": table_columns,
    }

    return AnalysisFunctionOutput(
        output=output,
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        meta=metadata,
    )
