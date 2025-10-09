from maskhub import models
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
from scipy.signal import argrelextrema
from scipy.optimize import curve_fit
from uncertainties import unumpy as unp
from uncertainties import umath
import colorcet as cc  # cc.glasbey_hv[0]


def _modified_sinusoidal(x, A, B, C, E, n):
    with np.errstate(over='raise', invalid='raise'):
        try:
            return A * np.sin(B * (x ** n) + C) + E + A
        except FloatingPointError:
            return np.inf * np.ones_like(x)


def _modified_sinusoidal_dBm(x, A, B, C, E, n):
    return 10 * np.log10(_modified_sinusoidal(x, A, B, C, E, n))


# def _modified_sinusoidal_joint(x, A1, B1, C1, E1, n1, A2, B2, C2, E2, n2):
#     y1 = _modified_sinusoidal(x, A1, B1, C1, E1, n1)
#     y2 = _modified_sinusoidal(x, A2, B2, C2, E2, n2)
#     return np.concatenate([y1, y2])


# def _modified_sinusoidal_joint_dBm(x, A1, B1, C1, E1, n1, A2, B2, C2, E2, n2):
#     return 10 * np.log10(_modified_sinusoidal_joint(x, A1, B1, C1, E1, n1, A2, B2, C2, E2, n2))


def _guess_initial_parameters(x, y1, y2):
    """
    Find initial guess for the parameters of the modified sinusoidal function
    Also returns extrema points (min/max) of the function

    Protocol:
        1. polyfit on the raw data
        2. find local minima and maxima
        3. (if one of min/max is missing) find the crossing point
        4. calculate initial guess for the parameters

    Args:
        x (np.ndarray): electrical power
        y (np.ndarray): through (cross) power fraction
        y2 (np.ndarray): cross (through) power fraction

    Returns:
        params (np.ndarray): initial guess for the parameters
    """
    # polyfit on the raw data
    y1_polyfit = np.polyval(np.polyfit(x, y1, 5), x)
    y2_polyfit = np.polyval(np.polyfit(x, y2, 5), x)

    n = 1.1
    # Find local minima and maxima
    argsmin, argsmax = argrelextrema(y1_polyfit, np.less)[0], argrelextrema(y1_polyfit, np.greater)[0]
    if len(argsmin) and len(argsmax):  # if both exist
        argmin, argmax = argsmin[0], argsmax[0]
        b = np.pi / np.abs(x[argmin] ** n - x[argmax] ** n)
        e = np.max([y1_polyfit[argmin], 0])
        a = (y1_polyfit[argmax] - y1_polyfit[argmin]) / 2
        c = np.pi / 2 - b * x[argmax] ** n

    elif (~len(argsmax) & len(argsmin)) | (len(argsmax) & ~len(argsmin)):  # if only one among them exists
        argm = argsmax[0] if len(argsmax) else argsmin[0]
        argsx = np.where(np.diff(np.sign(y1_polyfit - y2_polyfit)))[0]  # find if there is a crossing
        argx = argsx[0] if len(argsx) else len(y1_polyfit) - 1  # if there is no crossing, use the last point
        a = np.abs(y1_polyfit[argm] - y1_polyfit[argx])
        e = np.max([y1_polyfit[argx] - a, 0])
        b = np.pi / np.abs(x[argm] ** n - x[argx] ** n) / 2
        c = np.pi / 2 - b * x[argm] ** n

    else:  # if electrical power does not cover pi/2 range
        a = 0.01
        b = np.pi / np.abs(x[0] ** n - x[-1] ** n)
        c = - np.pi / 2 if y1_polyfit[0] < y1_polyfit[-1] else np.pi / 2
        e = 0.0
    params_bar = np.array([a, b, c, e, n]) if len(argsmax) else np.array([a, b, c + np.pi, e, n])
    params_cross = params_bar.copy()
    params_cross[2] += np.pi

    return params_bar, params_cross


def analyze_optical_iv(
        measurement_id: int,
        bar_in0: int = 1,
        bar_in1: int = 2,
        bar_out0: int = 4,
        bar_out1: int = 3,
):
    """
    Optical IV Analysis function.

    Note:
        *Protocol*:

        1. Fit the data to the modified sinusoidal function
            :math:`P_{optical} = A * sin(B * P_{electrical}^n + C) + A + E`
        2. Find ER from raw data at through min, cross min
        3. Find ER estimated by fit parameters at through min, cross min
        4. Find P_π from fit parameters.

    Args:
        measurement_id (int): ID of the measurement
        bar_in0 (int): input port of the through path
        bar_in1 (int): input port of the cross path
        bar_out0 (int): output port of the through path
        bar_out1 (int): output port of the cross path

    Returns:
        :code:`output` and :code:`meta` are formatted as follows:

        :code:`output`: ::

            {
                'fit_params_through': list[float],                      # fitting parameters for the through power
                'fit_params_through_std': list[float],                  # std of the fitting parameters for the through power
                'fit_params_cross': list[float],                        # fitting parameters for the cross power
                'fit_params_cross_std': list[float],                    # std of the fitting parameters for the cross power
                'p_pi_mW': list[float],                                 # electrical power for pi phase shift, [from_through, from_cross]
                'p_pi_mW_std': list[float],                             # std of the p_pi, [from_through, from_cross]
                'crosstalk_extinction_ratio_raw': list[float],          # CER obtained at [through_min, cross_min]
                'crosstalk_extinction_ratio_fit': list[float],          # CER estimated by fit parameters at [through_min, cross_min]
                'crosstalk_extinction_ratio_fit_std': list[float],      # std of the CER
                'active_extinction_ratio_raw': list[float],             # AER obtained from [through, cross]
                'active_extinction_ratio_fit': list[float],             # AER estimated by fit parameters at through min, cross min
                'active_extinction_ratio_fit_std': list[float],         # std of the AER
                'dRdP_slope': float,                                    # slope of the marginal resistance vs power curve
                'fit_rms_error_through': float,                         # RMS error of the fit to the through power
                'fit_rms_error_cross': float,                           # RMS error of the fit to the cross power
                'r_squared_through': float,                             # R-squared of the fit to the through power
                'r_squared_cross': float,                               # R-squared of the fit to the cross power
                'p_set_raw': float,                                     # electrical power at the min cross power [mW]
                'p_set_fit': float,                                     # p_set from fit [mW]
                'p_set_fit_std': float,                                 # std of p_set_fit
                'p_switch_raw': float,                                  # electrical power at the min through power [mW]
                'p_switch_fit': float,                                  # p_switch from fit [mW]
                'p_switch_fit_std': float,                              # std of p_switch_fit
                'i_switch_raw': float,                                  # current at the min through power [A]
                'i_switch_fit': float,                                  # i_switch from fit [A]
                'optical_in': list[int],                                # input ports corresponding to p_pi and ER
                'optical_out': list[int],                               # output ports corresponding to p_pi and ER
            }

        :code:`meta`: ::

            {
                'is_fit_good': bool,
                'fit_function_used': str,
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """

    measurement = models.Measurement.query.get(measurement_id)
    df = measurement_to_dataframe(measurement)

    # prepare measurement dataframe
    df.rename(columns={"power": "electrical_power_mW", "optical_power_W": "optical_power_mW"}, inplace=True)
    df.electrical_power_mW *= 1000  # watt to mW
    df.sort_values(by="electrical_power_mW", ascending=True, inplace=True)
    df.reset_index(drop=True, inplace=True)
    df.loc[df['electrical_power_mW'] < 0, 'electrical_power_mW'] = 0
    df['resistance_ohm'] = df['voltage_V_2wire'] / df['current_A_source']
    df.loc[df['optical_power_mW'] < 0, 'optical_power_mW'] = 10 ** (df['optical_power_mW'] / 10)  # some of them are in dBm. convert to mW

    is_bar = ((np.equal(df.optical_in, bar_in0) & np.equal(df.optical_out, bar_out0))
              | (np.equal(df.optical_in, bar_in1) & np.equal(df.optical_out, bar_out1)))
    op_mW = np.empty((2,), dtype=object)
    ep = df.electrical_power_mW[is_bar].values
    op_mW[0] = np.array(df.optical_power_mW[is_bar])  # through power
    op_mW[1] = np.array(df.optical_power_mW[~is_bar])  # cross power

    # fit the data to the modified sinusoidal function
    params0_bar, params0_cross = _guess_initial_parameters(ep, op_mW[0], op_mW[1])
    bounds = (
        [0, 0, -np.inf, 0, 1.0],    # Lower bounds
        [np.inf, np.inf, np.inf, np.inf, 1.3]  # Upper bounds
    )
    tol = 1e-12
    maxfev = 50000

    ep_interp = np.linspace(ep.min(), ep.max(), 1001)
    op0_interp = np.interp(ep_interp, ep, op_mW[0])
    op1_interp = np.interp(ep_interp, ep, op_mW[1])

    # curve_fit: try dBm first, then mW if fails
    function_used = []
    pcovs = []
    try:
        params_bar, cov_bar = curve_fit(
            _modified_sinusoidal_dBm, ep_interp, 10 * np.log10(op0_interp),
            p0=params0_bar, bounds=bounds, xtol=tol, ftol=tol, maxfev=maxfev
        )
        function_used.append('dBm')
    except Exception:
        params_bar, cov_bar = curve_fit(
            _modified_sinusoidal, ep_interp, op0_interp,
            p0=params0_bar, bounds=bounds, xtol=tol, ftol=tol, maxfev=maxfev
        )
        function_used.append('mW')
    pcovs.append(cov_bar)
    try:
        params_cross, cov_cross = curve_fit(
            _modified_sinusoidal_dBm, ep_interp, 10 * np.log10(op1_interp),
            p0=params0_cross, bounds=bounds, xtol=tol, ftol=tol, maxfev=maxfev
        )
        function_used.append('dBm')
    except Exception:
        params_cross, cov_cross = curve_fit(
            _modified_sinusoidal, ep_interp, op1_interp,
            p0=params0_cross, bounds=bounds, xtol=tol, ftol=tol, maxfev=maxfev
        )
        function_used.append('mW')
    pcovs.append(cov_cross)

    a_bar, b_bar, _, e_bar, n_bar = unp.uarray(params_bar, np.sqrt(cov_bar.diagonal()))
    a_cross, b_cross, _, e_cross, n_cross = unp.uarray(params_cross, np.sqrt(cov_cross.diagonal()))

    # find ER
    argmins0_fit = argrelextrema(_modified_sinusoidal_dBm(ep_interp, *params_bar), np.less)[0]
    argmins1_fit = argrelextrema(_modified_sinusoidal_dBm(ep_interp, *params_cross), np.less)[0]
    if len(argmins0_fit):
        argmins0 = argrelextrema(op_mW[0], np.less)[0]  # mim in raw
        argmin0 = argmins0[np.argmin(op_mW[0][argmins0])] if len(argmins0) else None
        argmin0 = argmin0 if argmin0 is not None and 10 * np.log10(op_mW[0][argmin0]) > -100 else None
    else:
        argmin0 = None
    if len(argmins1_fit):
        argmins1 = argrelextrema(op_mW[1], np.less)[0]
        argmin1 = argmins1[np.argmin(op_mW[1][argmins1])] if len(argmins1) else None
        argmin1 = argmin1 if argmin1 is not None and 10 * np.log10(op_mW[1][argmin1]) > -100 else None
    else:
        argmin1 = None

    # Crosstalk ER from raw data at bar min, cross min
    cer_raw = [10 * np.log10(op_mW[1][argmin0]/op_mW[0][argmin0]) if argmin0 else None,
               10 * np.log10(op_mW[0][argmin1]/op_mW[1][argmin1]) if argmin1 else None]
    # Crosstalk ER estimated by fit params. at bar min, cross min
    cer_fit = [10 * umath.log10(e_cross + 2 * np.abs(a_cross)) - 10 * umath.log10(e_bar),
               10 * umath.log10(e_bar + 2 * np.abs(a_bar)) - 10 * umath.log10(e_cross)]
    # Active ER
    aer_raw = [10 * np.log10(op_mW[0][argmin1]/op_mW[0][argmin0]) if argmin0 and argmin1 else None,
               10 * np.log10(op_mW[1][argmin0]/op_mW[1][argmin1]) if argmin1 and argmin0 else None]
    aer_fit = [10 * umath.log10(e_bar + 2 * np.abs(a_bar)) - 10 * umath.log10(e_bar),
               10 * umath.log10(e_cross + 2 * np.abs(a_cross)) - 10 * umath.log10(e_cross)]
    # P_pi
    ppi = [(np.pi / b_bar) ** (1 / n_bar), (np.pi / b_cross) ** (1 / n_cross)]
    # ep for min power
    ep_min0 = None if argmin0 is None else float(ep[argmin0])  # through min point
    ep_min1 = None if argmin1 is None else float(ep[argmin1])  # cross min point

    # add optical_in, optical_out to the output
    optical_in_ports = [int(df.loc[is_bar, 'optical_in'].iat[0]), int(df.loc[~is_bar, 'optical_in'].iat[0])]
    optical_out_ports = [int(df.loc[is_bar, 'optical_out'].iat[0]), int(df.loc[~is_bar, 'optical_out'].iat[0])]

    # output: fit_params, ppi, er, exponent
    # summary plot: data overlayed with fitting, min/max or crossing points (x, y)
    # supplementary plot: electrical analysis: resistance vs power, dRdP vs power, dR/R0dP vs power
    # supplementary_plots = _plot_supplementary()
    fig_summary = _plot_summary(ep, op_mW, [params_bar, params_cross], title=f"Meas. ID: {measurement_id}")
    fig_residual, residuals, r_squared = _plot_residual(ep, op_mW, [params_bar, params_cross],
                                                        title=f"Meas. ID: {measurement_id}")
    fig_resistance, dRdP_slope = _plot_electrical(df[is_bar], title=f"Meas. ID: {measurement_id}")

    # determine if the fit is good
    is_fit_good = [True if val > 0.99 else False for val in r_squared]

    p_switch_raw = float(ep_min0) if ep_min0 else None
    p_set_raw = float(ep_min1) if ep_min1 else None

    def _get_p_set_fit(params):
        b = params[1]
        c = params[2] % (2 * np.pi)
        n = params[4]
        return (np.abs(3 / 2 * np.pi - c) / b) ** (1 / n) * np.sign(3 / 2 * np.pi - c)

    p_switch_fit = _get_p_set_fit(unp.uarray(params_bar, np.sqrt(cov_bar.diagonal())))
    p_set_fit = _get_p_set_fit(unp.uarray(params_cross, np.sqrt(cov_cross.diagonal())))

    # Find the index where the value in df.electrical_power_mW is closest to p_set_fit[0]
    closest_index1 = (df['electrical_power_mW'] - p_switch_raw).abs().idxmin()
    closest_index2 = (df['electrical_power_mW'] - p_switch_fit).abs().idxmin()
    i_switch_fit = df.loc[closest_index1, 'current_A_source']
    i_switch_raw = df.loc[closest_index2, 'current_A_source']

    return AnalysisFunctionOutput(
        output={
            'fit_params_through': params_bar.tolist(),
            'fit_params_through_std': np.sqrt(cov_bar.diagonal()).tolist(),
            'fit_params_cross': params_cross.tolist(),
            'fit_params_cross_std': np.sqrt(cov_cross.diagonal()).tolist(),
            'p_pi_mW': [val.nominal_value for val in ppi],
            'p_pi_mW_std': [val.std_dev for val in ppi],
            'crosstalk_extinction_ratio_raw': [float(val) if val else np.nan for val in cer_raw],
            'crosstalk_extinction_ratio_fit': [val.nominal_value if val else np.nan for val in cer_fit],
            'crosstalk_extinction_ratio_fit_std': [val.std_dev if val else np.nan for val in cer_fit],
            'active_extinction_ratio_raw': [float(val) if val else np.nan for val in aer_raw],
            'active_extinction_ratio_fit': [val.nominal_value if val else np.nan for val in aer_fit],
            'active_extinction_ratio_fit_std': [val.std_dev if val else np.nan for val in aer_fit],
            'dRdP_slope': float(dRdP_slope),
            'fit_rms_error_through': float(residuals[0]),
            'fit_rms_error_cross': float(residuals[1]),
            'r_squared_through': float(r_squared[0]),
            'r_squared_cross': float(r_squared[1]),
            'p_set_raw': p_set_raw,
            'p_set_fit': p_set_fit.nominal_value,
            'p_set_fit_std': p_set_fit.std_dev,
            'p_switch_raw': p_switch_raw,
            'p_switch_fit': p_switch_fit.nominal_value,
            'p_switch_fit_std': p_switch_fit.std_dev,
            'i_switch_raw': i_switch_raw,
            'i_switch_fit': i_switch_fit,
            'optical_in': optical_in_ports,
            'optical_out': optical_out_ports,
        },
        meta={
            'is_fit_good': is_fit_good,
            'fit_function_used': function_used,
        },
        summary_plot=matplotlib_fig_to_png(fig_summary),
        supplementary_plots=matplotlib_fig_dict_to_png_dict({
            'Sinusoidal_fit_residual': fig_residual,
            'Rational_resistan': fig_resistance,
        }),
        measurement_id=measurement_id,
    )


def _plot_summary(
        ep: np.ndarray,
        op: np.ndarray,
        params: np.ndarray,
        title: str = '',
):
    fig, ax = plt.subplots(figsize=(6, 4.5))
    op0_dBm = 10 * np.log10(op[0])
    op1_dBm = 10 * np.log10(op[1])

    params0, params1 = params
    ep_fit = np.linspace(ep.min(), ep.max(), 1001)
    op0_fit = _modified_sinusoidal_dBm(ep_fit, *params0)
    op1_fit = _modified_sinusoidal_dBm(ep_fit, *params1)

    argmins0_fit = argrelextrema(op0_fit, np.less)[0]
    argmins1_fit = argrelextrema(op1_fit, np.less)[0]

    if len(argmins0_fit):
        argmins0 = argrelextrema(op[0], np.less)[0]
        argmin0 = argmins0[np.argmin(op[0][argmins0])] if len(argmins0) else None
    else:
        argmin0 = None
    if len(argmins1_fit):
        argmins1 = argrelextrema(op[1], np.less)[0]
        argmin1 = argmins1[np.argmin(op[1][argmins1])] if len(argmins1) else None
    else:
        argmin1 = None

    ax.plot(ep, op0_dBm, 'o', color=cc.glasbey_hv[0], alpha=0.5, label='Through power')
    ax.plot(ep, op1_dBm, 'o', color=cc.glasbey_hv[3], alpha=0.5, label='Cross power')

    if 10 * np.log10(params0[3]) > -100:
        ax.axhline(10 * np.log10(params0[3] + 2 * np.abs(params0[0])), color=cc.glasbey_hv[0], ls='--', label='ER_fit_at_through_min')
        ax.axhline(10 * np.log10(params0[3]), color=cc.glasbey_hv[0], ls='--')
    if 10 * np.log10(params1[3]) > -100:
        ax.axhline(10 * np.log10(params1[3] + 2 * np.abs(params1[0])), color=cc.glasbey_hv[3], ls='--', label='ER_fit_at_cross_min')
        ax.axhline(10 * np.log10(params1[3]), color=cc.glasbey_hv[3], ls='--')

    ax.plot(ep_fit, op0_fit, color='navy', label='Through fit')
    ax.plot(ep_fit, op1_fit, color='green', label='Cross fit')

    if argmin0:
        ax.plot([ep[argmin0], ep[argmin0]], [op0_dBm[argmin0], op1_dBm[argmin0]]
                , 'x', color='red', label='ER_raw_at_through_min')  # bar min
    if argmin1:
        ax.plot([ep[argmin1], ep[argmin1]], [op0_dBm[argmin1], op1_dBm[argmin1]]
                , '+', color='red', label='ER_raw_at_cross_min')  # through min

    ax.set_xlabel('Electrical Power (mW)')
    ax.set_ylabel('Optical Power (dBm)')
    ax.set_title(f'Optical IV Analysis\n{title}')
    ax.legend()
    ax.grid()
    plt.close()

    return fig


def _plot_residual(
        ep: np.ndarray,
        op: np.ndarray,
        params: np.ndarray,
        title: str = '',
):
    fig = plt.figure(figsize=(6, 4.5))

    params0, params1 = params
    params0to1 = params0.copy()
    params0to1[2] += np.pi
    params1to0 = params1.copy()
    params1to0[2] += np.pi

    error_through = (op[0] - _modified_sinusoidal(ep, *params0))
    error_cross = (op[1] - _modified_sinusoidal(ep, *params1))
    rms_error_through = np.sqrt(np.mean(error_through ** 2)) * 1e3
    rms_error_cross = np.sqrt(np.mean(error_cross ** 2)) * 1e3
    r_squared_through = 1 - np.sum(error_through ** 2) / np.sum((op[0] - np.mean(op[0])) ** 2)
    r_squared_cross = 1 - np.sum(error_cross ** 2) / np.sum((op[1] - np.mean(op[1])) ** 2)

    plt.plot(ep, error_through * 1e3, color=cc.glasbey_hv[0], label=f'Through, RMS={rms_error_through:.4f}$\mu$W')
    plt.plot(ep, error_cross * 1e3, color=cc.glasbey_hv[3], label=f'Cross, RMS={rms_error_cross:.4f}$\mu$W')
    plt.plot(ep, (op[0] - _modified_sinusoidal(ep, *params1to0)) * 1e3, ':', color=cc.glasbey_hv[0], label='Through with cross params')
    plt.plot(ep, (op[1] - _modified_sinusoidal(ep, *params0to1)) * 1e3, ':', color=cc.glasbey_hv[3], label='Cross with through params')

    plt.xlabel('Electrical Power (mW)')
    plt.ylabel('Residual ($\mu$W)')
    plt.title(f'Sinusoidal fit residual\n{title}')
    plt.legend()
    plt.grid()
    plt.tight_layout()
    plt.close()

    return fig, [rms_error_through, rms_error_cross], [r_squared_through, r_squared_cross]


def _plot_electrical(
        df: pd.DataFrame,
        title: str = '',
):
    fig = plt.figure(figsize=(6, 4.5))
    res = df.resistance_ohm
    ep = df.electrical_power_mW.values
    drdp = np.gradient(res, ep)

    mask = (ep > np.max(ep) * 0.05) & (ep < np.max(ep) * 0.95)
    plt.plot(ep[mask], drdp[mask], '.-k')
    ppoly = np.polyfit(ep[mask], drdp[mask], 1)
    # ppoly = np.polyfit(ep, drdp, 1)
    plt.plot(ep, np.polyval(ppoly, ep), ':r', label=f'Linear fit: {ppoly[0]:.3f}x + {ppoly[1]:.3f}')

    plt.xlabel('Electrical Power (mW)')
    plt.ylabel('dR/dP ($\Omega$/mW)')
    plt.title(f'Marginal Resistance\n{title}')
    plt.grid()
    plt.legend()
    plt.tight_layout()
    plt.close()

    return fig, ppoly[0]


if __name__ == "__main__":
    result = analyze_optical_iv(10536652)  # 14448182, 14439311, 14544945, multiple extrema 14439405, nocrossing 14546937
    print(result.output)
    result.show_summary_plot()
    result.show_supplementary_plots()
