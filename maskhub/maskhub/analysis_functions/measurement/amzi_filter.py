from maskhub.analysis_functions.measurement.utils import (
    measurement_id_to_dataset_and_measurement,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.utils.constants import (
    PUMP_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    SIGNAL_WAVELENGTH_NM,
)
from maskhub.core import configs

import numpy as np
import matplotlib.pyplot as plt
import colorcet as cc
from scipy.optimize import curve_fit
from itertools import product

WAVELENGTH_NM = {
    'herald': HERALD_WAVELENGTH_NM,
    'signal': SIGNAL_WAVELENGTH_NM,
    'pump': PUMP_WAVELENGTH_NM,
}


def log_supergaussian(x, a, x0, sigma, n, c):
    return 10 * np.log10(supergaussian(x, a, x0, sigma, n, c))


def supergaussian(x, a, x0, sigma, n, c):
    return a * np.exp(-(((x - x0) / sigma) ** 2) ** n) + c


def amzi_filter(
    measurement_id: int,
    optical_in: int | None = None,
    noise_floor_dBm: float = -100,
    threshold_dB: float = -10,
    deembed_gc: bool = True,
    pump_out: int | None = None,
    herald_out: int | None = None,
    signal_out: int | None = None,
    raman_out: int | None = None,
    probe_out: int | None = None,
    **kwargs,
) -> dict:
    """
    Find the passband center and edges of the AMZI filter network.

    Args:
        measurement_id: The measurement ID.
        optical_in: The main optical input port. If not provided, the function will automatically find the main input port.
        noise_floor_dBm: The noise floor in dBm.
        threshold_dB: The threshold in dB to define the edge of passband.
        deembed_gc: Whether to deembed the GC.
        **kwargs: The keyword arguments.

    Returns:
        The :code:'output' field is formatted as follows:
        ::
            {
                'is_deembeded': bool,                # Whether the GC is deembedded successfully.
                'gc_envelope_coeffs': list[float],   # The polyfit coefficients of the GC envelope.
                '_out_center_nm': float,             # The center wavelength of the output port.
                '_out_distance_to_target_nm': float, # The distance to the target wavelength of the output port.
                '_out_bandedge_left_nm': float,      # The left edge of the passband of the output port.
                '_out_bandedge_right_nm': float,     # The right edge of the passband of the output port.
                '_out_bandwidth_nm': float,          # The bandwidth of the passband of the output port.
                '_out_center_power_dBm': float,      # The center power of the output port.
                '_out_fit_params': list[float],      # The polyfit parameters of the output port.
                '_out_fit_params_std': list[float],  # The polyfit standard deviation of the output port.
                '_out_fit_r_squared': float,         # The polyfit R-squared value of the output port.
            }
        for all the output ports given in kwargs.

        The :code:'meta' field is formatted as the same as the :code:'output' field,
        but for all the input-output pairs in the measurement. Plus,
        ::
            {
                'execution_flags': list[str],      # The list of execution flags.
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    dataset = dataset.where(dataset.optical_power_dBm > noise_floor_dBm, np.nan).interpolate_na(dim='wavelength_nm', method='linear')
    # Convert input and output coordinates to int
    dataset = dataset.assign_coords(
        input=dataset.input.values.astype(int),
        output=dataset.output.values.astype(int)
    )
    optical_out = {
        "pump_out": pump_out,
        "herald_out": herald_out,
        "signal_out": signal_out,
        "raman_out": raman_out,
        "probe_out": probe_out,
    }
    # Initialize analysis state
    analysis_state = {
        'measurement_id': measurement_id,
        'measurement': measurement,
        'dataset_downloaded': dataset,
        'dataset': dataset.copy(),
        'optical_in': optical_in,
        'optical_out': {port: key for key, port in optical_out.items()},
        'result': {},
        'args': {'noise_floor_dBm': noise_floor_dBm, 'threshold_dB': threshold_dB},
        'flags': [],
    }
    analysis_state['dataset']['optical_power_mW'] = 10 ** (analysis_state['dataset'].optical_power_dBm / 10)

    if deembed_gc:
        _deembed_gc(analysis_state)

    _analyze_filters(analysis_state)

    _fit(analysis_state)

    _generate_summary_plot(analysis_state)

    _generate_supplementary_plots(analysis_state)

    _prepare_output(analysis_state)

    return AnalysisFunctionOutput(
        output=analysis_state['output'],
        meta={'execution_flags': analysis_state['flags'], **analysis_state['meta']},
        summary_plot=matplotlib_fig_to_png(analysis_state['summary_fig']),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state['supplementary_figs']),
        measurement_id=measurement_id,
    )


def _deembed_gc(analysis_state):
    """
    Deembed the GC from the data.

    *Protocol*
    - Find the main input port by the highest total power.
    - Fit the total output power by a 3rd order polynomial.
    - Check the R-squared value of the fit.
    - If the r2 > 0.99, assuming all output ports are measured.
    - Deembed the GC envelope (=total power) from the data.
    - If fails, add a execution flag.

    """
    dataset = analysis_state['dataset']

    # find the main input port if not provided
    if analysis_state['optical_in'] is None:
        total_power = 0
        for o_in in dataset.input.values:
            data_mW_total = dataset.sel(input=o_in).sum(dim='output').optical_power_mW.values
            if np.mean(data_mW_total) > total_power:
                total_power = np.mean(data_mW_total)
                analysis_state['optical_in'] = o_in

    # get total output power
    data_mW_total = (
        dataset.sel(input=analysis_state['optical_in'])
        .sum(dim='output')
        .optical_power_mW.values
    )
    data_dBm_total = 10 * np.log10(data_mW_total)
    wlen = dataset.wavelength_nm.values

    # fit the total power by a 3rd order polynomial
    coeffs = np.polyfit(wlen, data_dBm_total, 3)
    data_dBm_fit = np.polyval(coeffs, wlen)
    r2 = _get_r_squared(data_dBm_fit, data_dBm_total)

    if r2 > 0.99:
        # deembed the GC
        analysis_state['result']['is_deembeded'] = True
        analysis_state['result']['gc_envelope'] = data_dBm_total
        analysis_state['result']['gc_envelope_coeffs'] = coeffs
    else:
        # if fails, normalize max power, add a execution flag
        analysis_state['result']['is_deembeded'] = False
        analysis_state['result']['gc_envelope'] = np.full_like(wlen, np.nanmax(data_dBm_total))
        analysis_state['result']['gc_envelope_coeffs'] = None
        analysis_state['flags'].append('GC_DEEMBED_FAILED')

    return


def _analyze_filters(analysis_state):
    """
    Analyze the passband of the AMZI filter network for each input-output pair.

    *Protocol*
    - Find the rising/falling edges of the passband from the raw (not deembeded) data.
    - Find the closest passband center to the target wavelength.
    - Refine passband parameters
    - If output port is given in kwargs, regard it as important io pair and include it in the summary plot.
    """
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values
    threshold_dB = analysis_state['args']['threshold_dB']

    for o_in, o_out in product(dataset.input.values, dataset.output.values):
        # check if data exists for this input-output pair
        data_dBm_raw = dataset.sel(input=o_in, output=o_out).optical_power_dBm.values
        if np.isnan(data_dBm_raw).all() or (data_dBm_raw == 0).all():
            continue

        data_dBm = data_dBm_raw - analysis_state['result']['gc_envelope']  # gc deembeded data

        # rough passband finding using raw data
        threshold_val = np.nanmax(data_dBm_raw) + threshold_dB
        rising_edges = [i for i in range(len(data_dBm_raw)-1) if (data_dBm_raw[i] < threshold_val) and (data_dBm_raw[i+1] > threshold_val)]

        band_edges = []
        band_centers = []
        for rising_edge in rising_edges:
            falling_edges = [
                j for j in range(rising_edge, len(data_dBm_raw)-1)
                if (data_dBm_raw[j] > threshold_val) and (data_dBm_raw[j+1] < threshold_val)
            ]
            if len(falling_edges) > 0:
                falling_edge = falling_edges[0]
                band_edges.append([rising_edge, falling_edge])
                band_centers.append(round((rising_edge + falling_edge)/2))

        # find the target wavelength (if not provided, use the highest passband center)
        if len(band_centers) == 0:
            print(f"No passband center found for Optical IO: ({o_in}, {o_out})")
            continue

        if o_in == analysis_state['optical_in'] and o_out in analysis_state['optical_out']:
            port_name = analysis_state['optical_out'][o_out]
            target_nm = WAVELENGTH_NM.get(port_name.removesuffix("_out"), wlen[np.argmax(data_dBm_raw)])
        else:
            target_nm = wlen[np.argmax(data_dBm_raw)]

        # find the closest passband center to the target wavelength
        closest_index = band_centers[np.argmin(np.abs(wlen[band_centers] - target_nm))]

        # refine filter passband parameters
        left_edges = [
            i for i in range(closest_index)
            if data_dBm[i-1] < data_dBm[closest_index] + threshold_dB
            and data_dBm[i] >= data_dBm[closest_index] + threshold_dB
        ]
        if len(left_edges) == 0 or left_edges[-1] == 0:
            print(f"No left edge found for Optical IO: ({o_in}, {o_out})")
            continue
        left_edge = left_edges[-1]

        right_edges = [
            i for i in range(closest_index, len(data_dBm)-1)
            if data_dBm[i] >= data_dBm[closest_index] + threshold_dB
            and data_dBm[i+1] < data_dBm[closest_index] + threshold_dB
        ]
        if len(right_edges) == 0 or right_edges[0] == len(data_dBm)-1:
            print(f"No right edge found for Optical IO: ({o_in}, {o_out})")
            continue
        right_edge = right_edges[0]

        analysis_state['result'][(o_in, o_out)] = {
            'i_left': int(left_edge),
            'i_right': int(right_edge),
            'i_center': int(np.round((left_edge + right_edge) / 2)),
            'i_target': closest_index,
            'in_summary': o_in == analysis_state['optical_in'] and o_out in analysis_state['optical_out'],
        }
        analysis_state['result']['io_summary'] = [
            (o_in, o_out) for o_in, o_out in product(dataset.input.values, dataset.output.values)
            if o_in == analysis_state['optical_in'] and o_out in analysis_state['optical_out']
        ]

    return


def _get_r_squared(fit, data):
    """Calculate R-squared value for the fit"""
    residuals = data - fit
    ss_res = np.sum(residuals ** 2)
    ss_tot = np.sum((data - np.mean(data)) ** 2)
    r_squared = 1 - (ss_res / ss_tot)

    return r_squared


def _fit(analysis_state):
    """
    Fit the passband of the AMZI filter network for each input-output pair.
    Data in dB (deembeded), fit function is log(supergaussian).
    """
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values

    for o_in, o_out in product(dataset.input.values, dataset.output.values):
        # check if data exists for this input-output pair
        data_mW_raw = dataset.sel(input=o_in, output=o_out).optical_power_mW.values
        if np.isnan(data_mW_raw).all() or (data_mW_raw == 0).all() or (o_in, o_out) not in analysis_state['result']:
            continue

        # convert to dBm
        data_dBm_raw = 10 * np.log10(data_mW_raw)
        data_dBm = data_dBm_raw - analysis_state['result']['gc_envelope']

        indices = analysis_state['result'][(o_in, o_out)]
        left, right, center = indices['i_left'], indices['i_right'], indices['i_center']
        fit_range = [center - 2 * (center - left), center + 2 * (right - center)]

        wlen_to_fit = wlen[int(fit_range[0]):int(fit_range[1])]
        data_to_fit = data_dBm[int(fit_range[0]):int(fit_range[1])]

        initial_guess = [0.95, np.mean(wlen_to_fit), np.std(wlen_to_fit) / 2 * 1.2, 2.4, 0.01]
        bounds = (
            [0.5, 1500, 0.001, 1, 0],
            [1.5, 1600, 20.0, 20, 0.1]
        )
        popt, pcov = curve_fit(log_supergaussian, wlen_to_fit, data_to_fit, p0=initial_guess, bounds=bounds, maxfev=3000)

        analysis_state['result'][(o_in, o_out)]['fit_range'] = wlen_to_fit
        analysis_state['result'][(o_in, o_out)]['fit_params'] = popt
        analysis_state['result'][(o_in, o_out)]['fit_params_std'] = np.sqrt(np.diag(pcov))
        analysis_state['result'][(o_in, o_out)]['fit_r_squared'] = _get_r_squared(
            log_supergaussian(wlen_to_fit, *popt), data_to_fit
        )

    return


def _generate_summary_plot(analysis_state):
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values

    fig = plt.subplots(figsize=(9, 6))
    for i, (o_in, o_out) in enumerate(analysis_state['result']['io_summary']):
        result = analysis_state['result'][(o_in, o_out)]

        data_mW_raw = dataset.sel(input=o_in, output=o_out).optical_power_mW.values
        if np.isnan(data_mW_raw).all() or (data_mW_raw == 0).all():
            continue

        data_dBm_raw = 10 * np.log10(data_mW_raw)
        data_dBm = data_dBm_raw - analysis_state['result']['gc_envelope']

        port_name = analysis_state['optical_out'][o_out]
        plt.plot(wlen, data_dBm, color=cc.glasbey_hv[i], label=f"{port_name}: Port {o_out}")
        plt.scatter(
            wlen[result['i_center']], data_dBm[result['i_center']],
            color=cc.glasbey_hv[i], marker='o', edgecolors='black', zorder=3, label=f"{o_out} center"
        )
        plt.axvspan(
            wlen[result['i_left']], wlen[result['i_right']],
            color=cc.glasbey_hv[i], alpha=0.25, zorder=0
        )
        plt.scatter(
            wlen[[result['i_left'], result['i_right']]], data_dBm[[result['i_left'], result['i_right']]],
            color=cc.glasbey_hv[i], marker='x', zorder=3, label=f"{o_out} {analysis_state['args']['threshold_dB']} dB edge"
        )
        target_nm = wlen[result['i_target']]
        plt.axvline(x=target_nm, color=cc.glasbey_hv[i], linestyle='--', zorder=1, label=f"Target: {target_nm:.2f} nm")

    plt.legend()
    plt.grid()
    plt.xlabel('Wavelength (nm)')
    plt.ylabel('Optical Power (dB)')
    plt.text(0.02, 0.98, f'MaskHub v{configs.VERSION}', transform=fig[0].transFigure,
             ha='left', va='top', fontfamily='monospace', fontsize=9)
    title = (
        f"AMZI_FILTER on {analysis_state['measurement'].device.cell.name} (mid#{analysis_state['measurement_id']})\n"
        f"Wafer: {analysis_state['measurement'].meta['wafer']}, {analysis_state['measurement'].meta['die']}")
    plt.title(title)
    plt.xlim(1500, 1600)
    plt.tight_layout()
    # plt.show()
    plt.close()

    analysis_state['summary_fig'] = fig[0]

    return


def _generate_supplementary_plots(analysis_state):
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values

    figs = {}
    for i, (o_in, o_out) in enumerate(product(dataset.input.values, dataset.output.values)):
        # check if data exists for this input-output pair
        data_mW_raw = dataset.sel(input=o_in, output=o_out).optical_power_mW.values
        if np.isnan(data_mW_raw).all() or (data_mW_raw == 0).all() or (o_in, o_out) not in analysis_state['result']:
            continue

        fig, axs = plt.subplots(2, 1, figsize=(9, 6))
        data_dBm_raw = 10 * np.log10(data_mW_raw)
        data_dBm = data_dBm_raw - analysis_state['result']['gc_envelope']

        result = analysis_state['result'][(o_in, o_out)]
        port_name = analysis_state['optical_out'].get(o_out, "")
        axs[0].plot(wlen, data_dBm_raw, color=cc.glasbey_hv[i], label=f"{port_name} power (raw)")
        axs[0].scatter(
            wlen[result['i_center']], data_dBm_raw[result['i_center']],
            color=cc.glasbey_hv[i], marker='o', edgecolors='black', zorder=3, label=f"{port_name} passband center"
        )
        axs[0].axvspan(wlen[0], wlen[result['i_left']], color='gray', alpha=0.25, zorder=0)
        axs[0].axvspan(wlen[result['i_right']], wlen[-1], color='gray', alpha=0.25, zorder=0)
        axs[0].scatter(
            wlen[[result['i_left'], result['i_right']]], data_dBm_raw[[result['i_left'], result['i_right']]],
            color=cc.glasbey_hv[i], marker='x', zorder=3, label=f"{port_name} {analysis_state['args']['threshold_dB']} dB edge"
        )
        if analysis_state['result']['is_deembeded']:
            axs[0].plot(wlen, analysis_state['result']['gc_envelope'], color='gray', linestyle='--', zorder=1, label="GC envelope")
        axs[0].set_ylabel('Optical Power (dBm)')

        axs[1].plot(wlen, data_dBm, '.', color=cc.glasbey_hv[i], label=f"{port_name} power (normalized)", alpha=0.5)
        axs[1].plot(
            result['fit_range'], log_supergaussian(result['fit_range'], *result['fit_params']),
            color='navy', label=f"{port_name} Super-Gaussian fit"
        )
        axs[1].set_ylabel('Normalized Optical Power (dB)')

        for ax in axs:
            target_nm = wlen[result['i_target']]
            ax.axvline(x=target_nm, color='k', linestyle='--', zorder=1, label=f"Target: {target_nm:.2f} nm")
            ax.legend()
            ax.grid()
            ax.set_xlabel('Wavelength (nm)')
            ax.set_xlim(1500, 1600)
        plt.suptitle(
            f"AMZI_FILTER on {analysis_state['measurement'].device.cell.name} (mid#{analysis_state['measurement_id']})\n"
            f"Wafer: {analysis_state['measurement'].meta['wafer']}, {analysis_state['measurement'].meta['die']}\n"
            f"Optical IO: ({o_in}, {o_out})"
        )
        plt.tight_layout()
        plt.close()
        figs[f"Optical_IO_{o_in}_{o_out}"] = fig

    analysis_state['supplementary_figs'] = figs

    return


def _prepare_output(analysis_state):
    dataset = analysis_state['dataset']
    wlen = dataset.wavelength_nm.values
    result = analysis_state['result']
    output = {
        'is_deembeded': result['is_deembeded'],
        # 'gc_envelope': result['gc_envelope'].tolist(),
        'gc_envelope_coeffs': result['gc_envelope_coeffs'].tolist() if result['gc_envelope_coeffs'] is not None else None,
    }
    meta = {}
    missing_important_io = [
        (o_in, o_out)
        for (o_in, o_out) in analysis_state['result']['io_summary']
        if (o_in, o_out) not in analysis_state['result']
    ]
    if len(missing_important_io) > 0:
        analysis_state['flags'].append(f"MISSING_RESULTS: {missing_important_io}")

    for o_in, o_out in product(dataset.input.values, dataset.output.values):
        result_io = result.get((o_in, o_out), None)
        if result_io is None:
            continue

        dataset_io = dataset.sel(input=o_in, output=o_out)

        if (o_in, o_out) in analysis_state['result']['io_summary']:
            port_name = analysis_state['optical_out'][o_out]
            output[f"{port_name}_center_nm"] = float(wlen[result_io['i_center']])
            if WAVELENGTH_NM.get(port_name.removesuffix("_out"), None) is not None:
                output[f"{port_name}_distance_to_target_nm"] = float(
                    wlen[result_io['i_center']] - WAVELENGTH_NM[port_name.removesuffix("_out")]
                )
            output[f"{port_name}_bandedge_left_nm"] = float(wlen[result_io['i_left']])
            output[f"{port_name}_bandedge_right_nm"] = float(wlen[result_io['i_right']])
            output[f"{port_name}_bandwidth_nm"] = float(wlen[result_io['i_right']] - wlen[result_io['i_left']])
            output[f"{port_name}_center_power_dBm"] = float(10 * np.log10(dataset_io.optical_power_mW.values[result_io['i_center']]))
            output[f"{port_name}_fit_params"] = result_io['fit_params'].tolist()
            output[f"{port_name}_fit_params_std"] = result_io['fit_params_std'].tolist()
            output[f"{port_name}_fit_r_squared"] = float(result_io['fit_r_squared'])
        else:
            meta[f"io_{o_in}_{o_out}_center_nm"] = wlen[result_io['i_center']]
            meta[f"io_{o_in}_{o_out}_bandedge_left_nm"] = wlen[result_io['i_left']]
            meta[f"io_{o_in}_{o_out}_bandedge_right_nm"] = wlen[result_io['i_right']]
            meta[f"io_{o_in}_{o_out}_bandwidth_nm"] = float(wlen[result_io['i_right']] - wlen[result_io['i_left']])
            meta[f"io_{o_in}_{o_out}_center_power_dBm"] = float(10 * np.log10(dataset_io.optical_power_mW.values[result_io['i_center']]))
            meta[f"io_{o_in}_{o_out}_fit_params"] = result_io['fit_params'].tolist()
            meta[f"io_{o_in}_{o_out}_fit_params_std"] = result_io['fit_params_std'].tolist()
            meta[f"io_{o_in}_{o_out}_fit_r_squared"] = result_io['fit_r_squared']

    analysis_state['output'] = output
    analysis_state['meta'] = meta

    return
