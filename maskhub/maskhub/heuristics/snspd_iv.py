import pandas as pd

from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe


def snspd_iv(measurement, open_i_thresh=5e-7, rgood=25, rbad1=100, rbad2=1000, rbad3=1000000):
    """Check the superconducting resistance of a SNSPD"""
    # Initialize the optional output variables
    r_sc = None
    rsquare = None
    intercept = None
    i_switching_pos = None
    i_switching_neg = None
    i_switching = None

    device_id, data_df = _import_data(measurement)
    is_open = _check_open(data_df, open_i_thresh)
    if not is_open:
        (
            r_sc,
            rsquare,
            intercept,
            i_switching_pos,
            i_switching_neg,
            i_switching,
        ) = _get_resistance(data_df)
        success, r_sc_mapping = _get_mapping(r_sc, rgood, rbad1, rbad2, rbad3)
    else:
        success = False
        r_sc_mapping = 4

    meta = {
        "device_id": device_id,
        "resistance_sc": r_sc,
        "resistance_mapping": r_sc_mapping,
        "linear_fit_r_square": rsquare,
        "linear_fit_intercept": intercept,
        "i_switching_pos": i_switching_pos,
        "i_switching_neg": i_switching_neg,
        "i_switching": i_switching,
    }

    return dict(success=success, meta=meta)


def _import_data(measurement):
    """Import data from database and put it in a dataframe."""
    data_df = measurement_to_dataframe(measurement)
    device_id = measurement.test_meta.get("test_run", {}).get("device_id") if measurement.test_meta else None
    return device_id, data_df


def _check_open(df, open_criterion):
    """Determine whether a device is open or not.
    If open, the current will be very low."""
    df2 = df[(df["voltage_snspd_measure_V"] < 0.1) & (df["voltage_snspd_measure_V"] > -0.1)]
    i_range = df2["current_measure_A"].max() - df2["current_measure_A"].min()
    if i_range < open_criterion:
        is_open = True
    else:
        is_open = False
    return is_open


def _get_resistance(df):
    """Calculate the superconducting resistance."""
    from scipy import stats

    zero_ind = df[df["voltage_source_V"] == 0].index
    df["v_diff"] = df["voltage_snspd_measure_V"].diff()
    df["v_jump"] = df["v_diff"].abs() > 0.01

    df_sc_upper = df.iloc[zero_ind[0] : zero_ind[1]]
    try:
        v_jump_ind_upper = df_sc_upper[df_sc_upper["v_jump"] == True].index[0]  # noqa
        df_sc_upper = df.iloc[zero_ind[0] : v_jump_ind_upper]
    except IndexError:
        pass

    df_sc_lower = df.iloc[zero_ind[1] :]
    try:
        v_jump_ind_lower = df_sc_lower[df_sc_lower["v_jump"] == True].index[0]  # noqa
        df_sc_lower = df.iloc[zero_ind[1] : v_jump_ind_lower]
    except IndexError:
        pass

    df_sc = pd.concat([df_sc_upper, df_sc_lower], ignore_index=True)

    # Linear regression
    res = stats.linregress(df_sc["current_measure_A"], df_sc["voltage_snspd_measure_V"])
    resistance = res.slope
    r_square = res.rvalue**2
    intercept = res.intercept

    i_switching_pos = max(df_sc["current_measure_A"])
    i_switching_neg = min(df_sc["current_measure_A"])
    i_switching = 0.5 * (i_switching_pos - i_switching_neg)

    return (
        resistance,
        r_square,
        intercept,
        i_switching_pos,
        i_switching_neg,
        i_switching,
    )


def _get_mapping(resistance, res_good, res1_th, res2_th, res3_th):
    """Given the resistance, determine the mapping category."""
    success = False
    if resistance < res_good:
        r_sc_mapping = 0
        success = True
    elif res_good <= resistance < res1_th:
        r_sc_mapping = 1
    elif res1_th <= resistance < res2_th:
        r_sc_mapping = 2
    elif res2_th <= resistance < res3_th:
        r_sc_mapping = 3
    else:
        r_sc_mapping = 4

    return success, r_sc_mapping
