import pandas as pd
import numpy as np
from maskhub import models
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
)

from maskhub.analysis_functions.utils.peak import (
    wl_to_freq,
    dBm_to_mW,
    remove_gc_envelope_dB,
    find_resonances,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_dict_to_png_dict, matplotlib_fig_to_png
from matplotlib import pyplot as plt
from scipy.optimize import curve_fit
from scipy import stats

from maskhub.analysis_functions.format import AnalysisFunctionOutput
import seaborn as sns

from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
)
from uncertainties import ufloat
import uncertainties.unumpy as unp


def ring_bs(
    measurement_id: int,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    in_pass_port: list = [2, 4],
    n_bus: int = 1,
    er_threshold: float = 0.2,
    fsr_min_nm: float = 0.01,
    backscattering: bool = True,
    lorentz_fit_r2_filter: float = 0.8,
    min_wavelength_seperation_nm: float = 5.0,
    p0: dict = None,
    bounds: dict = None,
) -> AnalysisFunctionOutput:
    """
    Fits a resonances. It can also consider back scattering.

    Args:
        measurement_id: Measurement ID
        signal_wavelength_nm (float, optional) Signal wavelength in nm for polyfit.
        Defaults to signal wavelength constant
        in_pass_port (list [int, int], optional) input port and pass port
        n_bus (int, optional): number of bus waveguide
        er_threshold (float, optional): detectable extinction ratio threshold in dB
        fsr_min (float, optional): minimum fsr for peak finding in THz
        backscattering (bool, optional): it considers backscattering e.g. mode splitting
        lorentz_fit_r2_filter (float, optional): filter out bad Lorentz fitting under this value
        min_wavelength_seperation_nm (float, optional): selectively fit resonances min spacing in wavelength
        p0 (array_like, optional): initial fitting condition
        bounds (array_like, optional): 2-tuple of array_like (upperbounds, lower bounds)
        For more information about p0 and bounds, see scipy.curve_fit

    Returns:
        The Analysis output given the measurement id.
        Output gives foms at signal_wavelength_nm.
        Meta gives forms at all wavelengths.

        :code:`output`: ::

            {
                'w0_THz': float,      # the closest fitted resonance frequency to signal wavelength
                'k_tot_THz': float,   # total loss rate = linewidth in THz
                'kex_THz': float,     # external coupling rate in THz
                'V_THz': float,       # backscattering rate in THz
                'r2': float,          # resonance fitting r2
                'res_index': float,          # resonance index
                'FSR_THz': float,     # FSR calculated in THz
                'k_i_THz': float,     # intrinsic line width in THz
                'Q_total': float,            # total quality factor
                'Q_intrinsic': float,            # intrinsic Q-factor
                'external_coupling': float, # external couping in linear scale
                'backscattering': float,    # backscattering in linear scale
                'roundtrip_loss': float,    # round trip loss in linear scale
                'w0_THz_peakfind': float,    # the closest resonance frequency to signal wavelength (from peak finding)
                'kex_oc_THz': float,     # external coupling rate in THz if this is overcoupled
                'k_i_oc_THz': float,     # intrinsic line width in THz if this is overcoupled
                'Q_intrinsic_oc': float,            # intrinsic Q-factor if this is overcoupled
                'external_coupling_oc': float, # external couping in linear scale if this is overcoupled
                'roundtrip_loss_oc': float,    # round trip loss in linear scale if this is overcoupled
                'roundtrip_loss_std': float,   # std round trip loss calculated from fitting
                'roundtrip_loss_oc_std': float,   # std round trip loss calculated from fitting if this is overcoupled
            }

        :code:`meta`: ::

            {
                'w0_THz': list [float],      # fitted resonance frequency
                'k_tot_THz': list [float],   # total loss rate = linewidth in THz
                'kex_THz': list [float],     # external coupling rate in THz
                'V_THz': list [float],       # backscattering rate in THz
                'r2': list [float],          # resonance fitting r2
                'res_index': list [float],          # resonance index
                'FSR_THz': list [float],     # FSR calculated in THz
                'k_i_THz': list [float],     # intrinsic line width in THz
                'Q_total': list [float],            # total quality factor
                'Q_intrinsic': list [float],            # intrinsic Q-factor
                'external_coupling': list [float], # external couping in linear scale
                'backscattering': list [float],    # backscattering in linear scale
                'roundtrip_loss': list [float],    # round trip loss in linear scale
                'kex_oc_THz': list [float],     # external coupling rate in THz if this is overcoupled
                'k_i_oc_THz': list [float],     # intrinsic line width in THz if this is overcoupled
                'Q_intrinsic_oc': list [float],            # intrinsic Q-factor if this is overcoupled
                'external_coupling_oc': list [float], # external couping in linear scale if this is overcoupled
                'roundtrip_loss_oc': list [float],    # round trip loss in linear scale if this is overcoupled
                'x_THz_all_peaks': list [float],      # All resonance frequencies from peak finding function
                'roundtrip_loss_std': list [float],   # std round trip loss calculated from fitting
                'roundtrip_loss_oc_std': list [float],   # std round trip loss calculated
                    from fitting if this is overcoupled
            }
    """

    measurement = models.Measurement.query.filter(models.Measurement.id == measurement_id).one()
    dft = measurement_to_dataframe(measurement)
    if len(np.unique(dft[["optical_in", "optical_out"]], axis=0)) == 1:
        df = dft
    else:
        df = dft[(dft["optical_in"] == in_pass_port[0]) & (dft["optical_out"] == in_pass_port[1])]

    x = df.wavelength_m.to_numpy()
    y = df.optical_power_dBm.to_numpy()
    x_THz = wl_to_freq(x) / 1e12
    dx = np.median(np.diff(x))
    fsr_min_point = fsr_min_nm / dx * 1e-9
    ind_peaks, properties = find_resonances(y, er_threshold=er_threshold, fsr_min_point=fsr_min_point)
    y = remove_gc_envelope_dB(y, 10)
    y_lin = dBm_to_mW(y)
    dx_THz = abs(x_THz[1] - x_THz[2])
    dind_10k = 3e8 / (signal_wavelength_nm * 1e-9 * dx_THz * 1e12 * 10_000)  # initial fit window df corresponds Q = to 10k

    fsr = _get_fsr(x_THz[ind_peaks])

    ind_interest = ind_peaks[np.argmin(np.abs(x[ind_peaks] - signal_wavelength_nm * 1e-9))]
    min_ind_distance = int(min_wavelength_seperation_nm * 1e-9 / np.median(np.diff(x)))
    ind_peaks_sampled = sampling_ind_peaks(ind_peaks, ind_interest, min_ind_distance)

    fig1, ax1 = _plot_spectrum(x_THz, y, y_lin, ind_peaks)

    # peak 5 peaks to zoom plot
    if len(ind_peaks_sampled) < 5:
        n_zoomplot = len(ind_peaks_sampled)
        ind_zoomplot = ind_peaks_sampled
    else:
        n_zoomplot = 5
        in_interest_sampled = np.argmin(abs(ind_peaks_sampled - ind_interest))
        ind_zoomplot = ind_peaks_sampled[in_interest_sampled - 2 : in_interest_sampled + 3]

    fig2, ax2 = plt.subplots(1, n_zoomplot, figsize=(n_zoomplot * 3, 4), sharey=True)
    fig2.subplots_adjust(wspace=0)

    results = []
    m = 0
    for ind, ind_peak in enumerate(ind_peaks_sampled):
        try:
            _, fwhm_ind = _get_FWHM(
                x_THz[int(ind_peak - dind_10k / 2) : int(ind_peak + dind_10k / 2)],
                y_lin[int(ind_peak - dind_10k / 2) : int(ind_peak + dind_10k / 2)],
            )
            fitting_window = fwhm_ind * 10
            arg_stop = int(ind_peak + fitting_window / 2)
            arg_start = int(ind_peak - fitting_window / 2)

            dx = x_THz[arg_start:arg_stop]
            dy = y_lin[arg_start:arg_stop]

            popt, pcov = _fit_resonance(dx, dy, backscattering, p0, bounds)
            psigma = np.sqrt(np.diagonal(pcov))

            dx_fit = np.linspace(dx[0], dx[-1], len(dx) * 5)
            # Extract Optimal Params
            nf0, nk, nkex, nv, ns_in0, ns_in1 = popt
            df0, dk, dkex, dv, ds_in0, ds_in1 = psigma

            y_reg = _resonance_bs(dx, *popt)
            # Get r**2 value
            res = stats.linregress(dy, y_reg)
            r2 = res.rvalue**2
            f0 = ufloat(nf0, df0)
            k = ufloat(nk, dk)
            kex = ufloat(nkex, dkex)
            v = ufloat(nv, dv)
            fs = float(fsr[np.where(ind_peaks == ind_peak)][0])
            result = [f0, k, kex, v, r2, fs]
            results.append(result)
            ax1[1].plot(dx_fit, _resonance_bs(dx_fit, *popt), "--", color="red")

            if ind_peak in ind_zoomplot:
                ax2[m].plot(dx - nf0, dy, ".", color="navy")
                ax2[m].plot(dx_fit - nf0, _resonance_bs(dx_fit, *popt), "--", color="red")
                ax2[m].set_title("f0 =" + str(round(nf0, 5)) + "THz")
                m += 1
            ax2[0].set_ylabel("Linear")
            ax2[len(ind_zoomplot) // 2].set_xlabel("Detuning (THz)")

        except Exception as e:
            print(e)
    plt.close()

    df_fit = pd.DataFrame(np.array(results), columns=["w0_THz", "k_tot_THz", "kex_THz", "V_THz", "r2", "FSR_THz"])

    df_fit = _df_res_to_lin(df_fit, n_bus=n_bus)

    dispersion_plot = _dispersion_plot(df_fit, ["k_tot_THz", "kex_THz", "k_i_THz", "V_THz", "Q_intrinsic", "r2"], lorentz_fit_r2_filter)
    supplementary_plots_png = matplotlib_fig_dict_to_png_dict(
        {"Dispersion": dispersion_plot, "Resonance Analysis": fig1, "Fitting Zoom-in": fig2}
    )

    boxplot = _boxplot(df_fit, ["Q_total", "Q_intrinsic", "external_coupling", "roundtrip_loss", "backscattering"])  # noqa
    boxplot_png = matplotlib_fig_to_png(boxplot)

    std_out_list = ["roundtrip_loss", "roundtrip_loss_oc", "total_loss"]
    summary_dict_output = _summary_dict_output(df_fit, wavelength_nm_of_interest=signal_wavelength_nm, std_out_list=std_out_list)
    summary_dict_output["w0_THz_peakfind"] = float(x_THz[ind_interest])

    meta_out = df_fit.replace(np.nan, None).to_dict(orient="list")
    nmeta_out = {k: unp.nominal_values(v).tolist() for k, v in meta_out.items()}
    nmeta_out["x_THz_all_peaks"] = x_THz[ind_peaks].tolist()

    for std_out in std_out_list:
        nmeta_out[std_out + "_std"] = unp.std_devs(meta_out[std_out]).tolist()

    # add flags to ring_bs()
    flags = []

    mean_r2 = np.mean(nmeta_out["r2"])  # mean_r2 < 0.8 captures lots of analysis from bad spectra
    if mean_r2 < 0.8:
        flags.append("BAD_FIT")

    max_k_tot_THz = np.max(np.abs(nmeta_out["k_tot_THz"]))  # total resonance linewidth > 1e-4 (100 MHz) is simple
    if max_k_tot_THz > 1e-4:
        flags.append("LARGE_LINEWIDTH")

    fsr = np.abs(np.diff(np.array(nmeta_out["w0_THz"])))
    CV_fsr = np.std(fsr) / np.mean(fsr)  # coefficient of variace > 0.2
    if CV_fsr > 0.2:
        flags.append("LARGE_FSR_VARIANCE")

    nmeta_out["execution_flags"] = flags

    return AnalysisFunctionOutput(
        output=summary_dict_output,
        summary_plot=boxplot_png,
        meta=nmeta_out,
        supplementary_plots=supplementary_plots_png,
        measurement_id=measurement_id,
    )


def sampling_ind_peaks(ind_peaks, ind_interest, min_ind_distance):
    sampled_ind_peaks = [ind_interest]

    m = np.argmin(np.abs(ind_peaks - ind_interest))
    for ind in ind_peaks[m:]:
        if ind > (sampled_ind_peaks[-1] + min_ind_distance):
            sampled_ind_peaks.append(ind)

    for ind in ind_peaks[:m][::-1]:
        if ind < (sampled_ind_peaks[0] - min_ind_distance):
            sampled_ind_peaks.insert(0, ind)

    return sampled_ind_peaks


def _resonance_bs(f, f0, k, kex, V, s_in0, s_in1):
    """
    ring spectrum function with considering backscattering
    Args:
        f0: resonant frequency
        f: frequency
        k : total loss rate = linewidth
        kex: external coupling rate
        V: backscattering rate = splitting width
        s_in: input field
        s_in1: input field slope
    Returns: resonance spectrum
    """
    det = f - f0
    gamma = k / 2 - 1j * det
    s_in = s_in0 + s_in1 * det
    s_out = s_in * (1 - kex * gamma / (gamma**2 + (V / 2) ** 2))
    S_out = abs(s_out) ** 2  # noqa
    return S_out


def _get_ER(dy):
    """
    Defines the extinction ratio.
    Args:
        mx: maximum of y
        mn: minimum of y

    Returns: estimated extinction ratio
    """
    maxy = np.max(dy)
    miny = np.min(dy)
    er = (maxy - miny) / maxy
    erf = np.sqrt(er)
    return erf


def _get_FWHM(df, dy):
    """
    get full width half maximum approximation
    Args:
        df: frequency window
        dy: y data window
    Returns: estimated FWHM.
    """
    my = (np.max(dy) + np.min(dy)) / 2
    argmin = np.argmin(dy)
    dy_half = dy[:argmin]
    argmid = np.argmin(abs(dy_half - my))
    return 2 * np.abs(df[argmid] - df[argmin]), 2 * abs(argmid - argmin)


def _fit_resonance(dx, dy, backscattering=True, p0=None, bounds=None):
    """
    Fits a Lorentz lineshape to the data.
    Args:
        dx: x data window
        dy: y data window
        backscattering: it considers backscattering e.g. mode splitting
        p0: optional, initial fitting condition
        bounds: optional, bounds
    Returns: Best fit params.
    """
    # Estimate the initial guess for the parameters
    lw = _get_FWHM(dx, dy)[0]

    # Initial Guess Parameters
    f0_guess = dx[np.argmin(dy)]
    f0_upper_bound = dx[0]
    f0_lower_bound = dx[-1]

    k_guess = lw / 2
    k_upper_bound = lw * 10
    k_lower_bound = 0

    kex_guess = lw / 2
    kex_upper_bound = lw * 10
    kex_lower_bound = 0

    v_guess = lw
    v_upper_bound = 0.01
    v_lower_bound = 0

    s_in0_guess = np.sqrt(np.max(dy))
    s_in0_upper_bound = 1.2
    s_in0_lower_bound = 0.8

    s_in1_guess = 0
    s_in1_upper_bound = 1
    s_in1_lower_bound = -1

    if backscattering:
        if not p0:
            p0 = (f0_guess, k_guess, kex_guess, v_guess, s_in0_guess, s_in1_guess)

        if not bounds:
            bounds = (
                (f0_lower_bound, k_lower_bound, kex_lower_bound, v_lower_bound, s_in0_lower_bound, s_in1_lower_bound),
                (f0_upper_bound, k_upper_bound, kex_upper_bound, v_upper_bound, s_in0_upper_bound, s_in1_upper_bound),
            )
    else:
        if not p0:
            p0 = (f0_guess, k_guess, kex_guess, 0, s_in0_guess, s_in1_guess)

        if not bounds:
            bounds = (
                (f0_lower_bound, k_lower_bound, kex_lower_bound, 0, s_in0_lower_bound, s_in1_lower_bound),
                (f0_upper_bound, k_upper_bound, kex_upper_bound, 0, s_in0_upper_bound, s_in1_upper_bound),
            )

    popt, pcov = curve_fit(_resonance_bs, dx, dy, p0=p0, bounds=bounds, maxfev=5000)
    return popt, pcov


def _df_res_to_lin(df_fit, n_bus=1):
    """
    convert resonator rate units (Hz) to linear units. FSR needs to be calculated before running this function. see
    Args:
        df_fit: data frame fit
        n_bus: the number of bus waveguide. Here, we assumed that all bus waveguides
               have the same coupling coefficient to the resoantor
    Returns: df_fit: data frame that includes other foms.
    """

    T = 1 / df_fit["FSR_THz"]
    df_fit["k_i_THz"] = df_fit["k_tot_THz"] - df_fit["kex_THz"] * n_bus
    df_fit["Q_total"] = df_fit["w0_THz"] / df_fit["k_tot_THz"]
    df_fit["Q_intrinsic"] = df_fit["w0_THz"] / df_fit["k_i_THz"]
    df_fit["external_coupling"] = df_fit["kex_THz"] * T * (2 * np.pi)
    df_fit["backscattering"] = df_fit["V_THz"] * T * (2 * np.pi)
    df_fit["roundtrip_loss"] = df_fit["k_i_THz"] * T * (2 * np.pi)

    df_fit["kex_oc_THz"] = df_fit["k_tot_THz"] - df_fit["kex_THz"]
    df_fit["k_i_oc_THz"] = df_fit["kex_THz"]
    df_fit["Q_intrinsic_oc"] = df_fit["w0_THz"] / df_fit["k_i_oc_THz"]
    df_fit["external_coupling_oc"] = df_fit["kex_oc_THz"] * T * (2 * np.pi)
    df_fit["roundtrip_loss_oc"] = df_fit["k_i_oc_THz"] * T * (2 * np.pi)

    df_fit["total_loss"] = df_fit["k_tot_THz"] * T * (2 * np.pi)

    return df_fit


def _dispersion_plot(df_fit, y_list, lorentz_fit_r2_filter):
    """
    plot key fitted parameters with respect to the frequency
    """
    supplementary_plots, axes = plt.subplots(len(y_list), sharex=True, figsize=(7, 10))
    for index, y in enumerate(y_list):
        df_fit2 = df_fit[df_fit["r2"] > lorentz_fit_r2_filter]
        axes[index].plot(unp.nominal_values(df_fit2["w0_THz"]), unp.nominal_values(df_fit2[y]), "o", color="blue")
        axes[index].errorbar(
            unp.nominal_values(df_fit2["w0_THz"]),
            unp.nominal_values(df_fit2[y]),
            yerr=unp.std_devs(df_fit2[y]),
            fmt="o",
            linewidth=2,
            capsize=6,
        )
        p = np.polyfit(unp.nominal_values(df_fit2["w0_THz"]), unp.nominal_values(df_fit2[y]), deg=3)
        f = np.polyval(p, unp.nominal_values(df_fit2["w0_THz"]))
        axes[index].plot(unp.nominal_values(df_fit2["w0_THz"]), f, "red")
        axes[index].set_ylabel(y)
    plt.close()

    return supplementary_plots


def _boxplot(df_fit, y_list):
    """
    statistical plot (box plot)
    """
    row = 1
    column = len(y_list)
    boxplot, axes = plt.subplots(1, column, figsize=(column * 2, row * 5))
    for index, y in enumerate(y_list):
        sns.boxplot(df_fit, y=unp.nominal_values(df_fit[y]), ax=axes[index], linewidth=1, showfliers=False).set(xlabel=y)
        ylim = axes[index].get_ylim()
        sns.stripplot(df_fit, y=unp.nominal_values(df_fit[y]), size=3, ax=axes[index], color="black", linewidth=1).set(xlabel=y)
        axes[index].set(ylim=ylim)
    boxplot.tight_layout()
    plt.close()

    return boxplot


def _get_res_index(res_freq):
    """
    Returns the relative mode numbers of each extracted resonance.
    Args:
        df_fit: data frame with resonances fitted
    Returns: list of mode numbers
    """
    if len(res_freq) == 1:
        res_ind = [0]
    elif len(res_freq) == 2:
        res_ind = [0, 1]
    else:
        fsr_estimate = np.nanmedian(np.abs(np.diff(res_freq)))
        res_ind = [0]
        for i, x in enumerate(res_freq[1:]):
            diff = abs(x - res_freq[i])
            mode_diff = round(diff / fsr_estimate)
            if mode_diff == 0:
                flag = f"At freq = {x}THz, more than one resonance with the same resonance order "
                print(flag)
            elif mode_diff >= 2:
                flag = f"Around freq = {x}THz, Missing resonances detected."
                print(flag)

            res_index = res_ind[-1] + mode_diff
            res_ind.append(res_index)
    return np.array(res_ind)


def _get_fsr(res_freq):
    """
    Adds a list of FSR values to df_fit result.
    Args:
        foms: the RingResonatorFits figures of merit

    Returns: dataframe with FSR

    """
    res_ind = _get_res_index(res_freq)

    p = np.polyfit(res_ind, res_freq, 2)
    fsr = np.abs(2 * p[0] * res_ind + p[1])
    return fsr


def _summary_dict_output(df_fit, wavelength_nm_of_interest=1560.0, std_out_list=["roundtrip_loss"]):
    freq_THz_of_interest = 3e8 / wavelength_nm_of_interest / 1e3
    index = np.argmin(np.abs(df_fit["w0_THz"] - freq_THz_of_interest))
    dict_out = df_fit.iloc[index].to_dict()
    ndict_out = {k: float(unp.nominal_values(v)) for k, v in dict_out.items()}
    for std_out in std_out_list:
        ndict_out[std_out + "_std"] = float(unp.std_devs(dict_out[std_out]))
    return ndict_out


def _nearest_peak(peaks_THz, wavelength_nm_of_interest=1560.0):
    freq_THz_of_interest = 3e8 / wavelength_nm_of_interest / 1e3
    index = np.argmin(np.abs(peaks_THz - freq_THz_of_interest))
    return peaks_THz[index]


def _plot_spectrum(x_THz, y, y_lin, ind_peaks):
    fig1, ax1 = plt.subplots(2, 1, figsize=(12, 5))
    ax1[0].plot(x_THz, y, color="navy")
    ax1[0].plot(x_THz[ind_peaks], y[ind_peaks], "x", color="red")
    ax1[0].set_ylabel("T (dB)")
    ax1[0].set_xlabel("Frequency (THz)")
    ax1[0].grid()

    ax1[1].plot(x_THz, y_lin, ".", color="navy")
    ax1[1].set_ylabel("T (linear)")
    ax1[1].set_xlabel("Frequency (THz)")
    ax1[1].grid()

    return fig1, ax1
