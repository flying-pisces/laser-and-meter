# author: Marco Eppenberger
# date: 02/19/2025
# (c) PsiQuantum, 2025


#
# Optical Packaging Data Analysis
#

from enum import Enum
from typing import Tuple

from matplotlib import pyplot as plt
import matplotlib.patheffects as path_effects
import numpy as np
import pandas as pd
import seaborn as sns
import pytz

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.run.optpkg_f2c_attach_extraction import find_keys_in_dicts, retrieve_sorted_optical_path_objects
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


class CryostatSystemStates(str, Enum):
    CheckingForLeaks = 'CheckingForLeaks'
    CleaningVacuumLines = 'CleaningVacuumLines'
    PullingVacuum = 'PullingVacuum'
    CoolingDown = 'CoolingDown'
    AcquiringTarget = 'AcquiringTarget'
    StableAtTarget = 'StableAtTarget'
    WarmingUp = 'WarmingUp'
    Ready = 'Ready'


def add_median_labels(ax: plt.Axes, fmt: str = ".3f") -> None:
    """Add text labels to the median lines of a seaborn boxplot.

    Args:
        ax: plt.Axes, e.g. the return value of sns.boxplot()
        fmt: format string for the median value

    source: https://stackoverflow.com/questions/38649501/labeling-boxplot-in-seaborn-with-median-value
    """
    lines = ax.get_lines()
    boxes = [c for c in ax.get_children() if "Patch" in str(c)]
    start = 4
    if not boxes:  # seaborn v0.13 => fill=False => no patches => +1 line
        boxes = [c for c in ax.get_lines() if len(c.get_xdata()) == 5]
        start += 1
    lines_per_box = len(lines) // len(boxes)
    for median in lines[start::lines_per_box]:
        x, y = (data.mean() for data in median.get_data())
        # choose value depending on horizontal or vertical plot orientation
        value = x if len(set(median.get_xdata())) == 1 else y
        text = ax.text(x, y, f'{value:{fmt}}', ha='center', va='bottom', color='white')
        # create median-colored border around white text for contrast
        text.set_path_effects([
            path_effects.Stroke(linewidth=3, foreground=median.get_color()),
            path_effects.Normal(),
        ])


def data_prep_single_trace(raw_df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.Timestamp]:
    """Cleans and prepares data from a single measurement trace. Deletes unnecessary columns,
    converts power units from mW to dBm, and identifies room temperature transmission that later
    serve as reference values.
    """

    df = raw_df.copy()

    #
    # data format cleanup
    #

    # make sure the recorded data points are in ascending in time
    df['time[unixTime, sec]'] = pd.to_datetime(df['time[unixTime, sec]'], unit='s', utc=True)
    df.dropna(subset=['time[unixTime, sec]'], inplace=True)
    df = df.sort_values(by='time[unixTime, sec]').reset_index(drop=True)

    # extract starting time -> this is the timestamp for our measurement
    timestamp = df['time[unixTime, sec]'].iloc[0].astimezone(pytz.timezone('US/Pacific'))

    #  calculate the timestamp in hours from start of cycling
    df['timedelta_h'] = (df['time[unixTime, sec]'] - df.loc[0]['time[unixTime, sec]']).astype('timedelta64[s]').dt.total_seconds() / 3600

    # we're doing the cycle numbering on our own -> a cycle always starts at the start of the cooldown process
    # cycle count starts with -1 for every sample taken before the first cooldown
    start_cooldowns_idxs = df[
        (df['system_state'] == CryostatSystemStates.CoolingDown) & (df['system_state'].shift(1) != CryostatSystemStates.CoolingDown)
    ].index.to_numpy()
    df['cycle_count'] = np.sum(np.less_equal(start_cooldowns_idxs[:, None], np.arange(len(df))), axis=0) - 1

    # calculate the timedelta within a cycle
    df['timedelta_in_cycle_h'] = 0.0
    for cycle_index in df['cycle_count'].unique():
        row_mask = df['cycle_count'] == cycle_index
        df.loc[row_mask, 'timedelta_in_cycle_h'] = df.loc[row_mask, 'timedelta_h'] - df.loc[row_mask, 'timedelta_h'].iloc[0]

    # cleanup column names
    df.rename(columns={'time[unixTime, sec]': 'timestamp', 'platform_temp[K]': 'dut_temp_K'}, inplace=True)
    try:
        del df['user1_temp[K]']
    except KeyError:
        pass

    # the DUT columns have names depending on DUT and/or optical path - make them constant
    colnames = df.columns
    dut_max_cols = set(c for c in colnames if '_max[mw]' in c.lower() and 'ref_max' not in c)
    if len(dut_max_cols) != 1:
        raise ValueError('Expected data column ending in _max[mW] not unique in dataframe. Cannot continue.')
    dut_max_col = dut_max_cols.pop()
    dut_min_cols = set(c for c in colnames if '_min[mw]' in c.lower() and 'ref_min' not in c)
    if len(dut_min_cols) != 1:
        raise ValueError('Expected data column ending in _min[mW] not unique in dataframe. Cannot continue.')
    dut_min_col = dut_min_cols.pop()
    df.rename(columns={dut_max_col: 'dut_max[mW]', dut_min_col: 'dut_min[mW]'}, inplace=True)

    # convert units from mW to dBm
    colnames = df.columns
    power_col_names = ['dut_max[mW]', 'dut_min[mW]', 'ref_max[mW]', 'ref_min[mW]']
    for pc in power_col_names:
        if pc not in colnames:
            raise ValueError(f'Expected data column {pc} not found in dataframe. Cannot continue.')
        if pc.endswith("[mW]"):
            new_col_name = pc[:-4] + "_dBm"
        else:
            raise ValueError(f"Data column {pc} does not contain mW unit string. Cannot continue.")
        df[new_col_name] = 10 * np.log10(df[pc])
        del df[pc]

    #
    # data normalization
    #
    data_normalized = df.copy()

    # take out reference fiber to neutralize change in laser power
    data_normalized['dut_max_dBm'] = data_normalized['dut_max_dBm'] - data_normalized['ref_max_dBm']
    data_normalized['dut_min_dBm'] = data_normalized['dut_min_dBm'] - data_normalized['ref_max_dBm']

    # normalization to best point in trace
    data_normalized['norm_dut_best_dBm'] = data_normalized['dut_max_dBm'].max()
    data_normalized['norm_ref_best_dBm'] = data_normalized['ref_max_dBm'].max()

    # normalization to room temperature transmission value at the end of each cycle
    data_normalized['norm_dut_rt_cycle_end_dBm'] = 0.0
    data_normalized['norm_ref_rt_cycle_end_dBm'] = 0.0

    for cycle_index in data_normalized['cycle_count'].unique():
        row_mask = data_normalized['cycle_count'] == cycle_index
        subdf = data_normalized[row_mask]

        # to find the room temperature values at end of each cycle, lets find the last index of the warmup state
        # everything after is room temp
        last_warmup_idxs = subdf[
            (subdf['system_state'].shift(1) == CryostatSystemStates.WarmingUp) & (subdf['system_state'] != CryostatSystemStates.WarmingUp)
        ].index.to_numpy() - 1
        if len(last_warmup_idxs) == 0:
            last_warmup_idx = subdf.index.min() - 1
        elif len(last_warmup_idxs) == 1:
            last_warmup_idx = last_warmup_idxs[0]
        else:
            raise ValueError('Found multiple warmup cycles in a single indicated cycle! Cannot continue.')

        # to find the average room temperatue transmission, lets get all room temp cryo states after the last warmup in the cycle
        all_rt_rows = subdf[(subdf.index > last_warmup_idx) & (subdf['system_state'].isin([
            CryostatSystemStates.CheckingForLeaks,
            CryostatSystemStates.Ready,
            CryostatSystemStates.CleaningVacuumLines,
            CryostatSystemStates.PullingVacuum
        ]))]

        data_normalized.loc[row_mask, 'norm_dut_rt_cycle_end_dBm'] = all_rt_rows['dut_max_dBm'].mean()
        data_normalized.loc[row_mask, 'norm_ref_rt_cycle_end_dBm'] = all_rt_rows['ref_max_dBm'].mean()

    # normalization to room temperature tranmission value at the start of each cycle
    # we simply take the transmission value at the end of the previous cycle
    data_normalized['norm_dut_rt_cycle_start_dBm'] = 0.0
    data_normalized['norm_ref_rt_cycle_start_dBm'] = 0.0

    all_cycle_indices = data_normalized['cycle_count'].unique()
    for cycle_index in all_cycle_indices:
        prev_cycle_index = cycle_index - 1
        if prev_cycle_index not in all_cycle_indices:
            prev_cycle_index = min(all_cycle_indices)
        data_normalized.loc[data_normalized['cycle_count'] == cycle_index, 'norm_dut_rt_cycle_start_dBm'] \
            = data_normalized.loc[data_normalized['cycle_count'] == prev_cycle_index, 'norm_dut_rt_cycle_end_dBm'].iloc[0]
        data_normalized.loc[data_normalized['cycle_count'] == cycle_index, 'norm_ref_rt_cycle_start_dBm'] \
            = data_normalized.loc[data_normalized['cycle_count'] == prev_cycle_index, 'norm_ref_rt_cycle_end_dBm'].iloc[0]

    # finally, get the average room temperature at start of cryo cycling
    data_normalized['norm_dut_rt_start_dBm'] = data_normalized['norm_dut_rt_cycle_start_dBm'].iloc[0]
    data_normalized['norm_ref_rt_start_dBm'] = data_normalized['norm_ref_rt_cycle_start_dBm'].iloc[0]

    return data_normalized, timestamp


def analyze_transmission_per_cycle(
            norm_df: pd.DataFrame,
            temp_at_cryo_K: float = 5.0,
            is_single_interface: bool = False
        ) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Calculates the differences between room temperature and cryo transmissions, takes care
    of single-facet calculation and derives statistics for the excess loss per cryo-cycle.
    """

    # we define ever datapoint that is below temp_at_cryo_K as "at cryo"
    at_cryo = norm_df[norm_df['dut_temp_K'] < temp_at_cryo_K].copy()

    if len(at_cryo) == 0:
        raise ValueError(f'Analyzed cryo-cycling trace has no samples at temperature < {temp_at_cryo_K:.3f}K. '
                         'Cannot continue. Set at-cryo temperature higher?')

    # transmission values through a single interface, e.g. in the FAU-to-FAU case, are good as is and do not need
    # to be divided by two for per-facet info
    if is_single_interface:
        facet_divider = 1.0
    else:
        facet_divider = 2.0

    # let's normalize to the first room temperature transmission measured
    at_cryo['max_single_facet_trans_dB'] = (at_cryo['dut_max_dBm'] - at_cryo['norm_dut_rt_start_dBm']) / facet_divider

    # lets find the room-temp transmissions between the cycles
    room_temps_per_cycle = at_cryo[
            ['cycle_count', 'norm_dut_rt_cycle_start_dBm', 'norm_dut_rt_cycle_end_dBm', 'norm_dut_rt_start_dBm']
        ].drop_duplicates()
    room_temps_per_cycle['Tfacet_rt_start_dB'] \
        = (room_temps_per_cycle['norm_dut_rt_cycle_start_dBm'] - room_temps_per_cycle['norm_dut_rt_start_dBm']) / facet_divider
    room_temps_per_cycle['Tfacet_rt_end_dB'] \
        = (room_temps_per_cycle['norm_dut_rt_cycle_end_dBm'] - room_temps_per_cycle['norm_dut_rt_start_dBm']) / facet_divider
    del room_temps_per_cycle['norm_dut_rt_cycle_start_dBm']
    del room_temps_per_cycle['norm_dut_rt_cycle_end_dBm']
    del room_temps_per_cycle['norm_dut_rt_start_dBm']

    # since there are many datapoints, we only save the statistical description of each cryo cycle
    cycle_statistics = at_cryo.groupby('cycle_count')['max_single_facet_trans_dB'].describe()

    # let's rename the column names used by describe() to be more expressive
    cycle_statistics.rename(columns={'count': 'sample_count'}, inplace=True)
    for c in list(cycle_statistics.columns):
        if 'count' in c:
            continue
        cycle_statistics.rename(columns={c: f'Tfacet_cryo_{c}_dB'}, inplace=True)

    # finally, we also save the room temperature transmissions before and after each cryo cycle
    cycle_statistics = cycle_statistics.merge(right=room_temps_per_cycle, how='left', left_on='cycle_count', right_on='cycle_count')

    return cycle_statistics, at_cryo


def optpkg_cryo_cycling_extraction(
    run_id: int,
    temp_at_cryo_K: float = 6.5
) -> AnalysisFunctionOutput:
    """
    This analysis function calculates statistics of the change in optical transmission through a DUT
    at different temperatures. Input to this analysis function is a run containing temperature and optical
    power time-traces. After normalization, the function statistically evaluates the change in transmission
    between the room-temperature transmission before the first cooldown and at-cryo transmission at every
    cryo cycle.

    The unfolded and folded time-traces as well as the hystereses are supplied as supplementary plots. The
    derived statistics are illustrated with a boxplot.

    Args:
        run_id (int): run ID which includes all measurements from one cryo-cycling
        temp_at_cryo_K (float): Every sample taken at or below this platform temperature counts as at cryo

    Raises:
        ValueError: if given analysis parameters are out of allowed range
        ValueError: if any inconsistency in the data or metadata is detected between the measurements in the run

    Returns:
        The change in transmission between room temperature and cryo-temperature, statistically evaluated for every
        cryo cycle.

        The :code:`meta` fields are specified as follows: ::

            {
                'warnings': List[str],                  # warnings from algorithm execution, observe these carefully!
                'run_id': int,                          # id of the run analysed
                'measurement_ids': List[int],           # list of measurement IDs evaluated
            }

        The :code:`output` field is a dict-of-lists representing a dataframe/table - every row contains statistics
        of one cryo-cycle per optical path ::

            {
                'measurement_id': int,         # maskhub IDs of measurement resulting in this row of statistics
                'timestamp': str,              # timestamp when the cryo-cycling run was executed
                'operator': str,               # name of operator executing measurement
                'jira_ticket': str,            # measurement request identifier for this cryo-cycling run
                'cycle_count': int,            # index of cryo-cycle, starts at 0
                'sample_count': int,           # number of transmission measurements at cryo temperature
                'Tfacet_cryo_mean_dB': float,  # change in transmission RT -> cryo: mean
                'Tfacet_cryo_std_dB': float,   # change in transmission RT -> cryo: std deviations
                'Tfacet_cryo_min_dB': float,   # change in transmission RT -> cryo: minimum value
                'Tfacet_cryo_25%_dB': float,   # change in transmission RT -> cryo: 25-th percentile
                'Tfacet_cryo_50%_dB': float,   # change in transmission RT -> cryo: median
                'Tfacet_cryo_75%_dB': float,   # change in transmission RT -> cryo: 75-th percentile
                'Tfacet_cryo_max_dB': float,   # change in transmission RT -> cryo: maximum value
                'Tfacet_rt_start_dB': float,   # change in before-cooldown RT transmission
                'Tfacet_rt_end_dB': float,     # change in after-cooldown RT transmission
            }
    """

    # return values
    global_outputs = {}
    global_meta = {"warnings": []}

    #
    # parameter checks
    #

    if (temp_at_cryo_K < 0.0):
        raise ValueError("Parameter temp_at_cryo_K must be non-negative float!")

    #
    # global meta-data gathering
    #

    # run info
    run = models.db.session.get(models.Run, run_id)
    if run is None:
        raise ValueError(f"Run #{run_id} does not exist. Cannot continue.")
    global_meta["run_id"] = run_id

    # pre-filter measurements
    relevant_cc_measurements = []
    for measurement in run.measurements:

        if measurement.is_bad:
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} as it is flagged as bad.")
            continue

        # regard only traces of type Cryo Cycling
        if measurement.type != "Cryo Cycling":
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id} for for cryo cycling analysis because of wrong type.")
            continue

        # access subassembly info
        if measurement.subassembly_id is None:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id}: does not have a subassembly associated. Ignoring "
                "measurement for cryo cycling analysis."
            )
            continue

        # access optical path
        if measurement.optical_path_id is None:
            global_meta["warnings"].append(
                f"Measurement #{measurement.id}: does not have an optical path associated. Ignoring "
                "measurement for cryo cycling analysis."
            )
            continue

        relevant_cc_measurements.append(measurement)

    if not relevant_cc_measurements:
        raise ValueError(
            f"Did not find any good measurements of type Cryo Cycling with correct packaging steps in run #{run_id}."
        )

    #
    # per-facet data evaluation
    #

    # analyse associated measurements
    data_prep_dfs = {}
    stats_dfs = {}
    at_cryo_dfs = {}
    for measurement in sorted(relevant_cc_measurements, key=lambda m: m.id):

        # get timestamp
        try:
            timestamp_from_meta_str = measurement.test_meta['test_run']['end_time_UTC']
            timestamp_from_meta = pd.to_datetime(timestamp_from_meta_str, utc=True, format='%Y%m%d_%H%M%S%f') \
                .astimezone(pytz.timezone('US/Pacific'))
        except (KeyError, ValueError) as e:
            global_meta["warnings"].append(
                f"Cannot determine time stamp from metadata of measurement #{measurement.id}: {str(e)}. Reading from data."
            )
            timestamp_from_meta = None

        # get operator
        this_operator_set = set(find_keys_in_dicts([measurement.test_meta], ('test_conditions', 'TestMethod', 'operator_name')))
        if this_operator_set:
            this_operator = this_operator_set.pop()
        else:
            this_operator = None

        # get Jira ticket
        this_jira_ticket_set = set(find_keys_in_dicts([measurement.test_meta], ('test_conditions', 'TestMethod', 'JIRA_ticket_number')))
        if this_jira_ticket_set:
            this_jira_ticket = this_jira_ticket_set.pop()
        else:
            this_jira_ticket = None

        # we need to know the optical path to decide if we need to divide by 2 or not to get the "single facet" value
        sorted_op_segments, sorted_fibers, _, _ = retrieve_sorted_optical_path_objects(measurement.optical_path_id)

        # make sure we have at least one fiber in the op
        if len(sorted_fibers) < 1:
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id}: no fibers in optical path. Cannot continue.")
            continue
        this_fiber_channel = sorted_fibers[0].channel

        # load data
        df = measurement_to_dataframe(measurement)

        # go through dataprep step
        normalized_df, timestamp_from_data = data_prep_single_trace(df)
        normalized_df['measurement_id'] = measurement.id
        normalized_df['subassembly_nr'] = measurement.subassembly.container_name
        normalized_df['optical_path_name'] = measurement.optical_path.name
        normalized_df['FAU_channel'] = this_fiber_channel
        normalized_df['timestamp'] = timestamp_from_meta if timestamp_from_meta is not None else timestamp_from_data
        normalized_df['operator'] = this_operator
        normalized_df['jira_ticket'] = this_jira_ticket
        data_prep_dfs[measurement.id] = normalized_df

        # analyze cryo-cycle statistics
        stats_df, at_cryo = analyze_transmission_per_cycle(norm_df=normalized_df,
                                                           temp_at_cryo_K=temp_at_cryo_K,
                                                           is_single_interface=len(sorted_op_segments) < 4)

        # check if calculation succeeded - if not, raise warning and skip this measurement for statistical evaluation
        tfacet_columns = [col for col in stats_df.columns if "Tfacet_" in col]
        na_mask = stats_df[tfacet_columns].isna().any(axis=1)
        if na_mask.any():
            global_meta["warnings"].append(f"Ignoring measurement #{measurement.id}: statistical evaluation resulted in NaNs, "
                                           "check raw data for correctness.")
            continue

        # stats_df contains the output dataframes with all cycle statistics - we also populate other metadata
        stats_df['measurement_id'] = measurement.id
        stats_df['subassembly_nr'] = measurement.subassembly.container_name
        stats_df['optical_path_name'] = measurement.optical_path.name
        stats_df['FAU_channel'] = this_fiber_channel
        stats_df['timestamp'] = timestamp_from_meta if timestamp_from_meta is not None else timestamp_from_data
        stats_df['operator'] = this_operator
        stats_df['jira_ticket'] = this_jira_ticket
        stats_dfs[measurement.id] = stats_df

        # this df is only for making the main output boxplot, and does not get saved anywhere else
        at_cryo['measurement_id'] = measurement.id
        at_cryo['subassembly_nr'] = measurement.subassembly.container_name
        at_cryo['optical_path_name'] = measurement.optical_path.name
        at_cryo['FAU_channel'] = this_fiber_channel
        at_cryo['timestamp'] = timestamp_from_meta if timestamp_from_meta is not None else timestamp_from_data
        at_cryo['operator'] = this_operator
        at_cryo['jira_ticket'] = this_jira_ticket
        at_cryo_dfs[measurement.id] = at_cryo

    # check assumptions: all measurements share the same reference
    for refvecname in ['ref_max_dBm', 'ref_min_dBm']:
        all_ref_stats = [(mid, ndf[refvecname].to_numpy()) for mid, ndf in data_prep_dfs.items()]
        min_length = min(len(ref) for _, ref in all_ref_stats)
        all_ref_stats = [(mid, ref[:min_length]) for mid, ref in all_ref_stats]
        for mid, ref in all_ref_stats[1:]:
            np.testing.assert_allclose(
                all_ref_stats[0][1],
                ref,
                err_msg=f'Measurement {all_ref_stats[0][0]} and {mid} do not share the same reference data.'
            )

    # check assumptions: all measurements have the same amount of cycles
    all_cycle_counts = []
    for mid, ndf in data_prep_dfs.items():
        Ncycles = len(ndf['cycle_count'].unique())
        all_cycle_counts.append((mid, Ncycles))

    if len(set([t[1] for t in all_cycle_counts])) != 1:
        raise ValueError(f'At least one measurement has a different cycle count than the others. '
                         f'Meas ids and cycle counts: {str(all_cycle_counts)}. Cannot continue.')

    #
    # plotting
    #

    sup_plots = {}
    all_data_preps = pd.concat(data_prep_dfs.values())
    all_data_preps.sort_values(by=['jira_ticket', 'subassembly_nr', 'FAU_channel', 'cycle_count'], inplace=True, ignore_index=True)
    all_cryos = pd.concat(at_cryo_dfs.values())
    all_cryos.sort_values(by=['jira_ticket', 'subassembly_nr', 'FAU_channel', 'cycle_count'], inplace=True, ignore_index=True)

    #
    # create supplementary plot: folded cryo-cycle
    #

    for (build_name, jira_ticket, operator_name), subdf in all_data_preps.groupby(['subassembly_nr', 'jira_ticket', 'operator']):

        N_paths = len(subdf['optical_path_name'].unique())
        fig, ax = plt.subplots(
            1 + N_paths,
            2,
            figsize=(12, 2 * (1 + N_paths)),
            sharex='col',
            sharey='row',
            tight_layout=True,
            gridspec_kw={'width_ratios': (2, 1)})
        ax = np.atleast_2d(ax)

        lhandles = []
        for plot_idx, ((fau_channel, op_name), subsubdf) in enumerate(subdf.groupby(['FAU_channel', 'optical_path_name'])):

            for cycle_index, one_cycle_df in subsubdf.groupby('cycle_count'):

                if cycle_index < 0:
                    continue

                if plot_idx == 0:
                    lh, = ax[0, 0].plot(one_cycle_df['timedelta_in_cycle_h'], one_cycle_df['dut_temp_K'], label=f'cycle {cycle_index:d}')
                    lhandles.append(lh)

                ax[plot_idx + 1, 0].plot(one_cycle_df['timedelta_in_cycle_h'],
                                         one_cycle_df['dut_max_dBm'] - one_cycle_df['norm_dut_rt_cycle_start_dBm'])
                ax[plot_idx + 1, 1].plot(one_cycle_df['dut_temp_K'],
                                         one_cycle_df['dut_max_dBm'] - one_cycle_df['norm_dut_rt_cycle_start_dBm'])

            ax[plot_idx + 1, 0].set_ylabel('$\Delta$T full path [dB]')
            ax[plot_idx + 1, 0].axhline(0, color='k', ls='--')
            ax[plot_idx + 1, 0].text(
                0.01,
                0.05,
                'normalized to average TE transmission at RT at start of cycle',
                transform=ax[plot_idx + 1, 0].transAxes,
                va='bottom',
                ha='left',
                color='gray')
            ax[plot_idx + 1, 0].text(
                0.99,
                0.05,
                'TE reference subtracted',
                transform=ax[plot_idx + 1, 0].transAxes,
                va='bottom',
                ha='right',
                color='gray')
            ax[plot_idx + 1, 0].set_title(f'FAU Channel {fau_channel}: {op_name}')

        ax[0,  0].set_ylabel('DUT temperature [K]')

        ax[0, 1].axis('off')
        ax[0, 1].legend(handles=lhandles, ncol=2, loc='center', frameon=False)
        ax[plot_idx + 1, 0].set_xlabel('time since cycle start [h]')
        ax[plot_idx + 1, 1].set_xlabel('DUT temp. [K]')

        ax[1, 1].set_title('temp-loss hystereses')

        ax[0, 0].set_title(f'Folded Time Series of Cryo Cycling of Build {build_name} for Ticket {jira_ticket} by {operator_name}')

        sup_plots[f'{build_name}_folded'] = matplotlib_fig_to_png(fig=fig)

    #
    # create supplementary plot: UN-folded cryo-cycle
    #

    for (build_name, jira_ticket, operator_name), subdf in all_data_preps.groupby(['subassembly_nr', 'jira_ticket', 'operator']):

        N_paths = len(subdf['optical_path_name'].unique())
        fig, ax = plt.subplots(2 + N_paths, 1, figsize=(12, 2 * (2 + N_paths)), sharex='col', sharey='row', tight_layout=True)
        ax = np.atleast_1d(ax)

        for plot_idx, ((fau_channel, op_name), subsubdf) in enumerate(subdf.groupby(['FAU_channel', 'optical_path_name'])):

            if plot_idx == 0:
                ax[0].plot(subsubdf['timedelta_h'], subsubdf['dut_temp_K'])
                ax[0].set_ylabel('temp. [K]')

            ax[plot_idx+1].axhline(0, color='k', ls='--')
            ax[plot_idx+1].plot(subsubdf['timedelta_h'], subsubdf['dut_max_dBm'] - subsubdf['norm_dut_rt_start_dBm'])
            ax[plot_idx+1].plot(subsubdf['timedelta_h'], subsubdf['dut_min_dBm'] - subsubdf['norm_dut_rt_start_dBm'])
            ax[plot_idx+1].text(
                0.01,
                0.05,
                'normalized to average TE transmission before first cooldown',
                transform=ax[plot_idx+1].transAxes,
                va='bottom',
                ha='left',
                color='gray')
            ax[plot_idx+1].text(
                0.99,
                0.05,
                'TE reference subtracted',
                transform=ax[plot_idx+1].transAxes,
                va='bottom',
                ha='right',
                color='gray')

            ax[plot_idx+1].set_ylabel('$\Delta$T full path [dB]')
            ax[plot_idx+1].set_title(f'FAU Channel {fau_channel}: {op_name}')

            if plot_idx == 0:
                ax[N_paths+1].axhline(0, color='k', ls='--')
                ax[N_paths+1].plot(subsubdf['timedelta_h'], subsubdf['ref_max_dBm'] - subsubdf['norm_ref_rt_start_dBm'], label='TE')
                ax[N_paths+1].plot(subsubdf['timedelta_h'], subsubdf['ref_min_dBm'] - subsubdf['norm_ref_rt_start_dBm'], label='TM')
                ax[N_paths+1].text(
                    0.01,
                    0.05,
                    'normalized to average TE transmission before first cooldown',
                    transform=ax[N_paths+1].transAxes,
                    va='bottom',
                    ha='left',
                    color='gray')
                ax[N_paths+1].set_ylabel('$\Delta$T full path [dB]')
                ax[N_paths+1].set_title('reference transmission')
                ax[N_paths+1].set_xlabel('time [h]')
                ax[N_paths+1].legend(ncol=2, loc='lower right')

        ax[0].set_title(f'Time Series of Cryo Cycling of Build {build_name} for Ticket {jira_ticket} by {operator_name}')

        sup_plots[f'{build_name}_unfolded'] = matplotlib_fig_to_png(fig=fig)

    #
    # create summary plot: boxplot with the different cryo-cycles
    #

    N_subplots = len(all_cryos['subassembly_nr'].unique())
    fig, ax = plt.subplots(nrows=1, ncols=N_subplots, figsize=(6.4, 4.8))
    ax = np.atleast_1d(ax)

    for plot_idx, (build_name, subdf) in enumerate(all_cryos.groupby('subassembly_nr')):

        plot_subdf = subdf.copy()
        plot_subdf['fau_channel_str'] = 'Fiber ' + plot_subdf['FAU_channel'].astype(str)

        sns.boxplot(data=plot_subdf, y='max_single_facet_trans_dB', hue='fau_channel_str', x='cycle_count', ax=ax[plot_idx])
        add_median_labels(ax[plot_idx], fmt='.3f')

        ax[plot_idx].axhline(0.0, color='k', ls='--')

        ax[plot_idx].set_xlabel('cryo cycle')
        ax[plot_idx].set_ylabel('$\Delta$T single facet [dB]')
        ax[plot_idx].text(
            0.01,
            0.99,
            'average TE transmission before first cooldown',
            transform=ax[plot_idx].transAxes,
            va='top',
            ha='left',
            color='gray')

        legend = ax[plot_idx].get_legend()
        legend.set_title('')
        legend.set_loc('center left')
        legend.set(bbox_to_anchor=(1.0, 0.5))

        ax[plot_idx].set_title(f'Cryo Cycling of {build_name} - Run #{run_id:d}')

    #
    # output statistics formatting for MaskHub compatibility
    #

    output_df = pd.concat(stats_dfs.values())

    if len(output_df) < 1:
        raise ValueError(f"No measurements in run #{run_id} elgible for cryo cycling data extraction. Cannot continue.")

    # post processing
    del output_df['subassembly_nr']
    del output_df['optical_path_name']
    del output_df['FAU_channel']
    output_df["timestamp"] = output_df["timestamp"].min()  # start of experiment time is start of the first measurement
    output_df["timestamp"] = output_df["timestamp"].astype(str)  # make it JSON serializeable

    # save results to outputs
    global_outputs.update(output_df.replace(np.nan, None).to_dict(orient="list"))
    global_meta["measurement_ids"] = output_df["measurement_id"].unique().tolist()

    #
    # assemble output
    #

    return AnalysisFunctionOutput(
        output=global_outputs,
        meta=global_meta,
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots=sup_plots,
        run_id=run_id,
    )
