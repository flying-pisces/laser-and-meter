from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png, matplotlib_fig_dict_to_png_dict
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    extract_common_metadata,
)
import pandas as pd
import numpy as np
from uncertainties import correlated_values
from uncertainties import unumpy as unp
from scipy.optimize import curve_fit
import colorcet as cc

import matplotlib.pyplot as plt

def _piecewise_function(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon=1e-10):
    """
    Piecewise function that differs for positive and negative x values

    For x >= 0: y = A*sin(B_p*|x|^n_p + C) + A + D
    For x < 0:  y = A*sin(-B_n*|x|^n_n + C) + A + D

    This ensures continuity at x=0 where both equations give: y = A*sin(C) + D
    """
    D = (1 - 2 * A - 2 * epsilon) * (1 / (1 + np.exp(-D_))) + epsilon

    y = np.zeros_like(x)
    mask_pos = x >= 0
    mask_neg = x < 0

    # Positive x values
    y[mask_pos] = A * np.sin(B_p * np.abs(x[mask_pos])**n_p + C) + A + D

    # Negative x values
    y[mask_neg] = A * np.sin(-B_n * np.abs(x[mask_neg])**n_n + C) + A + D

    return y


def _piecewise_function_2ch(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon=1e-10):
    """
    Returns both through and cross power concatenated to fit them together.
    """
    return np.concatenate(
        [
            _piecewise_function(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon),
            1 - _piecewise_function(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon)
        ]
    )


def _piecewise_function_dBm(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon=1e-10):
    """
    dB scale of the piecewise function.
    """
    return 10 * np.log10(_piecewise_function(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon))


def _piecewise_function_dBm_2ch(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon=1e-10):
    """
    dB scale of the piecewise function.
    """
    return 10 * np.log10(_piecewise_function_2ch(x, A, B_p, B_n, n_p, n_n, C, D_, epsilon))


# def _exponential_function(x, a, b, c):
#     return a * np.exp(-b * x) + c


# def _invpower_function(x, a, b, c):
#     return a * x**(-b) + c


def full_optical_iv(
    measurement_id: int,
    epsilon: float = 1e-10,
):
    """
    Full optical IV analysis.
    Combine 4 optical i/o combinations to deembed grating coupler response.
    Mirror-stitch top and bottom heater measurements to fit push-pull data together.
    The fitting function is a piecewise function given by

    .. math::
        T_\\mathrm{through}(P>0) = A \\sin(B_p |x|^n_p + C) + A + D \\\\
        T_\\mathrm{cross}(P<0) = A \\sin(-B_n |x|^n_n + C) + A + D

    Note that :math:`A, C` and :math:`D` are optically determined and are common for both heaters,
    while :math:`B_p, B_n, n_p` and :math:`n_n` are heater-dependent.

    Args:
        measurement_id (int): Measurement ID
        cell_name (str): Cell name

    Returns:
        The :code:`output` and :code:`meta` fields are specified as follows:

        :code:`output`: ::

            {
                "p_pi_mW": float,  # P_π obtained from transmission power fitting, in mW
                "p_pi_mW_std": float,  # Standard deviation of P_π
                "p_set_mW": float,  # Set power obtained from transmission power fitting where the cross power is at minimum, in mW
                "p_set_mW_std": float,  # Standard deviation of P_set
                "p_switch_mW": float,  # Switch power obtained from transmission power fitting where the through power is at minimum, in mW
                "p_switch_mW_std": float,  # Standard deviation of P_switch
                "active_extinction_ratio_bar": float,  # Active extinction ratio for bar transmission channel, in dB
                "active_extinction_ratio_bar_std": float,  # Standard deviation of active extinction ratio for bar transmission channel
                "active_extinction_ratio_cross": float,  # Active extinction ratio for cross transmission channel, in dB
                "active_extinction_ratio_cross_std": float,  # Standard deviation of active extinction ratio for cross transmission channel
                "crosstalk_extinction_ratio": float,  # Crosstalk extinction ratio, (obtained at through maximum, cross minimum), in dB
                "crosstalk_extinction_ratio_std": float,  # Standard deviation of crosstalk extinction ratio
                "i_pi_mA": float,  # Current at P_π, in mA
                "i_set_mA": float,  # Current at P_set, in mA
                "i_switch_mA": float,  # Current at P_switch, in mA
                "drdp_slope": float,  # Slope of the marginal resistance vs power curve
                "resistance_zero_bias_ohm": float,  # Resistance at zero bias, in ohm
                "fit_parameters": list[float],  # Fitting parameters
                "fit_r_squared": float,  # R-squared of the fit
            }

        :code:`meta`: ::

            {
                "execution_flags": list[str], # List of flags
                "associated_measurement_ids": list[int], # List of measurement IDs that are associated with the given measurement
                "analyzed_tuner": str, # "top" or "bottom" indicating which heater is analyzed
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """

    analysis_state = {
        "measurement_id": measurement_id,
        "args": {"epsilon": epsilon},
        "data": {},
        "result": {},
        "info": {},
        "flags": [],
    }

    _query_associated_measurements(analysis_state)

    _stitch_push_pull_data(analysis_state)

    _pivot_data(analysis_state)

    _deembed_optical_iv(analysis_state)

    _fit_optical_iv_data(analysis_state)

    _analyze_electrical_iv(analysis_state)

    _generate_output(analysis_state)

    _generate_summary_plot(analysis_state)

    _generate_supplementary_plots(analysis_state)

    return AnalysisFunctionOutput(
        output=analysis_state['result']['output'],
        meta=analysis_state['result']['meta'],
        summary_plot=matplotlib_fig_to_png(analysis_state['result']['summary_plot']),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state['result']['supplementary_plots']),
        measurement_id=measurement_id,
    )


def _format_df(df: pd.DataFrame):
    """
    Formatting measurement dataframe.
    """
    df.rename(columns={"power": "electrical_power_mW", "optical_power_W": "optical_power_mW"}, inplace=True)
    df.electrical_power_mW *= 1000  # watt to mW
    df.sort_values(by="electrical_power_mW", ascending=True, inplace=True)
    df.reset_index(drop=True, inplace=True)
    df.loc[df['electrical_power_mW'] < 0, 'electrical_power_mW'] = 0
    df['resistance_ohm'] = df['voltage_V_2wire'] / df['current_A_source']
    df[['force_hi', 'force_lo']] = df[['force_hi', 'force_lo']].map(lambda x: int(x[0]))

    return df


def _query_associated_measurements(analysis_state: dict):
    """
    Query all associated measurements.
    All optical i/o combinations (4) and two heaters (2) are required (8 in total).
    """

    measurement = models.Measurement.query.get(analysis_state['measurement_id'])
    die_id = measurement.die_id
    cell_name = measurement.device.cell.name
    run_id = measurement.run_id

    query = (
        models.Measurement.query
        .join(models.Die)
        .join(models.Wafer)
        .join(models.Run)
        .join(models.Device)
        .join(models.Cell)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Die.id == die_id)
        .filter(models.Cell.name == cell_name)
        .filter(models.Run.id == run_id)
        .filter(models.Measurement.type.in_(["Optical IV", "OpticalIV"]))
        .filter(models.Measurement.is_bad.is_(False))
        .with_entities(
            models.Die.id.label("die_id"),
            models.Die.x.label("die_x"),
            models.Die.y.label("die_y"),
            models.Measurement.id.label("measurement_id"),
            models.Measurement.type.label("measurement_type"),
            models.Measurement.timestamp.label("measurement_timestamp"),
            models.DeviceGroup.name.label("device_group_name"),
            models.Cell.name.label("cell_name"),
            models.Measurement.test_meta,
            models.Wafer.name.label("wafer_name"),
        )
    )

    query_df = pd.DataFrame(query.all())

    measurement_ids = [int(query_df.iloc[i].measurement_id) for i in range(len(query_df))]
    dfs = pd.concat([_format_df(measurement_to_dataframe(mid)) for mid in measurement_ids])

    # assert that there are 2 heater measurements
    grouped_df = dfs.groupby(['force_hi', 'force_lo'])
    assert len(grouped_df) == 2, f"Expected 2 force pad combinations but found {len(grouped_df)}. Check force pad combinations."

    # assert that heater measurements have 4 optical port combinations
    for force_pads, force_pad_df in grouped_df:
        optical_groups = force_pad_df.groupby(['optical_in', 'optical_out'])
        assert len(optical_groups) == 4, (
            f"Expected 4 optical port combinations but found {len(optical_groups)} "
            f"for force pads {force_pads}. Check optical port combinations."
        )

    analysis_state['measurement'] = measurement
    analysis_state['info']['associated_measurement_ids'] = measurement_ids
    analysis_state['data']['df_combined'] = dfs
    analysis_state['data']['df_main'] = _format_df(
        measurement_to_dataframe(analysis_state['measurement_id'])
    )
    analysis_state['info']['metadata'] = extract_common_metadata(measurement, extended_search=True)


def _stitch_push_pull_data(analysis_state: dict):
    """
    Stitch push-pull (top and bottom heaters) data.
    Flip the sign of the electrical power for the bottom (based on force_hi, force_lo port number) heater.
    """
    dfs = analysis_state['data']['df_combined']
    df_grouped = dfs.groupby(['force_hi', 'force_lo'])

    keys = [key for key, _ in df_grouped]
    push_pull_df = [df for _, df in df_grouped]
    push_pull_df[1]['electrical_power_mW'] *= -1

    dfs = pd.concat(push_pull_df)
    analysis_state['data']['df_stitched'] = dfs.sort_values(by=['optical_in', 'optical_out', 'electrical_power_mW']).reset_index(drop=True)

    df_main = analysis_state['data']['df_main']

    # determine which heater is analyzed
    analysis_state['info']['which_tuner'] = (
        "top" if (df_main[['force_hi', 'force_lo']].iloc[0] == keys[0]).all() else "bottom"
    )


def _pivot_data(analysis_state: dict):
    """
    Pivot data.
    """
    dfs = [df for _, df in analysis_state['data']['df_stitched'].groupby(['optical_in', 'optical_out'])]

    # interpolate data on the same electrical_power_mW grid
    ep_grid = dfs[0]['electrical_power_mW'].values
    v_grid = np.interp(ep_grid, dfs[0]['electrical_power_mW'], dfs[0]['voltage_V_2wire'])
    i_grid = np.interp(ep_grid, dfs[0]['electrical_power_mW'], dfs[0]['current_A_source'])
    for df in dfs[1:]:
        df['optical_power_mW'] = np.interp(ep_grid, df['electrical_power_mW'], df['optical_power_mW'])
        df['current_A_source'] = i_grid
        df['voltage_V_2wire'] = v_grid
        df['electrical_power_mW'] = ep_grid

    df_pivoted = pd.concat(dfs).pivot_table(
        # index='electrical_power_mW',
        index=['electrical_power_mW', 'current_A_source','voltage_V_2wire'],
        columns=['optical_in', 'optical_out'],
        values='optical_power_mW',
        aggfunc='mean'
    )
    df_pivoted.columns = [f"optical_power_mW_{in_}_{out_}" for in_, out_ in df_pivoted.columns]

    df_pivoted = df_pivoted.reset_index()
    df_pivoted['resistance_ohm'] = df_pivoted['voltage_V_2wire'] / df_pivoted['current_A_source']
    df_pivoted['dR_dP'] = np.gradient(df_pivoted['resistance_ohm'], df_pivoted['electrical_power_mW'])

    mask = (
        (df_pivoted['optical_power_mW_1_3'] > 1e-10) &
        (df_pivoted['optical_power_mW_1_4'] > 1e-10) &
        (df_pivoted['optical_power_mW_2_3'] > 1e-10) &
        (df_pivoted['optical_power_mW_2_4'] > 1e-10)
    )
    df_pivoted = df_pivoted[mask]

    analysis_state['data']['df_pivoted'] = df_pivoted.dropna()


def _deembed_optical_iv(analysis_state: dict):
    """
    Deembed optical IV data.
    """
    data = analysis_state['data']['df_pivoted']
    ss = data['optical_power_mW_1_3'] * data['optical_power_mW_2_4'] / (data['optical_power_mW_1_4'] * data['optical_power_mW_2_3'])
    data['T_bar'] = 1 / (1 + np.sqrt(ss))
    data['T_cross'] = 1 - data['T_bar']


def _fit_optical_iv_data(analysis_state: dict):
    """
    Fit data.
    Use linear-scale piecewise function to fit the data.
    Run second fitting using dB-scale piecewise function with linear-scale fit parameters as initial guess.
    """
    data = analysis_state['data']['df_pivoted']
    x_data = data['electrical_power_mW']
    y_data = data['T_bar']

    eps = analysis_state['args']['epsilon']
    initial_guess = analysis_state['args'].get('initial_guess', None)
    if initial_guess is None:
        initial_guess = [0.5 - eps, 0.135, 0.135, 1.05, 1.05, 1.5, 0.0]

    bounds = analysis_state['args'].get('bounds', None)
    if bounds is None:
        lower_bounds = [0, 6e-3, 6e-3, 0.5, 0.5, 0, -100]
        upper_bounds = [0.5 - eps, 6, 6, 2.0, 2.0,  2 * np.pi, 100]
        bounds = (lower_bounds, upper_bounds)

    popt, pcov = curve_fit(
        lambda x, *params: _piecewise_function(x, *params, epsilon=eps),
        x_data,
        y_data,
        p0=initial_guess,
        bounds=bounds,
        method='trf',
        maxfev=50000,
    )

    # dB-scale fit, capturing extinction ratio better
    popt, pcov = curve_fit(
        lambda x, *params: _piecewise_function_dBm_2ch(x, *params, epsilon=eps),
        x_data,
        np.concatenate([10 * np.log10(y_data), 10 * np.log10(1 - y_data)]),
        p0=popt,
        bounds=bounds,
        method='trf',
        maxfev=50000,
    )

    analysis_state['result']['upopt'] = correlated_values(popt, pcov)
    analysis_state['result']['popt'] = popt
    analysis_state['result']['pcov'] = pcov
    r2 = 1 - np.sum((y_data - _piecewise_function(x_data, *popt, epsilon=eps))**2) / np.sum((y_data - np.mean(y_data))**2)
    analysis_state['result']['fit_r2'] = r2

    if r2 < 0.99:
        analysis_state['flags'].append("BAD_FIT")


def _analyze_electrical_iv(analysis_state: dict):
    """
    Analyze electrical IV data (supplementary plots).
    """
    data = analysis_state['data']['df_pivoted']
    if analysis_state['info']['which_tuner'] == 'top':
        mask = data['electrical_power_mW'] > 0
    else:
        mask = data['electrical_power_mW'] < 0
    data = data[mask]
    data.loc[:, 'electrical_power_mW'] = data['electrical_power_mW'].abs()
    data = data.sort_values(by='electrical_power_mW')

    # electrical IV
    voltage = data['voltage_V_2wire']
    current = data['current_A_source'] * 1e3
    ppoly_iv = np.polyfit(voltage, current, 2)
    analysis_state['result']['iv_fit_params'] = [float(val) for val in ppoly_iv]

    # R vs electrical power
    power = data['electrical_power_mW']
    resistance = data['resistance_ohm']
    ppoly_nl = np.polyfit(power, resistance, 1)
    analysis_state['result']['rp_fit_params'] = [float(val) for val in ppoly_nl]


def _generate_output(analysis_state: dict):
    """
    Generate output.
    """
    data = analysis_state['data']['df_pivoted']
    drdp = analysis_state['result']['rp_fit_params'][0]
    resistance_zero_bias = analysis_state['result']['rp_fit_params'][1]
    upopt = analysis_state['result']['upopt']
    a, b_p, b_n, n_p, n_n, c, d_ = upopt
    eps = analysis_state['args']['epsilon']
    d = (1 - 2 * a - 2 * eps) * (1 / (1 + unp.exp(-d_))) + eps

    # optical performances
    aer_b = 10 * unp.log10((2 * a + d) / d)
    aer_x = 10 * unp.log10((1 - d) / (1 - 2 * a - d))
    cer = 10 * unp.log10((2 * a + d) / (1 - 2 * a - d))

    # tuner performance
    if analysis_state['info']['which_tuner'] == 'top':
        p_set = (
            ((np.pi / 2 - c) / b_p) ** (1 / n_p) if c < np.pi/2 else
            -((c - np.pi / 2) / b_n) ** (1 / n_n)
        )
        b, n = (b_p, n_p)
        ppi = (np.pi / b) ** (1 / n)
        p_switch = ((3 * np.pi / 2 - c) / b) ** (1 / n)

        i_set = np.interp(p_set.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3
        if ppi.nominal_value > max(data['electrical_power_mW']):
            analysis_state['flags'].append("I_PI_EXTRAPOLATED")
            ipi = np.sqrt(ppi.nominal_value * 1e-3 / (drdp * ppi.nominal_value + resistance_zero_bias)) * 1e3
        else:
            ipi = np.interp(ppi.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3
        if p_switch.nominal_value > max(data['electrical_power_mW']):
            analysis_state['flags'].append("I_SWITCH_EXTRAPOLATED")
            i_switch = np.sqrt(p_switch.nominal_value * 1e-3 / (drdp * p_switch.nominal_value + resistance_zero_bias)) * 1e3
        else:
            i_switch = np.interp(p_switch.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3

    elif analysis_state['info']['which_tuner'] == 'bottom':
        p_set = (
            -((np.pi / 2 - c) / b_p) ** (1 / n_p) if c < np.pi/2 else
            ((c - np.pi / 2) / b_n) ** (1 / n_n)
        )
        b, n = (b_n, n_n)
        ppi = (np.pi / b) ** (1 / n)
        p_switch = ((np.pi / 2 + c) / b) ** (1 / n)

        i_set = np.interp(-p_set.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3
        if -ppi.nominal_value < min(data['electrical_power_mW']):
            analysis_state['flags'].append("I_PI_EXTRAPOLATED")
            ipi = np.sqrt(-ppi.nominal_value * 1e-3 / (drdp * ppi.nominal_value + resistance_zero_bias)) * 1e3
        else:
            ipi = np.interp(-ppi.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3
        if -p_switch.nominal_value < min(data['electrical_power_mW']):
            analysis_state['flags'].append("I_SWITCH_EXTRAPOLATED")
            i_switch = np.sqrt(-p_switch.nominal_value * 1e-3 / (drdp * p_switch.nominal_value + resistance_zero_bias)) * 1e3
        else:
            i_switch = np.interp(-p_switch.nominal_value, data['electrical_power_mW'], data['current_A_source']) * 1e3

    else:
        raise ValueError("Invalid tuner type")

    output = {
        "p_pi_mW": float(ppi.nominal_value),
        "p_pi_mW_std": float(ppi.std_dev),
        "p_set_mW": float(p_set.nominal_value),
        "p_set_mW_std": float(p_set.std_dev),
        "p_switch_mW": float(p_switch.nominal_value),
        "p_switch_mW_std": float(p_switch.std_dev),
        "active_extinction_ratio_bar": float(aer_b.nominal_value),
        "active_extinction_ratio_bar_std": float(aer_b.std_dev),
        "active_extinction_ratio_cross": float(aer_x.nominal_value),
        "active_extinction_ratio_cross_std": float(aer_x.std_dev),
        "crosstalk_extinction_ratio": float(cer.nominal_value),
        "crosstalk_extinction_ratio_std": float(cer.std_dev),
        "i_pi_mA": float(ipi),
        "i_set_mA": float(i_set),
        "i_switch_mA": float(i_switch),
        "drdp_slope": float(drdp),
        "resistance_zero_bias_ohm": float(resistance_zero_bias),
        "fit_parameters": [float(val) for val in analysis_state['result']['popt']],
        "fit_r_squared": float(analysis_state['result']['fit_r2']),
        "iv_fit_param": analysis_state['result']['iv_fit_params'],
        "resistance_vs_power_fit_params": analysis_state['result']['rp_fit_params'],
    }

    meta = {
        "execution_flags": analysis_state['flags'],
        "associated_measurement_ids": analysis_state['info']['associated_measurement_ids'],
        "analyzed_tuner": analysis_state['info']['which_tuner'],

    }

    analysis_state['result']['output'] = output
    analysis_state['result']['meta'] = meta


def _generate_summary_plot(analysis_state: dict):
    measurement = analysis_state['measurement']
    data = analysis_state['data']['df_pivoted']

    fig = plt.figure(figsize=(6, 4.5))
    plt.plot(
        data['electrical_power_mW'],
        10*np.log10(data['T_bar']),
        'o', color=cc.glasbey_hv[0], label='through', alpha=0.3, zorder=2
    )
    plt.plot(
        data['electrical_power_mW'],
        10*np.log10(1 - data['T_bar']),
        'o', color=cc.glasbey_hv[3], label='cross', alpha=0.3, zorder=2
    )
    fit_dom = np.linspace(data['electrical_power_mW'].min(), data['electrical_power_mW'].max(), 2001)
    plt.plot(
        fit_dom,
        _piecewise_function_dBm(fit_dom, *analysis_state['result']['popt']),
        color="navy", label='through fit'
    )
    plt.plot(
        fit_dom,
        10*np.log10(1 - _piecewise_function(fit_dom, *analysis_state['result']['popt'])),
        color="green", label='cross fit'
    )

    popt = analysis_state['result']['popt']
    a, d_ = popt[0], popt[6]
    eps = analysis_state['args']['epsilon']
    d = (1 - 2 * a - 2 * eps) * (1 / (1 + unp.exp(-d_))) + eps

    p_set = analysis_state['result']['output']['p_set_mW']
    p_set *= -1 if analysis_state['info']['which_tuner'] == 'bottom' else 1
    p_switch = analysis_state['result']['output']['p_switch_mW']
    p_switch *= -1 if analysis_state['info']['which_tuner'] == 'bottom' else 1

    plt.axhline(y=10*np.log10(2*a + d), linestyle='--', color=cc.glasbey_hv[0], zorder=1)
    plt.axhline(y=10*np.log10(1 - 2*a - d), linestyle='--', color=cc.glasbey_hv[3], zorder=1)
    plt.axhline(y=10*np.log10(d), linestyle='--', color=cc.glasbey_hv[0], zorder=1)
    plt.axhline(y=10*np.log10(1 - d), linestyle='--', color=cc.glasbey_hv[3], zorder=1)
    plt.axvline(x=p_set, linestyle='--', color='k', zorder=1, alpha=0.5)
    plt.scatter(p_set, 10*np.log10(2*a + d), marker='x', color='red', label='set', zorder=3)
    plt.scatter(p_set, 10*np.log10(1 - 2*a - d), marker='x', color='red', zorder=3)
    plt.axvline(x=p_switch, linestyle='--', color='k', zorder=1, alpha=0.5)
    plt.scatter(p_switch, 10*np.log10(d), marker='o', color='red', label='switch', zorder=3)
    plt.scatter(p_switch, 10*np.log10(1 - d), marker='o', color='red', zorder=3)
    plt.legend()
    plt.grid()
    plt.xlabel('Electrical Power (mW)')
    plt.ylabel('Transmission (dB)')
    title = (
        f"Full Optical IV on #{analysis_state['measurement_id']}\n"
        f"Device: {measurement.device.cell.name}, {analysis_state['info']['which_tuner'].upper()} tuner\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    plt.title(title)
    plt.tight_layout()
    plt.close()

    analysis_state['result']['summary_plot'] = fig


def _generate_supplementary_plots(analysis_state: dict):
    measurement = analysis_state['measurement']
    data = analysis_state['data']['df_pivoted']
    p_set = analysis_state['result']['output']['p_set_mW']
    p_switch = analysis_state['result']['output']['p_switch_mW']

    if analysis_state['info']['which_tuner'] == 'top':
        mask = data['electrical_power_mW'] > 0
    else:
        mask = data['electrical_power_mW'] < 0
    data = data[mask]
    data.loc[:, 'electrical_power_mW'] = data['electrical_power_mW'].abs()
    data = data.sort_values(by='electrical_power_mW')

    # Electrical IV analysis
    fig0, ax0 = plt.subplots(figsize=(6, 4.5))
    voltage = data['voltage_V_2wire']
    current = data['current_A_source'] * 1e3
    ax0.plot(voltage, current, 'k.-', label='data')
    ppoly_iv = analysis_state['result']['iv_fit_params']
    ax0.plot(voltage, np.polyval(ppoly_iv, voltage), color=cc.glasbey_hv[0], label='quadratic fit')
    ax0.grid()
    ax0.set_xlabel('Voltage (V)')
    ax0.set_ylabel('Current (mA)')
    ax0.legend()
    title0 = (
        f"Electrical IV (full_optical_iv on #{analysis_state['measurement_id']})\n"
        f"Device: {measurement.device.cell.name}, {analysis_state['info']['which_tuner'].upper()} tuner\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    ax0.set_title(title0)
    fig0.tight_layout()
    plt.close()

    # Resistance vs power
    fig1, ax1 = plt.subplots(figsize=(6, 4.5))
    slope, intercept = analysis_state['result']['rp_fit_params']
    ax1.plot(data['electrical_power_mW'], data['resistance_ohm'], 'k.-', label='data')
    ax1.plot(data['electrical_power_mW'], slope * data['electrical_power_mW'] + intercept, color=cc.glasbey_hv[0], label='linear fit')
    if p_set > 0:
        ax1.scatter(
            p_set, np.interp(p_set, data['electrical_power_mW'], data['resistance_ohm']),
            marker='x', color='red', label='set', zorder=3
        )
        ax1.annotate(
            f'({p_set:.3f}, {np.interp(p_set, data["electrical_power_mW"], data["resistance_ohm"]):.3f})',
            xy=(p_set, np.interp(p_set, data['electrical_power_mW'], data['resistance_ohm'])),
            xytext=(10, 10), textcoords='offset points'
        )
    ax1.scatter(
        p_switch, np.interp(p_switch, data['electrical_power_mW'], data['resistance_ohm']),
        marker='o', color='red', label='switch', zorder=3
    )
    ax1.annotate(
        f'({p_switch:.3f}, {np.interp(p_switch, data["electrical_power_mW"], data["resistance_ohm"]):.3f})',
        xy=(p_switch, np.interp(p_switch, data['electrical_power_mW'], data['resistance_ohm'])),
        xytext=(10, 10), textcoords='offset points'
    )
    ax1.grid()
    ax1.set_xlabel('Electrical Power (mW)')
    ax1.set_ylabel('Resistance (Ohm)')
    title1 = (
        f"Resistance (full_optical_iv on #{analysis_state['measurement_id']})\n"
        f"Device: {measurement.device.cell.name}\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    ax1.set_title(title1)
    ax1.legend()
    fig1.tight_layout()
    plt.close()

    # Resistor Nonlinearity
    fig2, ax2 = plt.subplots(figsize=(6, 4.5))
    mask = data['electrical_power_mW'] > 0.5
    ax2.plot(data['electrical_power_mW'][mask], data['dR_dP'][mask], 'k.-', label='dR/dP')
    ax2.grid()
    ax2.set_xlabel('Electrical Power (mW)')
    ax2.set_ylabel('dR/dP (Ohm/mW)')
    ax2.legend()
    title2 = (
        f"Resistor Nonlinearity (full_optical_iv on #{analysis_state['measurement_id']})\n"
        f"Device: {measurement.device.cell.name}, {analysis_state['info']['which_tuner'].upper()} tuner\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    ax2.set_title(title2)
    fig2.tight_layout()
    plt.close()

    fit_params = analysis_state['result']['output']['fit_parameters']
    data_pivoted = analysis_state['data']['df_pivoted']
    linear_fit_residual = data_pivoted['T_bar'] - _piecewise_function(data_pivoted['electrical_power_mW'], *fit_params)

    # Linear fit residual
    fig3, ax3 = plt.subplots(figsize=(6, 4.5))
    ax3.plot(analysis_state['data']['df_pivoted']['electrical_power_mW'], linear_fit_residual, 'k-', label='linear fit residual')
    leg3 = ax3.legend()
    leg3.set_zorder(3)
    ax3.grid()
    ax3.set_xlabel('Electrical Power (mW)')
    ax3.set_ylabel('Transmission fit residual')
    title3 = (
        f"Linear fit residual (full_optical_iv on #{analysis_state['measurement_id']})\n"
        f"Device: {measurement.device.cell.name}, {analysis_state['info']['which_tuner'].upper()} tuner\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    ax3.set_title(title3)
    fig2.tight_layout()
    plt.close()

    # Current vs power
    fig4, ax4 = plt.subplots(figsize=(6, 4.5))
    ax4.plot(data['electrical_power_mW'], data['current_A_source'] * 1e3, 'k.-', label='data')
    ax4.plot(
        data['electrical_power_mW'],
        np.sqrt(data['electrical_power_mW'] * 1e-3 / (slope * data['electrical_power_mW'] + intercept)) * 1e3,
        '-', color=cc.glasbey_hv[0],
        label='fit $\sqrt{\\frac{P}{aP+b}}$'
    )
    if p_set > 0:
        ax4.scatter(
            p_set, np.interp(p_set, data['electrical_power_mW'], data['current_A_source']) * 1e3,
            marker='x', color='red', label='set', zorder=3
        )
        ax4.annotate(
            f'({p_set:.3f}, {np.interp(p_set, data["electrical_power_mW"], data["current_A_source"]) * 1e3:.3f})',
            xy=(p_set, np.interp(p_set, data['electrical_power_mW'], data['current_A_source']) * 1e3),
            xytext=(10, 10), textcoords='offset points'
        )
    ax4.scatter(
        p_switch, np.interp(p_switch, data['electrical_power_mW'], data['current_A_source']) * 1e3,
        marker='o', color='red', label='switch', zorder=3
    )
    ax4.annotate(
        f'({p_switch:.3f}, {np.interp(p_switch, data["electrical_power_mW"], data["current_A_source"]) * 1e3:.3f})',
        xy=(p_switch, np.interp(p_switch, data['electrical_power_mW'], data['current_A_source']) * 1e3),
        xytext=(10, 10), textcoords='offset points'
    )
    ax4.grid()
    ax4.set_xlabel('Electrical Power (mW)')
    ax4.set_ylabel('Current (mA)')
    ax4.legend()
    title4 = (
        f"Current vs Power (full_optical_iv on #{analysis_state['measurement_id']})\n"
        f"Device: {measurement.device.cell.name}, {analysis_state['info']['which_tuner'].upper()} tuner\n"
        f"Wafer: {measurement.die.wafer.name}, Die: {(measurement.die.x, measurement.die.y)}"
    )
    ax4.set_title(title4)
    fig4.tight_layout()
    plt.close()

    analysis_state['result']['supplementary_plots'] = {
        "electrical_iv_analysis": fig0,
        "resistance_vs_power": fig1,
        "resistor_nonlinearity": fig2,
        "linear_fit_residual": fig3,
        "current_vs_power": fig4,
    }


if __name__ == "__main__":
    test = full_optical_iv(
        measurement_id=20407461,
    )
    print(test.output)
    print(test.meta)
    test.show_summary_plot()
    test.show_supplementary_plots()
