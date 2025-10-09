import numpy as np
from matplotlib.ticker import EngFormatter

# Note: Some flags currently not in use by `snspd_iv` - Could potentially be removed from here.

FLAG_CONFIG = {
    'MIN_DF_LENGTH': 10,
    'DEVICE_GROUP_EXCLUDE': ['electrical_pads'],
    'MIN_CURRENT_PTP': 2e-6,
    'MIN_R_AT_MAX_BIAS': 100,
    'ASYM_I_BIAS_MAX_RATIO': 2,
    'MIN_EXPECTED_R_RATIO': 0.25,
    'CHECK_R_AT_SMALL_BIAS': 5e-6,
    'MAX_R_AT_SMALL_BIAS': 1e3,
    'MIN_HYSTERESIS_PER_POINT': 1e-3,
    'ASYM_I_HS_TOLERANCE': 1.25,
    'ASYM_I_L_TOLERANCE': 1.25,
}


sweep_type_bias_label_dict = {
    'double_sided': ['pos_bias', 'neg_bias'],
    'single_sided_positive': ['pos_bias'],
    'single_sided_negative': ['neg_bias'],
}


def short_dataframe(analysis_state):
    df_len = len(analysis_state['df_downloaded'])
    if df_len < FLAG_CONFIG['MIN_DF_LENGTH']:
        analysis_state['flags'].append('SHORT_DATAFRAME')
        analysis_state['flag_messages']['SHORT_DATAFRAME'] = f'Full dataframe is only {df_len} rows long'


def non_device(analysis_state):
    dg = analysis_state['metadata']['device_group']
    if any(sub in dg for sub in FLAG_CONFIG['DEVICE_GROUP_EXCLUDE']):
        analysis_state['flags'].append('NON-DEVICE')
        analysis_state['flag_messages']['NON-DEVICE'] = f'Device group `{dg}` marked as ill-suited for analysis'


def small_currents(analysis_state):
    i_ptp = np.ptp(analysis_state['df_downloaded']['current_measure_A'].values)
    i_ptp_min = FLAG_CONFIG['MIN_CURRENT_PTP']
    if i_ptp < i_ptp_min:
        analysis_state['flags'].append('SMALL_CURRENTS')
        i_ptp_str = EngFormatter("A", places=0).format_data(i_ptp)
        i_ptp_min_str = EngFormatter("A", places=0).format_data(i_ptp_min)
        analysis_state['flag_messages']['SMALL_CURRENTS'] = (
            f'Measurement spans a current range of {i_ptp_str}.\n'
            f'Below {i_ptp_min_str} is considered ill-suited '
            'for analysis, likely indicating an open.'
        )

    return


def small_resistance_at_max_bias(analysis_state):
    # Process input
    df_az1, df_az2, df_tz1, df_tz2 = (analysis_state[key] for key in ('df_az1', 'df_az2', 'df_tz1', 'df_tz2'))

    # Flag check `SMALL_RESISTANCE_AT_MAX_BIAS`
    # Collect resistance values at max bias
    r_at_max_bias = [
        [df_az1['resistance_Ohm'].values[-1], 'Latch branch, Positive bias'],
        [df_az2['resistance_Ohm'].values[-1], 'Latch branch, Negative bias'],
        [df_tz1['resistance_Ohm'].values[-1], 'Hotspot branch, Negative bias'],
        [df_tz2['resistance_Ohm'].values[-1], 'Hotspot branch, Positive bias'],
    ]

    # Find max resistance
    min_r_pair = min(r_at_max_bias, key=lambda row: row[0])
    min_r = min_r_pair[0]

    # There is a possibilty of NaN here. Let auto-pass for now, suspect these cases will be caught by other checks
    if not np.isnan(min_r):
        min_r_str = EngFormatter("Ω", places=1).format_data(min_r)
        min_r_label = min_r_pair[1]

        # Check if condition is satisfied
        min_bias = FLAG_CONFIG['MIN_R_AT_MAX_BIAS']
        min_bias_str = EngFormatter("Ω", places=1).format_data(min_bias)
        if min_r < min_bias:
            analysis_state['flags'].append('SMALL_RESISTANCE_AT_MAX_BIAS')
            analysis_state['flag_messages']['SMALL_RESISTANCE_AT_MAX_BIAS'] = (
                f'Resistance at maximum applied bias was unexpectedly low (<{min_bias_str}).\n'
                f'Measurement has {min_r_str} at {min_r_label}'
            )

    return


def asym_i_bias(analysis_state):

    # Process input
    df_az1, df_az2, df_tz1, df_tz2 = (analysis_state[key] for key in ('df_az1', 'df_az2', 'df_tz1', 'df_tz2'))

    # Get currents at max bias
    i_at_max_bias_az = [df_az1.iloc[-1]['current_measure_A'],
                        df_az2.iloc[-1]['current_measure_A']]
    i_at_max_bias_tz = [df_tz1.iloc[0]['current_measure_A'],
                        df_tz2.iloc[0]['current_measure_A']]

    # Compute ratios
    ratio_az = np.abs(np.max(i_at_max_bias_az)/np.min(i_at_max_bias_az))
    ratio_tz = np.abs(np.max(i_at_max_bias_tz)/np.min(i_at_max_bias_tz))

    max_allowed_ratio = FLAG_CONFIG['ASYM_I_BIAS_MAX_RATIO']

    if (ratio_az > max_allowed_ratio) or (ratio_tz > max_allowed_ratio):
        analysis_state['flags'].append('ASYM_I_BIAS')
        analysis_state['flag_messages']['ASYM_I_BIAS'] = (
            f'There is a >{max_allowed_ratio} factor difference between measured currents on positive\n'
            'vs negative bias, indicating problematic data.'
        )

    return


def decreasing_r_with_increased_bias(analysis_state):

    # Process input
    df_az1, df_az2, df_tz1, df_tz2 = (analysis_state[key] for key in ('df_az1', 'df_az2', 'df_tz1', 'df_tz2'))

    # For each branch, compute ratio of data points that follows the expectation that resistance increases as a function
    # of bias
    rdiff_tz1 = np.diff(df_tz1['resistance_Ohm'].values)
    rdiff_exp_sign_ratio_tz1 = len(rdiff_tz1[rdiff_tz1 < 0]) / len(rdiff_tz1)
    rdiff_tz2 = np.diff(df_tz2['resistance_Ohm'].values)
    rdiff_exp_sign_ratio_tz2 = len(rdiff_tz2[rdiff_tz2 < 0]) / len(rdiff_tz2)
    rdiff_az1 = np.diff(df_az1['resistance_Ohm'].values)
    rdiff_exp_sign_ratio_az1 = len(rdiff_az1[rdiff_az1 > 0]) / len(rdiff_az1)
    rdiff_az2 = np.diff(df_az2['resistance_Ohm'].values)
    rdiff_exp_sign_ratio_az2 = len(rdiff_az2[rdiff_az2 > 0]) / len(rdiff_az2)

    # Collect the ratios in a descriptive table
    ratios = [
        [rdiff_exp_sign_ratio_az1, 'Latch branch, Positive bias'],
        [rdiff_exp_sign_ratio_az2, 'Latch branch, Negative bias'],
        [rdiff_exp_sign_ratio_tz1, 'Hotspot branch, Negative bias'],
        [rdiff_exp_sign_ratio_tz2, 'Hotspot branch, Positive bias'],
    ]

    # Find min ratio
    min_ratio_pair = min(ratios, key=lambda row: row[0])
    min_ratio = min_ratio_pair[0]
    min_ratio_label = min_ratio_pair[1]

    min_allowed_ratio = FLAG_CONFIG['MIN_EXPECTED_R_RATIO']
    ratio_unexpected = 1 - min_allowed_ratio
    if min_ratio < min_allowed_ratio:
        analysis_state['flags'].append('DECREASING_R_WITH_INCREASED_BIAS')
        analysis_state['flag_messages']['DECREASING_R_WITH_INCREASED_BIAS'] = (
            f'At least for [{min_ratio_label}], resistance is decreasing\n'
            f'as bias is increased, for more than {100*ratio_unexpected:.0f}% of data points, indicating\n'
            'problematic data.'
        )

    return


def large_r_at_small_bias(analysis_state):

    # Unpack input
    df_az1, df_az2, df_tz1, df_tz2 = (analysis_state[key] for key in ('df_az1', 'df_az2', 'df_tz1', 'df_tz2'))

    # Find resistance at a low bias current
    low_bias = FLAG_CONFIG['CHECK_R_AT_SMALL_BIAS']
    low_bias_str = EngFormatter("A", places=1).format_data(low_bias)
    index = np.abs(df_az1['current_measure_A'].values - low_bias).argmin()
    low_i_r_az1 = df_az1['resistance_Ohm'].values[index]
    index = np.abs(df_az2['current_measure_A'].values - low_bias).argmin()
    low_i_r_az2 = df_az2['resistance_Ohm'].values[index]

    # Collect resistances in a descriptive table
    resistances = [
        [low_i_r_az1, 'Positive bias'],
        [low_i_r_az2, 'Negative bias'],
    ]

    # It is possible that the low_i_r variables are NaN, if the measurement spans a small range of current.
    # For now, let these cases automatically pass this check
    if (not np.isnan(low_i_r_az1)) and (not np.isnan(low_i_r_az2)):
        # Print info text
        low_bias_r_str = [EngFormatter("Ω", places=1).format_data(r) for r in [low_i_r_az1, low_i_r_az2]]
        low_bias_info_str = f'$R$ at {low_bias_str}: {low_bias_r_str[0]}, {low_bias_r_str[1]}'
        analysis_state['info_text'].append(low_bias_info_str)

        # Find max resistance
        max_resistance_pair = max(resistances, key=lambda row: row[0])
        max_resistance = max_resistance_pair[0]
        max_resistance_str = EngFormatter("Ω", places=1).format_data(max_resistance)
        max_resistance_label = max_resistance_pair[1]
        max_allowed_r = FLAG_CONFIG['MAX_R_AT_SMALL_BIAS']
        max_allowed_r_str = EngFormatter("Ω", places=1).format_data(max_allowed_r)

        # Check flag condition
        if max_resistance > max_allowed_r:
            analysis_state['flags'].append('LARGE_R_AT_SMALL_BIAS')
            analysis_state['flag_messages']['LARGE_R_AT_SMALL_BIAS'] = (
                f'$R$ around {low_bias_str} is {max_resistance_str} ({max_resistance_label}), indicating\n'
                f'data ill-suited for analysis (threshold is {max_allowed_r_str}).'
            )

    return


def small_hysteresis(analysis_state):

    # Unpack input
    df_az1, df_az2, df_tz1, df_tz2 = (analysis_state[key] for key in ('df_az1', 'df_az2', 'df_tz1', 'df_tz2'))

    # Create reverse version of TZ DFs
    df_tz2_r = df_tz2[::-1]
    df_tz1_r = df_tz1[::-1]

    # Compute hysteresis per point
    hyst_pos_bias = df_tz2_r['voltage_snspd_measure_V'].values - df_az1['voltage_snspd_measure_V'].values
    hyst_pp_pos_bias = np.sum(hyst_pos_bias)/len(df_az1)
    hpp_neg_bias = df_tz1_r['voltage_snspd_measure_V'].values - df_az2['voltage_snspd_measure_V'].values
    hyst_pp_neg_bias = np.sum(hpp_neg_bias)/len(df_az2)

    # Show results
    hpp_pos_bias_str = EngFormatter("V", places=1).format_data(hyst_pp_pos_bias)
    hpp_neg_bias_str = EngFormatter("V", places=1).format_data(hyst_pp_neg_bias)
    analysis_state['info_text'].append(f'Hysteresis per point: {hpp_pos_bias_str}, {hpp_neg_bias_str}')

    # Collect HPP with descriptions
    hpps = [
        [hyst_pp_pos_bias, 'Positive bias'],
        [hyst_pp_neg_bias, 'Negative bias'],
    ]

    # Find max HPP
    max_hpp_pair = max(hpps, key=lambda row: row[0])
    max_hpp = max_hpp_pair[0]
    max_hpp_str = EngFormatter("V", places=1).format_data(max_hpp)
    max_hpp_label = max_hpp_pair[1]
    min_allowed_hpp = FLAG_CONFIG['MIN_HYSTERESIS_PER_POINT']
    min_allowed_hpp_str = EngFormatter("V", places=1).format_data(min_allowed_hpp)

    # Check if max HPP is lower than min allowed value, if so flag
    if max_hpp < min_allowed_hpp:
        analysis_state['flags'].append('SMALL_HYSTERESIS')
        analysis_state['flag_messages']['SMALL_HYSTERESIS'] = (
            f'Hysteresis per point is {max_hpp_str} ({max_hpp_label}), which is\nsmaller than threshold'
            f' ({min_allowed_hpp_str}), indicating data ill-suited for analysis.'
        )

    return


def no_switching(analysis_state):

    bias_labels = sweep_type_bias_label_dict[analysis_state['sweep_type']]
    for bias_label in bias_labels:
        bias_str = bias_label[:3].upper()
        masks_az = analysis_state[bias_label]['masks_az']
        if len(masks_az) == 1:
            analysis_state['flags'].append(f'NO_SWITCHING_{bias_str}')
    return


def main_latch_not_largest(analysis_state):
    bias_labels = sweep_type_bias_label_dict[analysis_state['sweep_type']]
    for bias_label in bias_labels:
        bias_str = bias_label[:3].upper()
        # This test is only applicable if switching was found
        if f'NO_SWITCHING_{bias_str}' not in analysis_state['flags']:
            delta_R_mainlatch = analysis_state[bias_label]['delta_R_mainlatch']
            delta_R_max = analysis_state[bias_label]['delta_r_az'].max()
            if delta_R_mainlatch != delta_R_max:
                analysis_state['flags'].append(f'MAIN_LATCH_NOT_LARGEST_{bias_str}')


def main_latch_not_first(analysis_state):
    bias_labels = sweep_type_bias_label_dict[analysis_state['sweep_type']]
    for bias_label in bias_labels:
        bias_str = bias_label[:3].upper()
        # This test is only applicable if switching was found
        if f'NO_SWITCHING_{bias_str}' not in analysis_state['flags']:
            main_latch_mask_idx = analysis_state[bias_label]['main_latch_mask_idx']
            if main_latch_mask_idx != 1:
                analysis_state['flags'].append(f'MAIN_LATCH_NOT_FIRST_{bias_str}')


def asym_i_hs(analysis_state):
    i_hs_thresh_pos = analysis_state['pos_bias']['ihs_thresh']
    i_hs_thresh_neg = analysis_state['neg_bias']['ihs_thresh']
    i_hs_threshs = [i_hs_thresh_pos, i_hs_thresh_neg]
    tolerance = FLAG_CONFIG['ASYM_I_HS_TOLERANCE']
    if np.max(i_hs_threshs) / np.min(i_hs_threshs) > tolerance:
        analysis_state['flags'].append('ASYM_I_HS_THRESH')


def asym_i_latch(analysis_state):
    i_latch_main_pos = analysis_state['pos_bias']['i_latch_main']
    i_latch_main_neg = analysis_state['neg_bias']['i_latch_main']
    i_latchs = [i_latch_main_pos, i_latch_main_neg]
    tolerance = FLAG_CONFIG['ASYM_I_HS_TOLERANCE']
    if np.max(i_latchs) / np.min(i_latchs) > tolerance:
        analysis_state['flags'].append('ASYM_I_LATCH_MAIN')
