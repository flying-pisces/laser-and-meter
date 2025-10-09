from maskhub.analysis_functions.measurement.utils import measurement_id_to_dataset_and_measurement
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import (
    C_MPS,
    PUMP_WAVELENGTH_NM,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
from scipy.ndimage import gaussian_filter
from scipy.signal import find_peaks
from scipy.optimize import curve_fit
import numpy as np
import xarray as xr
import matplotlib.pyplot as plt


def amzi_ring_array(
        measurement_id: int,
        n_ring: int | None = 32,
        optical_in: int = 2,
        optical_out: int = 3,
        deembed_gc: bool = True,
        fft_cutoff: tuple[float, float] = (5., 250.),
        fsr_guess: float = 0.79,
        ng: float = 2.0,
        target_wavelength_nm: float = PUMP_WAVELENGTH_NM,
):
    """
    Analyze an array of ring resonators embedded in Asymmetric Mach-Zehnder Interferometers (AMZIs).

    This function extracts resonance wavelengths and coupling coefficients by fitting the group delay
    of an AMZI-embedded ring resonator array. The fitting uses the formula:

    .. math::

        \\tau = \\sum_{n} \\frac{1}{\\mathrm{FSR}} \\frac{1 - \\gamma^2}
                {1 + \\gamma^2 - 2\\gamma\\cos{2\\pi(f-f_0)/\\mathrm{FSR}}} + \\tau_0

    Parameters:
        measurement_id (int): Measurement id to analyze.
        n_ring (int): Number of rings in the array.
        optical_in (int): Optional input port.
        optical_out (int): Optional output port.
        deembed_gc (bool): Whether to de-embed grating coupler response from the measured spectra.
        fft_cutoff (tuple[float, float]): Cutoff frequencies (Hz) for FFT filtering, by default (5.0, 250.0).
        fsr_guess (float): Initial guess for Free Spectral Range in THz, by default 0.79 THz.
        ng (float): Group index of AMZI arm waveguide, by default 2.0.
        target_wavelength_nm (float): Target wavelength in nm, by default PUMP_WAVELENGTH_NM.

    Returns:
        The :code:`output` field in :code:`AnalysisFunctionOutput` is formatted as follows: ::

            {
                'resonance_wavelength_nm': List[float],     # Array of resonance wavelength [nm].
                'center_wavelength_nm': float               # Center wavelength [nm] of resonantor array
                'through_coeff': float,                     # Coupling coefficient through the bus waveguide.
                'coupling_coeff': float,                    # Coupling coefficient into the ring waveguide.
                'delay_fit_params': List[float],            # Fitted delay function parameters: [t0, f0_1, f0_2, ..., f0_n, gamma].
                'delay_fit_params_std': List[float],        # Standard deviation of fitted parameters.
                'delay_fit_residual_ps': float,             # RMS residual of delay fit in ps.
                'delay_fit_residual_mm': float,             # Delay fit residual in mm.
                'slope': float,                             # Slope of the linear fit for resonance wavelengths.
                'intercept': float,                         # Intercept of the linear fit for resonance wavelengths.
                'deviation_pm': List[float],                # Deviation of the resonance wavelengths from the linear fit.
                'rms_error_pm': float,                      # Normalized RMS error of the linear fit.
                'fsr_THz': float,                           # Free spectral range of the rings in THz.
                'amzi_delay_ps': float,                     # AMZI delay in ps.
                'is_deembeded': bool,                       # Whether the grating coupler response is de-embedded.
                'gc_envelope_polyfit_coeffs': List[float],  # Coefficients of the grating coupler response.
                'gc_envelope_r2': float,                    # R-squared value of the grating coupler response.
            }

        The :code:`meta` field in :code:`AnalysisFunctionOutput` is formatted as follows: ::

            {
                'execution_flags': List[str],               # List of execution flags.
                'n_ring': int,                              # Number of micro-rings in the array.
                'ng': float,                                # Group index of the AMZI arm waveguide.
                'target_wavelength_nm': float,              # Target wavelength in nm.
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """

    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)

    analysis_state = {
        "measurement": measurement,
        "dataset_downloaded": dataset,
        "dataset": dataset.copy(),
        "args": {
            "optical_io": (optical_in, optical_out),
            "target_wavelength_nm": target_wavelength_nm,
            "n_ring": n_ring,
            "ng": ng,
            "deembed_gc": deembed_gc,
        },
        "result": {},
        "output": {},
        "meta": {},
        "flags": [],
    }

    _deembed_gc(analysis_state)

    _prepare_dataset(analysis_state, fft_cutoff[0], fft_cutoff[1], fsr_guess)

    _get_resonances(analysis_state)

    _generate_summary_plot(analysis_state)

    _generate_supplementary_plots(analysis_state)

    _prepare_output(analysis_state)

    return AnalysisFunctionOutput(
        output=analysis_state['output'],
        meta=analysis_state['meta'],
        summary_plot=matplotlib_fig_to_png(analysis_state['summary_plot']),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state['supplementary_plots']),
        measurement_id=measurement_id,
    )


def _get_r_squared(fit, data):
    """Calculate R-squared value for the fit"""
    residuals = data - fit
    ss_res = np.sum(residuals ** 2)
    ss_tot = np.sum((data - np.mean(data)) ** 2)
    r_squared = 1 - (ss_res / ss_tot)

    return r_squared


def _deembed_gc(analysis_state):
    dataset = analysis_state['dataset']
    dataset = dataset.assign_coords(
        input=dataset.input.values.astype(int),
        output=dataset.output.values.astype(int)
    )
    dataset['optical_power_mW'] = 10 ** (dataset.optical_power_dBm / 10)

    pwr_mW_total = dataset.sel(input=analysis_state['args']['optical_io'][0]).sum(dim='output').optical_power_mW.values
    pwr_dBm_total = 10 * np.log10(pwr_mW_total)
    wlen = dataset.wavelength_nm.values

    coeffs = np.polyfit(wlen/1e3, pwr_dBm_total, 5)
    pwr_dBm_fit = np.polyval(coeffs, wlen/1e3)
    r2 = _get_r_squared(pwr_dBm_fit, pwr_dBm_total)

    analysis_state['result']['gc_envelope_r2'] = r2
    if r2 > 0.9 and analysis_state['args']['deembed_gc']:
        analysis_state['result']['is_deembeded'] = True
        analysis_state['result']['gc_envelope'] = pwr_dBm_fit
        analysis_state['result']['gc_envelope_coeffs'] = coeffs
    else:
        analysis_state['result']['is_deembeded'] = False
        analysis_state['result']['gc_envelope'] = np.full_like(wlen, np.nanmax(pwr_dBm_fit))
        analysis_state['result']['gc_envelope_coeffs'] = None
        analysis_state['flags'].append('GC_DEEMBED_FAILED')

    dataset['optical_power_dBm_de'] = dataset.optical_power_dBm - analysis_state['result']['gc_envelope']
    analysis_state['dataset'] = dataset


def _estimate_fsr(x, y, fsr_guess):
    y_fft = np.fft.fft(y - np.mean(y))
    x_fft = np.fft.fftfreq(len(x), x[1] - x[0])

    max_pos = np.argmax(np.abs(y_fft))
    estimated_fsr = np.abs(1 / x_fft[max_pos])

    return (estimated_fsr * np.round(fsr_guess / estimated_fsr) if fsr_guess is not None
            else estimated_fsr)


def _prepare_dataset(analysis_state, lowcut=5., highcut=250., fsr_guess=0.79):
    # ------------------------------------------------------------
    # Remove half of Fourier domain
    # ------------------------------------------------------------
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values
    pwr = 10 ** (
        dataset.sel(
            input=analysis_state['args']['optical_io'][0],
            output=analysis_state['args']['optical_io'][1]
        ).optical_power_dBm_de.values / 10
    )

    x = np.linspace(C_MPS / wlen[-1] * 1e-3, C_MPS / wlen[0] * 1e-3, len(wlen))
    y = np.interp(x, C_MPS / wlen[::-1] * 1e-3, pwr[::-1])

    x_fft = np.fft.fftfreq(len(x), x[1] - x[0])
    y_fft = np.fft.fft(y)

    mask = (lowcut < np.abs(x_fft)) & (highcut > np.abs(x_fft))
    mask[len(mask) // 2:] = 0

    y_fft_filtered = y_fft * mask

    # ------------------------------------------------------------
    # Calculate delay
    # ------------------------------------------------------------
    y_filtered = np.fft.ifft(y_fft_filtered)
    phase = np.unwrap(np.angle(y_filtered))
    delay_ps = np.abs(np.gradient(phase, x)) / (2 * np.pi)  # delay in ps

    analysis_state['result']['delay_ps'] = delay_ps

    # ------------------------------------------------------------
    # Estimate FSR
    # ------------------------------------------------------------
    estimated_fsr = _estimate_fsr(x, delay_ps, fsr_guess)

    analysis_state['result']['estimated_fsr'] = estimated_fsr

    # ------------------------------------------------------------
    # Save
    # ------------------------------------------------------------
    da = xr.DataArray(
        delay_ps,
        coords={"frequency_THz": x},
        dims=["frequency_THz"],
    )

    analysis_state['result']['delay_ps'] = da


def _delay_function(f, fsr, t0, f0, gamma):
    """
    Returns:
        group delay of a single ring resonator [sec]
    Args:
        f: frequency domain [Hz]
        fsr: free spectral range in frequency domain [Hz]
        t0: group delay of the AMZI arm [sec]
        f0: resonance frequencies of the rings [Hz]
        gamma: sqrt of the through coupling coefficient
    """

    return 1 / fsr * (1 - gamma ** 2) / (1 + gamma ** 2 - 2 * gamma * np.cos(2 * np.pi * (f-f0)/fsr)) + t0


def _delay_function_multi(f, fsr, t0, *params):
    """
    Returns:
        group delay of a ring array (sum of individual ring resonators) [sec]
    Args:
        f: frequency domain [Hz]
        fsr: free spectral range in frequency domain [Hz]
        t0: group delay of the AMZI arm [sec]
        params: array of resonance frequencies of the rings and gamma
    """
    n = len(params) - 1
    gamma = params[-1]

    result = np.zeros_like(f)
    for i in range(n):
        # f_n = np.sum(params[:i+1])
        f_n = params[i]
        result += _delay_function(f, fsr, t0 / n, f_n, gamma)

    return result


def _get_resonances(analysis_state, target_wavelength_nm=None):
    if target_wavelength_nm is None:
        target_wavelength_nm = PUMP_WAVELENGTH_NM
    target_freq_THz = C_MPS / (target_wavelength_nm * 1e-9) / 1e12
    n_ring = analysis_state['args']['n_ring']

    # ------------------------------------------------------------
    # guess initial parameters
    # ------------------------------------------------------------
    delay = analysis_state['result']['delay_ps']
    freq = delay.frequency_THz.values

    # 1. Heavy smoothing and finding domain if interest (closest to target frequency)
    y0 = gaussian_filter(delay, sigma=len(delay)/(freq[-1] - freq[0] * 0.025))
    y = (y0 - y0.min()) / (y0.max() - y0.min())

    dips, _ = find_peaks(-y+1, height=0.5)

    closest_two_indices = np.sort(np.argsort(np.abs(freq[dips] - target_freq_THz))[:2])
    f_dom = freq[dips[closest_two_indices[0]]:dips[closest_two_indices[1]]]
    y_dom = delay[dips[closest_two_indices[0]]:dips[closest_two_indices[1]]]

    # Find indices where y_fit is above its maximum value
    mask = y_dom > 0.5 * y_dom.max()
    start, end = f_dom[np.where(mask)[0][0]], f_dom[np.where(mask)[0][-1]]
    step = (end - start) / (n_ring - 5 + 4 * 0.5)
    f0_list = np.linspace(start, end, n_ring)

    estimated_fsr = analysis_state['result']['estimated_fsr']
    initial_guess = [
        estimated_fsr,
        y_dom.values.min() * 2 / 3,
        *f0_list,
        0.9
    ]

    analysis_state['result']['f_dom'] = f_dom
    analysis_state['result']['y_dom'] = y_dom

    # ------------------------------------------------------------
    # perform fitting: background, resonances, gamma
    # ------------------------------------------------------------
    bounds = [
        [0, start - step],
        [y_dom.values.min(), start + step]
    ]
    bounds[0].extend([start - step] * (n_ring - 1))
    bounds[1].extend([end + step] * (n_ring - 1))
    bounds[0].extend([0.5])
    bounds[1].extend([1])

    popt, pcov = curve_fit(
        lambda f, *params: _delay_function_multi(f, estimated_fsr, *params),
        f_dom, y_dom.values, p0=initial_guess[1:], bounds=bounds, maxfev=10000
    )

    analysis_state['result']['delay_fit_params'] = popt
    analysis_state['result']['delay_fit_params_std'] = np.sqrt(np.diag(pcov))
    analysis_state['result']['delay_fit_gamma'] = popt[-1]
    analysis_state['result']['delay_fit_delay_0_ps'] = popt[0]
    analysis_state['result']['coupling_coeff'] = 1 - popt[-1] ** 2
    analysis_state['result']['through_coeff'] = np.abs(popt[-1])
    analysis_state['result']['delay_fit_residual_ps'] = np.sqrt(
        np.mean((_delay_function_multi(f_dom, estimated_fsr, *popt) - y_dom.values) ** 2)
    )
    ng = analysis_state['args']['ng']
    analysis_state['result']['delay_fit_residual_mm'] = analysis_state['result']['delay_fit_residual_ps'] * C_MPS / ng * 1e-9

    # ------------------------------------------------------------
    # perform linear fit
    # ------------------------------------------------------------
    # resonances_nm = np.sort(C_MPS / np.cumsum(popt[1:-1])) * 1e-3
    resonances_nm = np.sort(C_MPS / popt[1:-1]) * 1e-3
    slope, intercept = np.polyfit(np.arange(2, len(resonances_nm) - 2), resonances_nm[2:-2], 1)

    analysis_state['result']['resonance_wavelength_nm'] = resonances_nm
    analysis_state['result']['center_wavelength_nm'] = np.mean(resonances_nm)
    analysis_state['result']['slope'] = slope
    analysis_state['result']['intercept'] = intercept

    deviation = resonances_nm - np.polyval([slope, intercept], np.arange(len(resonances_nm)))
    analysis_state['result']['deviation_pm'] = deviation * 1e3
    analysis_state['result']['rms_error_pm'] = np.sqrt(np.mean(deviation[2:-2] ** 2)) * 1e3


def _generate_summary_plot(analysis_state):
    result = analysis_state['result']
    fig, axs = plt.subplots(1, 2, figsize=(10, 5))

    wlen = C_MPS / result['f_dom'][::-1] * 1e-3
    delay = _delay_function_multi(result['f_dom'], result['estimated_fsr'], *result['delay_fit_params'])[::-1]

    axs[0].plot(wlen, result['y_dom'][::-1], color="navy", label='Data')
    axs[0].plot(wlen, delay, '--', color="red", label='Fit')
    axs[0].set_xlabel('Wavelength (nm)')
    axs[0].set_ylabel('Delay (ps)')
    axs[0].axvline(x=result['center_wavelength_nm'], color='k', linestyle='--', label=f'Center: {result["center_wavelength_nm"]:.3f} nm')
    axs[0].axvline(
        x=analysis_state['args']['target_wavelength_nm'], color='g', linestyle='--',
        label=f'Target: {analysis_state["args"]["target_wavelength_nm"]:.3f} nm'
    )

    ax2 = axs[0].twinx()
    ax2.set_ylabel('Delay length (mm)')
    y1_min, y1_max = axs[0].get_ylim()
    ng = analysis_state['args']['ng']
    ax2.set_ylim(y1_min * C_MPS / ng * 1e-9, y1_max * C_MPS / ng * 1e-9)
    axs[0].set_title(f"RMS Residual: {result['delay_fit_residual_ps']:.5} ps")

    resonances_nm = result['resonance_wavelength_nm']
    slope, intercept = result['slope'], result['intercept']
    axs[1].plot(np.arange(len(resonances_nm)), resonances_nm, 'o', color="navy", label='Resonances')
    axs[1].plot(
        np.arange(len(resonances_nm)),
        np.polyval([slope, intercept], np.arange(len(resonances_nm))),
        label='Linear fit', color='red'
    )
    axs[1].set_xlabel('Index of ring (#)')
    axs[1].set_ylabel('Resonance wavelength (nm)')
    axs[1].set_title(f"RMS Residual: {result['rms_error_pm']:.5} pm")

    for ax in axs:
        ax.grid()
        ax.legend()

    measurement = analysis_state['measurement']
    fig.suptitle(
        f"amzi_ring_array Analysis on mid#{measurement.id}\n"
        f"{measurement.device.cell.name} (n_ring={analysis_state['args']['n_ring']})\n"
        f"Wafer: {measurement.meta['wafer']}, {measurement.meta['die']}"
    )
    fig.tight_layout()
    plt.close()

    analysis_state['summary_plot'] = fig


def _generate_supplementary_plots(analysis_state):
    fig, ax = plt.subplots(figsize=(12, 5))

    result = analysis_state['result']
    delay_full = result['delay_ps']
    w_full = C_MPS / delay_full.frequency_THz.values[::-1] * 1e-3
    wdom = C_MPS / result['f_dom'][::-1] * 1e-3

    delay_fit = _delay_function_multi(result['f_dom'], result['estimated_fsr'], *result['delay_fit_params'])

    ax.plot(w_full, delay_full[::-1], label='Data', zorder=1, color="navy")
    ax.plot(wdom, delay_fit[::-1], label='Fit', zorder=2, color="red")

    ax.axvspan(w_full[0], wdom[0], color='gray', alpha=0.3)
    ax.axvspan(wdom[-1], w_full[-1], color='gray', alpha=0.3)
    ax.set_ylim(0, delay_fit.max() * 1.5)
    ax.axvline(x=result['center_wavelength_nm'], color='k', linestyle='--', label='Center wavelength', zorder=0)
    ax.text(result['center_wavelength_nm'], ax.get_ylim()[1], f"{result['center_wavelength_nm']:.3f} nm", rotation=90, va="top", ha="right")
    ax.axvline(x=analysis_state['args']['target_wavelength_nm'], color='g', linestyle='--', label='Target wavelength', zorder=0)
    ax.text(
        analysis_state['args']['target_wavelength_nm'], ax.get_ylim()[1],
        f"{analysis_state['args']['target_wavelength_nm']:.3f} nm",
        rotation=90, va="top", ha="right"
    )

    f0s = result['delay_fit_params'][1:-1]
    for f0 in f0s:
        ax.plot(
            wdom,
            _delay_function(result['f_dom'], result['estimated_fsr'], result['delay_fit_delay_0_ps'], f0, result['delay_fit_gamma'])[::-1],
            '-', alpha=0.5, color=plt.cm.rainbow(f0s.tolist()[::-1].index(f0)/len(f0s))
        )
        ax.axvline(x=C_MPS / f0 * 1e-3, color='k', linestyle='--', alpha=0.1)
    ax.axhline(result['delay_fit_delay_0_ps'], color='k', linestyle='--', label='AMZI imbalance')
    ax.set_xlim(
        C_MPS / (C_MPS / result['center_wavelength_nm'] * 1e-3 + 1.5 * result['estimated_fsr']) * 1e-3,
        C_MPS / (C_MPS / result['center_wavelength_nm'] * 1e-3 - 1.5 * result['estimated_fsr']) * 1e-3,
    )
    ax.grid()
    ax.set_xlabel('Wavelength (nm)')
    ax.set_ylabel('Delay (ps)')
    ax.legend()
    measurement = analysis_state['measurement']
    fig.suptitle(
        f"Supplementary plots on mid#{measurement.id}\n"
        f"{measurement.device.cell.name} (n_ring={analysis_state['args']['n_ring']})\n"
        f"Wafer: {measurement.meta['wafer']}, {measurement.meta['die']}"
    )
    ax_r = ax.twinx()
    ax_r.set_ylabel('Delay length (mm)')
    y1_min, y1_max = ax.get_ylim()
    ng = analysis_state['args']['ng']
    ax_r.set_ylim(y1_min * C_MPS / ng * 1e-9, y1_max * C_MPS / ng * 1e-9)
    ax.set_title(f"RMS Residual: {result['delay_fit_residual_ps']:.5} ps")
    fig.tight_layout()
    plt.close()

    fig2, ax2 = plt.subplots(figsize=(10, 4))
    deviation = result['deviation_pm']
    ax2.axhspan(-result['rms_error_pm'], result['rms_error_pm'], color='gray', alpha=0.3, label=f"RMS: $\pm${result['rms_error_pm']:.3} pm")
    ax2.bar(np.arange(len(deviation)), deviation, color="navy", label="deviation")
    ax2.set_xticks(np.arange(len(deviation)))
    ax2.set_xlabel('Index of ring (#)')
    ax2.set_ylabel('Deviation (pm)')
    ax2.set_title('Resonance deviation from linear fit')
    ax2.grid()
    ax2.legend()
    fig2.suptitle(
        f"Supplementary plots on mid#{measurement.id}\n"
        f"{measurement.device.cell.name} (n_ring={analysis_state['args']['n_ring']})\n"
        f"Wafer: {measurement.meta['wafer']}, {measurement.meta['die']}"
    )
    fig2.tight_layout()
    plt.close()

    analysis_state['supplementary_plots'] = {"Fitting detail": fig, "Resonance deviation": fig2}


def _prepare_output(analysis_state):
    result = analysis_state['result']
    output = {
        "resonance_wavelength_nm": [float(val) for val in result['resonance_wavelength_nm']],
        "center_wavelength_nm": float(result['center_wavelength_nm']),
        "through_coeff": float(result['through_coeff']),
        "coupling_coeff": float(result['coupling_coeff']),
        "delay_fit_params": [float(val) for val in result['delay_fit_params']],
        "delay_fit_params_std": [float(val) for val in result['delay_fit_params_std']],
        "delay_fit_residual_ps": float(result['delay_fit_residual_ps']),
        "delay_fit_residual_mm": float(result['delay_fit_residual_mm']),
        "slope": float(result['slope']),
        "intercept": float(result['intercept']),
        "deviation_pm": [float(val) for val in result['deviation_pm']],
        "rms_error_pm": float(result['rms_error_pm']),
        "fsr_THz": float(result['estimated_fsr']),
        "amzi_delay_ps": float(result['delay_fit_delay_0_ps']),
        "is_deembeded": bool(result['is_deembeded']),
        "gc_envelope_polyfit_coeffs": (
            [float(val) for val in result['gc_envelope_coeffs']]
            if result['gc_envelope_coeffs'] is not None
            else None
        ),
        "gc_envelope_r2": float(result['gc_envelope_r2']),
        "off_to_target_nm": float(result['center_wavelength_nm'] - analysis_state['args']['target_wavelength_nm']),
    }
    meta = {
        "execution_flags": analysis_state['flags'],
        "n_ring": int(analysis_state['args']['n_ring']),
        "ng": float(analysis_state['args']['ng']),
        "target_wavelength_nm": float(analysis_state['args']['target_wavelength_nm']),
    }

    analysis_state['output'] = output
    analysis_state['meta'] = meta


if __name__ == "__main__":
    measurement_id = 13404077
    result = amzi_ring_array(measurement_id)
    print(result.output)
    print(result.meta)
