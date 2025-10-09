from maskhub import models
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import (
    PUMP_WAVELENGTH_NM,
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
)
import pandas as pd
import xarray as xr
import numpy as np
import ast
from scipy.optimize import curve_fit
from scipy.signal import lombscargle

import matplotlib.pyplot as plt
import colorcet as cc


def dc_compact_model(
    die_id: int,
    run_id: int | None = None,
    device_group_id: str | None = None,
    polyfit_deg: int = 3,
    ensure_d_small: bool = True,
    d0: float = 1e-6,
) -> AnalysisFunctionOutput:
    """
    DC Compact Model.
    Fetch standalone_splitter_2x2 results and fit DC Compact Model to the data.

    The DC Compact Model is given by
        .. math::

            P_\\mathrm{cross}(L) = \\frac{k^2}{d^2 + k^2} \\sin^2(\\sqrt{d^2 + k^2} (L + z))

    The d value is fixed to be :code:`fix_d` if it is not None.

    Args:
        die_id: int - die ID.
        run_id: int | None - run ID. If None, the latest measurements for the die/device will be used.
        device_group_id: str | None - device group name.
        polyfit_deg: int - polynomial degree for fitting. Default is 3.
        ensure_d_small: bool - if True, the d value will be fixed to be :code:`d0`.
        d0: float - fixed d value. If :code:`ensure_d_small` is True, the d value will be fixed to be :code:`d0`.

    Returns:
        The :code:`output` field in :code:`AnalysisFunctionOutput` is formatted as follows: ::

            {
                'd_fit_coeffs': List[float],               # Fitted d parameters.
                'k_fit_coeffs': List[float],               # Fitted k parameters.
                'z_fit_coeffs': List[float],               # Fitted z parameters.
                'd_fit_coeffs_std': List[float],           # Standard deviation of fitted d parameters.
                'd_fit_r2': float,                         # R-squared value of the d fit.
                'k_fit_coeffs_std': List[float],           # Standard deviation of fitted k parameters.
                'k_fit_r2': float,                         # R-squared value of the k fit.
                'z_fit_coeffs_std': List[float],           # Standard deviation of fitted z parameters.
                'z_fit_r2': float,                         # R-squared value of the z fit.
            }

        The :code:`meta` field in :code:`AnalysisFunctionOutput` is formatted as follows: ::

            {
                'execution_flags': List[str],               # List of execution flags.
                'sampled_wavelength_nm': List[float],       # Sampled wavelengths in nm.
                'sampled_dc_compact_params': List[float],   # Sampled DC Compact Model parameters.
            }

    Owner:
        Jagang Park (jpark@psiquantum.com)
    """

    analysis_state = {
        "die_id": die_id,
        "run_id": run_id,
        "device_group_name": device_group_id,
        "args": {"polyfit_deg": polyfit_deg, "ensure_d_small": ensure_d_small, "d0": d0},
        "results": {},
        "output": {},
        "meta": {},
        "flags": [],
    }

    _query_standalone_splitter_2x2_results(analysis_state)

    _get_dc_compact_params(analysis_state)

    if ensure_d_small and analysis_state['meta'].get('is_d_significant', False):
        _get_dc_compact_params(analysis_state, d0=d0)

    _polyfit_dc_compact_params(analysis_state)

    _generate_summary_plot(analysis_state)

    _generate_supplementary_plots(analysis_state)

    _prepare_output(analysis_state)

    return AnalysisFunctionOutput(
        output=analysis_state['output'],
        summary_plot=matplotlib_fig_to_png(analysis_state['results']['summary_plot']),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(analysis_state['results']['supplementary_plots']),
        meta=analysis_state['meta'],
        die_id=analysis_state['die_id'],
    )


def _query_standalone_splitter_2x2_results(analysis_state):
    query = (
        models.Analysis.query.join(
            models.Measurement, models.Measurement.id == models.Analysis.measurement_id
        )
        .join(models.Die, models.Die.id == models.Measurement.die_id)
        .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
        .join(models.Run, models.Run.id == models.Measurement.run_id)
        .join(models.Device, models.Device.id == models.Measurement.device_id)
        .join(models.Cell, models.Cell.id == models.Device.cell_id)
        .join(
            models.device_device_group_association,
            models.device_device_group_association.c.device_id == models.Device.id,
        )
        .join(
            models.DeviceGroup,
            models.device_device_group_association.c.device_group_id
            == models.DeviceGroup.id,
        )
        .filter(models.Die.id == analysis_state['die_id'])
        .filter(models.DeviceGroup.name == analysis_state['device_group_name'])
        .filter(models.Analysis.function_name == "standalone_splitter_2x2")
        .filter(models.Analysis.is_bad == False)
        .filter(models.Analysis.is_latest == True)
        .filter(models.Measurement.is_bad == False)
    ).with_entities(
        models.Wafer.name.label("wafer_name"),
        models.Die.id.label("die_id"),
        models.Die.x.label("die_x"),
        models.Die.y.label("die_y"),
        models.DeviceGroup.name.label("device_group_name"),
        models.Cell.name.label("device_name"),
        models.Device.x.label("device_x"),
        models.Device.y.label("device_y"),
        models.Run.id.label("run_id"),
        models.Measurement.id.label("measurement_id"),
        models.Measurement.timestamp.label("measurement_timestamp"),
        models.Analysis.id.label("analysis_id"),
        models.Analysis.meta["sampled_wavelength_nm"].label("sampled_wavelength_nm"),
        models.Analysis.meta["sampled_cross_power_fraction"].label("sampled_cross_power_fraction"),
        models.Cell.meta['analysis_keys'].label("analysis_keys"),
    )

    if analysis_state['run_id'] is not None:
        query = query.filter(models.Run.id == analysis_state['run_id'])

    df = pd.DataFrame(query.all())
    df.sort_values('measurement_timestamp', ascending=False, inplace=True)
    df.drop_duplicates(subset=['die_id', 'device_name'], inplace=True)

    def _extract_lengths(df: pd.DataFrame) -> pd.DataFrame:
        try:  # analysis_keys formatted as [length_um,float]
            df['length_um'] = df['analysis_keys'].str.extract(r'\[length_um,([^\]]+)\]').astype(float)
            if not df['length_um'].isna().any():
                return df
        except Exception:
            pass
        try:  # analysis_keys formatted as {dc_len: float}
            df['length_um'] = df['analysis_keys'].apply(lambda x: ast.literal_eval(x)['dc_len'])
            if not df['length_um'].isna().any():
                return df
        except Exception:
            pass
        try:  # from device_name DC150P651
            df['length_um'] = (
                df['device_name'].str.extract(r'DC(\d+)P(\d+)').astype(float)
                .apply(lambda x: x[0] + x[1] / 1000, axis=1)
            )
            if not df['length_um'].isna().any():
                return df
        except Exception:
            pass
        try:  # from device_name _L150651
            df['length_um'] = df['device_name'].str.extract(r'_L(\d+)_').astype(float) / 1000
            if not df['length_um'].isna().any():
                return df
        except Exception:
            pass
        return df

    df = _extract_lengths(df)

    analysis_state['df_downloaded'] = df.copy()
    analysis_state['analysis_ids'] = df['analysis_id'].tolist()
    analysis_state['measurement_ids'] = df['measurement_id'].tolist()

    ds = xr.Dataset(
        data_vars={
            'cross_power_fraction': (
                ['wavelength_nm', 'length_um'],
                np.vstack(df['sampled_cross_power_fraction']).T
            )
        },
        coords={
            'wavelength_nm': df['sampled_wavelength_nm'].iloc[0],
            'length_um': df['length_um']
        }
    )

    analysis_state['dataset'] = ds


def _dc_compact_model(l, d, k, z):
    return k ** 2 / (d ** 2 + k ** 2) * np.sin(np.sqrt(d ** 2 + k ** 2) * (l + z)) ** 2


def _guess_initial_params(x, y):
    z = 1 - 2 * y  # z ~ cos(2kx + 2phi0)

    w2 = np.linspace(2 * np.pi / (x.max() * 8), 2 * np.pi / (x.max() * 0.25), 2001)
    p = lombscargle(x, z - z.mean(), w2)
    k0 = w2[np.argmax(p)] / 2.0

    X = np.column_stack([np.cos(2*k0*x), np.sin(2*k0*x)])
    b1, b2 = np.linalg.lstsq(X, z, rcond=None)[0]
    phi0 = 0.5 * np.arctan2(-b2, b1)
    if phi0 < 0:
        phi0 += np.pi
    z0 = phi0 / k0
    d0 = k0 * np.sqrt((1 - y.max()) / y.max())

    return d0, k0, z0


def _calculate_r2(y, y_fit):
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum((y - np.mean(y)) ** 2)
    return 1 - ss_res / ss_tot


def _get_dc_compact_params(analysis_state, d0=None):
    dataset = analysis_state['dataset']

    # initialize fitting parameters
    data = dataset.isel(wavelength_nm=0)
    p0 = _guess_initial_params(data.length_um.values, data.cross_power_fraction.values)
    p_prev = p0
    r2 = []
    dkz = []

    # forward sweep
    for wlen in dataset.wavelength_nm:
        data = dataset.sel(wavelength_nm=wlen)

        if d0 is None:
            popt, _ = curve_fit(_dc_compact_model, data.length_um, data.cross_power_fraction, p0=p0, maxfev=2000)
            analysis_state['meta']['fixed_d_used'] = False
        else:
            popt, _ = curve_fit(
                lambda x, *params: _dc_compact_model(x, d0, *params),
                data.length_um, data.cross_power_fraction, p0=p0[1:], maxfev=2000
            )
            popt = [d0, *popt]
            analysis_state['meta']['fixed_d_used'] = True
        dkz.append(popt)
        p0 = [popt[0], popt[1] + (popt[1] - p_prev[1]), popt[2]]
        p_prev = popt

        r2.append(
            _calculate_r2(
                data.cross_power_fraction.values,
                _dc_compact_model(data.length_um.values, *popt)
            )
        )

    # backward sweep to refine fitting
    # p0 = popt
    data = dataset.isel(wavelength_nm=-1)
    p0 = _guess_initial_params(data.length_um.values, data.cross_power_fraction.values)
    p_prev = p0
    for i, wlen in enumerate(dataset.wavelength_nm[::-1]):
        data = dataset.sel(wavelength_nm=wlen)

        if d0 is None:
            popt, _ = curve_fit(_dc_compact_model, data.length_um, data.cross_power_fraction, p0=p0)
        else:
            popt, _ = curve_fit(
                lambda x, *params: _dc_compact_model(x, d0, *params),
                data.length_um, data.cross_power_fraction, p0=p0[1:], maxfev=2000
            )
            popt = [d0, *popt]
        r2_new = _calculate_r2(data.cross_power_fraction.values, _dc_compact_model(data.length_um.values, *popt))
        if r2_new > r2[-i-1]:
            r2[-i-1] = r2_new
            dkz[-i-1] = popt
            print(f"backward sweep was better for wavelength_nm: {wlen.values}")
        p0 = [popt[0], popt[1] + (popt[1] - p_prev[1]), popt[2]]
        p_prev = popt

    if np.min(r2) < 0.99:  # TODO: is this a good threshold?
        analysis_state['flags'].append('BAD_FIT')

    da_params = xr.DataArray(
        data=np.array(dkz),
        dims=['wavelength_nm', 'param'],
        coords={
            'wavelength_nm': dataset.wavelength_nm,
            'param': ['d', 'k', 'z']
        }
    )

    analysis_state['results']['dc_params'] = da_params

    if da_params.sel(param='d').values.mean() > da_params.sel(param='k').values.mean() / 20:
        analysis_state['meta']['is_d_significant'] = True


def _polyfit_dc_compact_params(analysis_state):
    dc_params = analysis_state['results']['dc_params']
    r2_k = []
    for key in dc_params.param:
        param = dc_params.sel(param=key)
        ppoly = np.polyfit(param.wavelength_nm, param, analysis_state['args']['polyfit_deg'])

        analysis_state['results'][f'{key.values}_fit_coeffs'] = ppoly

        if key.values == 'k':
            r2_k.append(
                _calculate_r2(
                    param,
                    np.polyval(ppoly, param.wavelength_nm)
                )
            )
    if np.min(r2_k) < 0.99:  # TODO: is this a good threshold?
        analysis_state['flags'].append('BAD_POLYFIT')

def _generate_summary_plot(analysis_state):
    fig, axs = plt.subplots(1, 3, figsize=(12, 4))
    dc_params = analysis_state['results']['dc_params']
    for i, key in enumerate(dc_params.param):
        key = key.values
        param = dc_params.sel(param=key)

        ppoly, pcov = np.polyfit(param.wavelength_nm, param, deg=analysis_state['args']['polyfit_deg'], cov=True)
        y_fit = np.polyval(ppoly, param.wavelength_nm)
        r2 = _calculate_r2(param, y_fit)

        analysis_state['results'][f'{key}_fit_coeffs'] = ppoly
        analysis_state['results'][f'{key}_fit_coeffs_std'] = np.sqrt(np.diag(pcov))
        analysis_state['results'][f'{key}_fit_r2'] = r2

        axs[i].plot(param.wavelength_nm / 1e3, param, 'o', color=cc.glasbey_hv[i], label="data")
        axs[i].plot(
            param.wavelength_nm / 1e3, y_fit,
            color=cc.glasbey_hv[i], label="fit")
        axs[i].set_ylabel(f'{key}')

    for ax in axs:
        ax.grid()
        ax.legend()
        ax.set_xlabel('Wavelength (µm)')

    df = analysis_state['df_downloaded']
    fig.suptitle(
        f"dc_compact_model: die_id#{analysis_state['die_id']}\n"
        f"{analysis_state['device_group_name']}\n"
        f"Wafer: {df.wafer_name.iloc[0]}, die: ({df.die_x.iloc[0]},{df.die_y.iloc[0]})"
    )
    fig.tight_layout()
    plt.close()

    analysis_state['results']['summary_plot'] = fig


def _generate_supplementary_plots(analysis_state):
    dataset = analysis_state['dataset']
    dc_params = analysis_state['results']['dc_params']
    ldom = np.linspace(0, dataset.length_um.values.max(), np.round(dataset.length_um.values.max()).astype(int) + 1)

    fig, ax = plt.subplots(figsize=(10, 6))
    for i, wlen in enumerate(dataset.wavelength_nm):
        data = dataset.sel(wavelength_nm=wlen)
        popt = dc_params.sel(wavelength_nm=wlen).values

        color = plt.cm.viridis(i / len(dataset.wavelength_nm))
        plt.plot(data.length_um, data.cross_power_fraction, 'o', color=color)
        plt.plot(ldom, _dc_compact_model(ldom, *popt), color=color, alpha=0.5)

    plt.plot([], [], 'o', color='gray', label='data')
    plt.plot([], [], '-', color='gray', label='fit')
    plt.legend()

    plt.xlabel('Coupling length (um)')
    plt.ylabel('Cross power fraction')
    plt.grid()
    df = analysis_state['df_downloaded']
    fig.suptitle(
        f"dc_compact_model: die_id#{analysis_state['die_id']}\n"
        f"{analysis_state['device_group_name']}\n"
        f"Wafer: {df.wafer_name.iloc[0]}, die: ({df.die_x.iloc[0]},{df.die_y.iloc[0]})"
    )
    fig.tight_layout()
    plt.close()

    analysis_state['results']['supplementary_plots'] = {"dc_compact_model_fit": fig}


def _prepare_output(analysis_state):
    analysis_state['output'] = {
        key: val.values.tolist() if isinstance(val, xr.DataArray) else val.tolist()
        for key, val in analysis_state['results'].items()
        if key not in {"dc_params", "summary_plot", "supplementary_plots"}
    }
    analysis_state['output']['signal_compact_params'] = [
        float(np.polyval(analysis_state['results']['d_fit_coeffs'], SIGNAL_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['k_fit_coeffs'], SIGNAL_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['z_fit_coeffs'], SIGNAL_WAVELENGTH_NM)),
    ]
    analysis_state['output']['herald_compact_params'] = [
        float(np.polyval(analysis_state['results']['d_fit_coeffs'], HERALD_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['k_fit_coeffs'], HERALD_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['z_fit_coeffs'], HERALD_WAVELENGTH_NM)),
    ]
    analysis_state['output']['pump_compact_params'] = [
        float(np.polyval(analysis_state['results']['d_fit_coeffs'], PUMP_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['k_fit_coeffs'], PUMP_WAVELENGTH_NM)),
        float(np.polyval(analysis_state['results']['z_fit_coeffs'], PUMP_WAVELENGTH_NM)),
    ]

    analysis_state['meta'] = {
        "execution_flags": analysis_state['flags'],
        "analysis_ids": analysis_state['analysis_ids'],
        "measurement_ids": analysis_state['measurement_ids'],
        "sampled_wavelength_nm": analysis_state['dataset'].wavelength_nm.values.tolist(),
        "sampled_dc_compact_params": analysis_state['results']['dc_params'].values.tolist(),
        "sampled_d": analysis_state['results']['dc_params'].sel(param='d').values.tolist(),
        "sampled_k": analysis_state['results']['dc_params'].sel(param='k').values.tolist(),
        "sampled_z": analysis_state['results']['dc_params'].sel(param='z').values.tolist(),
        "fixed_d_used": analysis_state['meta'].get('fixed_d_used', False),
    }


if __name__ == "__main__":
    test = dc_compact_model(
        die_id=180549,
        device_group_id="DCCM_1P1UM_V1_1560",
        polyfit_deg=3
    )

    print(test.output)
    test.show_summary_plot()
    test.show_supplementary_plots()
