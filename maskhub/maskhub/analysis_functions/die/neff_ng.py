import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from typing import List, Optional

from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,

)
from maskhub import models

from maskhub.analysis_functions.die.opcm import (
    _limit_wavelengths, _limit_er, _find_max_io, _drop_abnormal_devices, _NoPeakFinderResultsError,
)

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
)
import scipy.constants as k
from scipy.optimize import curve_fit
from uncertainties import unumpy as unp
import re


def neff_ng(
        die_id: int,
        run_id: Optional[int] = None,
        device_group_id: str = "",
        device_masks: Optional[list[str]] = None,
        port: [list[int]] = [1, 3],
        amzi_short_dl: float = 29.14,
        amzi_long_dl: float = 246.46,
        amzi_short_resonance_counts: Optional[tuple[int, int]] = None,
        amzi_long_resonance_counts: Optional[tuple[int, int]] = None,
        min_wavelength_m: Optional[float] = None,
        max_wavelength_m: Optional[float] = None,
        amzi_short_min_er_dB: Optional[float] = None,
        amzi_long_min_er_dB: Optional[float] = None,
):
    """neff_ng function for maskhub

    Note:
        Extract waveguide neff, ng based on opcm_amzi_short and opcm_amzi_long resonances. Currently, it is only
        applicable to SiN 350nm layer, 1100nm wide waveguide with standard opcm amzi configuration (short and long)

    Args:
        die_id (int): Die id.
        run_id (int, optional): Run id to restrict results to. Defaults to None.
        device_group_id (str): Device group id (opcm_amzis) for neff_ng extraction. Defaults to 'OPCM_WG350_COPY_0'
        device_masks: (list(str), optional): Device name literals to filter out. Defaults to None.
        port (list(int)) : Device port combination. Defaults to [1, 3]
        amzi_short_dl (float): dl for opcm_amzi_short. Defaults to 29.14 [um]
        amzi_long_dl (float): dl for opcm_amzi_long. Defaults to 294.46 [um]
        amzi_short_resonance_counts (tuple(int, int), optional): Min/max number of amzi_short resonances.
            Defaults to None.
        amzi_long_resonance_counts (tuple(int, int), optional): Min/max number of amzi_long resonances.
            Defaults to None.
        min_wavelength_m (float, optional): Minimum wavelength in m. Defaults to None.
        max_wavelength_m (float, optional): Maximum wavelength in m. Defaults to None.
        amzi_short_min_er_dB (float, optional): Minimum amzi_short ER in dB. Defaults to None.
        amzi_long_min_er_dB (float, optional): Minimum amzi_long ER in dB. Defaults to None.


    Returns:
        The Analysis output given the run id and device group id.
        Metadata of the analysis including traceability information.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'neff_signal': float, # neff at signal wavelength
                'neff_center': float, # neff at pump wavelength
                'neff_herald': float, # neff at herald wavelength
                'ng_signal': float, # ng at signal wavelength
                'ng_center': float, # ng at pump wavelength
                'ng_herald': float, # ng at herald wavelength
                'mode_order': int, # mode order in opcm_amzi_short resonance
                'coeffs': list, second-order polynomial coefficients (a, b, c, wl0) fit near center wavelength wl0
                                as neff(wl) = a + b * (wl - wl0) + c * (wl - wl0) ** 2
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'teststation_id': int,          # Teststation id of tester
                'run_id': int,                  # Run id of measurements
                'wafer_id': int,                # Wafer id used in correlation
                'wafer_name': str,              # Wafer name
                'die_id': int,                  # Die id and x y coordinates
                'die_x': int,
                'die_y': int,
                'device_group_name': str        # OPCM AMZI device group name
                'analysis_id': int,             # Analysis id of the die's amzi_short peak_finder
                'device_x': float,              # x and y coordinates of the devices for wafer maps
                'device_y': float,
                'measurement_id': int,          # Measurement id of the die's amzi_short
                'wavelength_m': list(float),    # Resoance wavelength of the die's amzi_short peak_finder
                'er_dB': list(float),           # Extinction Ratio of the die's amzi_shprt peak finder
                'wavelengths': list(float),     # Wavelengths in um for neff/ng dispersion
                'neff_full': list(float),       # neff dispersion
                'ng_full': list(float),         # ng dispersion
            }
    """

    # Collect AMZI_SHORT/LONG Peak WLs and FSRs from OPCM_AMZIs in each dies

    df_peak_amzi_short, df_peak_amzi_long = _peak_wl_data(
        die_id,
        run_id,
        device_group_id,
        device_masks,
        port,
        amzi_short_resonance_counts,
        amzi_long_resonance_counts,
        min_wavelength_m,
        max_wavelength_m,
        amzi_short_min_er_dB,
        amzi_long_min_er_dB, )

    # Estimate mode order in AMZI_SHORT
    mode_order, amzi_short_dips = _mode_order_estimate(foms=df_peak_amzi_short, delay_length=amzi_short_dl)

    # neff0 at AMZI_SHORT_WLs
    neff0 = _neff0_extract(amzi_resonances=np.array(amzi_short_dips) * 10 ** 6, mode_order=mode_order,
                           delay_length=amzi_short_dl)

    # ng extraction
    df_ng, ng_full, wavelengths = _ng_extract(foms=df_peak_amzi_long, delay_length_long_amzi=amzi_long_dl)

    # neff extraction
    df_neff, neff_full, coeffs = _neff_extract(foms_amzi_short=df_peak_amzi_short, foms_amzi_long=df_peak_amzi_long,
                                               neff0=neff0, ng=ng_full, amzi_short_dips=amzi_short_dips)

    neff_sig = df_neff["neff_sig"].values
    neff_pmp = df_neff["neff_pmp"].values
    neff_hrd = df_neff["neff_hrd"].values

    ng_sig = df_ng["ng_sig"].values
    ng_pmp = df_ng["ng_pmp"].values
    ng_hrd = df_ng["ng_hrd"].values

    neff_ng_plot = _plot_neff_ng_spectrum(wavelengths, neff_full, neff_sig, ng_full, ng_sig, die_id)

    meta_keys = [
        "teststation_id",
        "run_id",
        "wafer_id",
        "wafer_name",
        "die_id",
        "die_x",
        "die_y",
        "device_group_name",
        "analysis_id",
        "device_x",
        "device_y",
        "measurement_id",
        "wavelength_m",
        "er_dB",
    ]
    meta = dict(zip(meta_keys, df_peak_amzi_short[meta_keys].values[0]))
    meta["wavelengths_um"] = wavelengths.tolist()
    meta["neff_full"] = unp.nominal_values(neff_full).tolist()
    meta["neff_full_std"] = unp.std_devs(neff_full).tolist()
    meta["ng_full"] = unp.nominal_values(ng_full).tolist()
    meta["ng_full_std"] = unp.std_devs(ng_full).tolist()
    meta["measurement_ids"] = [int(df_peak_amzi_short["measurement_id"].values[0]),
                               int(df_peak_amzi_long["measurement_id"].values[0])]
    meta["analysis_ids"] = [int(df_peak_amzi_short["analysis_id"].values[0]),
                            int(df_peak_amzi_long["analysis_id"].values[0])]

    return AnalysisFunctionOutput(
            output={'neff_signal': round(neff_sig.tolist()[0].nominal_value, 5),
                    'neff_center': round(neff_pmp.tolist()[0].nominal_value, 5),
                    'neff_herald': round(neff_hrd.tolist()[0].nominal_value, 5),
                    'neff_sig_std': neff_sig.tolist()[0].std_dev,
                    'neff_center_std': neff_pmp.tolist()[0].std_dev,
                    'neff_herald_std': neff_hrd.tolist()[0].std_dev,
                    'ng_signal': round(ng_sig.tolist()[0].nominal_value, 5),
                    'ng_center': round(ng_pmp.tolist()[0].nominal_value, 5),
                    'ng_herald': round(ng_hrd.tolist()[0].nominal_value, 5),
                    'ng_signal_std': ng_sig.tolist()[0].std_dev,
                    'ng_center_std': ng_pmp.tolist()[0].std_dev,
                    'ng_herald_std': ng_hrd.tolist()[0].std_dev,
                    'mode_order': mode_order,
                    'coeffs': [float(unp.nominal_values(x)) for x in coeffs],
                    'coeffs_std': [float(unp.std_devs(x)) for x in coeffs]},
            meta=meta,
            summary_plot=matplotlib_fig_to_png(neff_ng_plot),
            supplementary_plots=None,
            die_id=die_id,
        )


def _query_wafer_results_rev(
        wafer_id: int,
        die_id: int,
        run_id: Optional[int],
        device_group_id: Optional[str],
        device_masks: Optional[List[str]],
):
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
        .filter(models.Analysis.function_name == "peak_finder")
        .filter(models.Analysis.is_bad == False)
        .filter(models.Measurement.is_bad == False)
        .filter(models.Die.wafer_id == wafer_id)
        .with_entities(
            models.Measurement.teststation_id.label("teststation_id"),
            models.Run.id.label("run_id"),
            models.Wafer.id.label("wafer_id"),
            models.Wafer.name.label("wafer_name"),
            models.Die.id.label("die_id"),
            models.Die.x.label("die_x"),
            models.Die.y.label("die_y"),
            models.DeviceGroup.name.label("device_group_name"),
            models.Cell.name.label("device_name"),
            models.Device.x.label("device_x"),
            models.Device.y.label("device_y"),
            models.Measurement.id.label("measurement_id"),
            models.Analysis.id.label("analysis_id"),
            models.Analysis.output["wavelength_m"].label("wavelength_m"),
            models.Analysis.output["fsr_m"].label("fsr_m"),
            models.Analysis.output["er_dB"].label("er_dB"),
            models.Analysis.output["optical_in"].label("optical_in"),
            models.Analysis.output["optical_out"].label("optical_out"),
            models.Analysis.meta["spectrum_foms"].label("spectrum_foms"),
        )
    )
    # Limit to a specific device group
    query = (
        query.filter(models.DeviceGroup.name == device_group_id)
        if device_group_id
        else query
    )

    # Limit to a specific run
    query = query.filter(models.Run.id == run_id) if run_id else query

    # Limit to a specific die
    query = query.filter(models.Die.id == die_id) if die_id else query

    # Exclude devices with names that device_mask matches against, e.g. ["RING_SMALL"]
    # Note that AMZIs are always excluded, since we only consider ring and disk
    # if not device_masks:
    #     device_masks = ["AMZI"]
    # else:
    #     device_masks = list(set(device_masks) | {"AMZI"})
    if device_masks:
        for device_mask in device_masks:
            query = query.filter(~models.Cell.name.contains(device_mask))

    df = pd.DataFrame(query.all())

    if len(df) == 0:
        raise _NoPeakFinderResultsError

    values = [
        "measurement_id",
        "analysis_id",
        "device_x",
        "device_y",
        "wavelength_m",
        "fsr_m",
        "er_dB",
        "optical_in",
        "optical_out",
        "spectrum_foms",
    ]
    # HACK this can be simplified once we get unique non-bad analysis_id for a measurement
    df2 = (
        df.groupby([x for x in df.columns if x not in values])
        .agg({"analysis_id": "max"})
        .reset_index()
        .merge(df, on="analysis_id", how="left", suffixes=("", "_del"))
    )
    df2 = df2.drop(columns=df2.filter(regex="_del$").columns)
    return df2


def _query_peak_finder_results_rev(
        die_id: int,
        run_id: Optional[int],
        device_group_id: Optional[str],
        device_masks: Optional[List[str]],
) -> pd.DataFrame:
    # Get the wafer_id of the die so we can include all results from the wafer for the correlation
    wafer_id = models.Die.query.get(die_id).wafer_id

    df2 = _query_wafer_results_rev(wafer_id, die_id, run_id=run_id, device_group_id=device_group_id,
                                   device_masks=device_masks)

    return df2


def _high_res(x, n=1000):
    """
    Takes linearly spaced list x and returns np.linspace object with n points.
    :param x: list of equally spaced x
    :param n: number of points in return array
    :return: np.linspace(min(x), max(x), n)
    """
    return np.linspace(min(x), max(x), n)


def _fit_poly(x, y, deg, color='red'):
    popt = np.polyfit(x, y, deg=deg)
    _model = np.poly1d(popt)

    x_fit = _high_res(x)
    y_fit = _model(x_fit)

    data = {
        'popt': popt,
        'x_fit': x_fit,
        'y_fit': y_fit,
        'model': _model
    }

    return data


def _get_resonance_order(resonance_wavelengths, target_fsr=None, threshold_factors=[0.7, 1.3]):
    """
    To be used to get resonance order of resonance wavelengths.
    Filters false peaks and adds missing peaks.
    Can be upgraded to include dispersion..
    A target fsr that moves as more resonances are included into resonances list.
    """
    mn, mx = threshold_factors

    resonance_wavelengths = sorted(resonance_wavelengths)

    if not target_fsr:
        target_fsr = np.median(np.diff(resonance_wavelengths))

    x0 = resonance_wavelengths.pop(0)

    resonances = [x0]
    orders = [0]
    for idx, resonance in enumerate(resonance_wavelengths):
        comparison = (resonance - x0) / target_fsr
        if comparison > mn:
            order = orders[-1] + np.round(comparison)
            orders.append(order)
            resonances.append(resonance)
        x0 = resonance

    return orders, resonances


def _get_fsr_from_resonances(resonances_m, error_threshold=None):
    resonances_m = np.array(resonances_m)
    num_of_resonances = len(resonances_m)

    if num_of_resonances <= 1:
        return None
    elif len(resonances_m) > 3:
        deg = 2
    else:
        deg = 1

    fsr = _get_fsr_model_freq(resonances_m, deg=deg)
    fsrs = fsr(k.c / resonances_m)

    if error_threshold:
        fsrs = fsr(k.c / resonances_m)
        if (np.std(fsrs) / np.median(fsrs)) > error_threshold:
            return None

    return fsrs


def _get_fsr_model_freq(resonance_estimates, deg=2):
    resonance_orders, resonance_estimates = _get_resonance_order(resonance_estimates)
    resonance_freqs = k.c / np.array(resonance_estimates) / 1e12  # frequencies in THz

    fsr_fit_params = _fit_poly(resonance_freqs, resonance_orders, deg=deg)

    deriv = np.poly1d(fsr_fit_params['model'].deriv())  # get fit gradient as a function of frequency

    def fsr_vs_freq_model(x):
        return -1/deriv(x/1e12)

    return fsr_vs_freq_model


def _filter_by_io_port(row, port_in, port_out):
    si, so = row[["si", "so"]]
    peaks = pd.DataFrame(
        {
            key: row[key]
            for key in ["wavelength_m", "fsr_m", "er_dB", "optical_in", "optical_out"]
        }
    )
    peaks = peaks.query("optical_in == "+str(port_in)+" and optical_out == "+str(port_out))

    peaks = pd.Series(peaks.to_dict(orient="list"))
    return pd.concat([row.drop(peaks.index), peaks])


def _filter_io(df, port):
    df[["si", "so"]] = df.apply(_find_max_io, axis=1, result_type="expand")
    df = df.apply(_filter_by_io_port, axis=1, result_type="expand", args=(port[0], port[1]))
    # Remove the nan in the beginning of the fsr_m list since it no longer needs to match in length
    df["fsr_m"] = df["fsr_m"].apply(lambda l: [x for x in l if not np.isnan(x)])  # noqa
    df = df.drop(columns=["si", "so", "optical_in", "optical_out", "spectrum_foms"])
    return df


def _peak_wl_data(
        die_id: int,
        run_id: Optional[int] = None,
        device_group_id: Optional[str] = None,
        device_masks: Optional[list[str]] = None,
        port: list[int] = [1, 3],
        amzi_short_resonance_counts: Optional[tuple[int, int]] = None,
        amzi_long_resonance_counts: Optional[tuple[int, int]] = None,
        min_wavelength_m: Optional[float] = None,
        max_wavelength_m: Optional[float] = None,
        amzi_short_min_er_dB: Optional[float] = None,
        amzi_long_min_er_dB: Optional[float] = None,
):
    # Query peak_finder results and context
    df = _query_peak_finder_results_rev(
        die_id,
        run_id,
        device_group_id,
        device_masks,
    )
    # Select the correct io port for each device
    df = _filter_io(df, port)

    # # Associate devices with OPCM device type
    # df = _add_device_type(df)

    # Drop peaks outside wavelength min/max
    df = _limit_wavelengths(df, min_wavelength_m, max_wavelength_m)

    # Pivot on device type to get OPCM data
    # df = _pivot_to_opcm(df)

    # Drop peaks below minimum ER
    df = _limit_er(df, amzi_short_min_er_dB, amzi_long_min_er_dB)

    # Drop devices with abnormal number of resonances
    _drop_abnormal_devices(df, amzi_short_resonance_counts, amzi_long_resonance_counts)

    df_amzi_short = df[df['device_name'].str.contains('SHORT')].reset_index()
    df_amzi_long = df[df['device_name'].str.contains('LONG')].reset_index()
    if df_amzi_short.empty or df_amzi_long.empty:
        df['length'] = df['device_name'].apply(
            lambda x: float(re.search(r'dL(\d+)', x).group(1)) if re.search(r'dL(\d+)', x) else None
        )
        l_short, l_long = df['length'].min(), df['length'].max()
        df_amzi_short = df[df['length'] == l_short].drop('length', axis=1).reset_index()
        df_amzi_long = df[df['length'] == l_long].drop('length', axis=1).reset_index()
        df = df.drop('length', axis=1)

    fsr_THz = []
    for i in df_amzi_long.index:
        fsr_THz.append(_get_fsr_from_resonances((df_amzi_long.wavelength_m.values[i])))
    df_amzi_long['fsr_THz'] = fsr_THz

    return df_amzi_short, df_amzi_long


def _mode_order_estimate(foms, delay_length=29.14, port: list[int] = [1, 3]):

    # simulated neff dispersion for nominal cross-section

    neff_sim_data = {"wl_sim": [1.52, 1.53, 1.54, 1.55, 1.56, 1.57, 1.58],
                     "neff_sim": [1.61627, 1.61385, 1.61145, 1.60906, 1.60669, 1.60435, 1.60202]}

    wl_dip = np.array(foms['wavelength_m'][0])
    ind = np.abs(wl_dip - 1.535 * 1e-6).argmin()
    wl_dip_center = wl_dip[ind]
    print(wl_dip_center)

    # neff_sim_fitting
    neff_sim_temp = np.polyfit(neff_sim_data["wl_sim"], neff_sim_data["neff_sim"], 5)
    neff_sim_fit = np.poly1d(neff_sim_temp)

    neff_wl_dip_center = neff_sim_fit(wl_dip_center*1e6)  # simulated neff fitting
    dL = delay_length  # dL in short_amzi
    m = neff_wl_dip_center * dL / (wl_dip_center * 1e6) - 1 / 2  # mode order
    print(f"estimated mode order number = {round(m)}")
    if port == [1, 3] or port == [2, 4]:
        m = round(m)
    else:
        m = round(m) + 1/2

    wl_dip_full = []
    for index in foms.index:
        wl_dip = np.array(foms['wavelength_m'][index])
        ind = np.abs(wl_dip - 1.535 * 1e-6).argmin()
        wl_dip_full.append(wl_dip[ind])

    return m, wl_dip_full


def _neff0_extract(amzi_resonances, mode_order=30, delay_length=29.14):
    neff0 = (mode_order + 0.5) * amzi_resonances / delay_length  # unit: um, destructive inferenece

    return neff0


def _ng_extract(foms, delay_length_long_amzi=246.46):
    wavelengths = np.arange(1.52, 1.581, 0.01)
    ng_full = []
    df_ng = pd.DataFrame(columns=["die_id", "ng_sig", "ng_pmp", "ng_hrd"])
    for indx in foms.index:
        ng_temp = k.c / ((foms['fsr_THz'][indx] * 1e12) * (133.23 - 10.00) * 2 * 1e-6)
        ng_full.append(ng_temp)
        ng_fit_temp, pcov = np.polyfit(np.array(foms['wavelength_m'][indx]) * 1e6, ng_full[indx], 2, cov=True)
        ng_fit_temp = unp.uarray(ng_fit_temp, np.sqrt(pcov.diagonal()))
        ng_fit = np.poly1d(ng_fit_temp)
        new_row = {"die_id": foms["die_id"][indx],
                   "ng_sig": ng_fit(SIGNAL_WAVELENGTH_NM * 1e-3),
                   "ng_pmp": ng_fit(PUMP_WAVELENGTH_NM * 1e-3),
                   "ng_hrd": ng_fit(HERALD_WAVELENGTH_NM * 1e-3),
                   }
        new_row_df = pd.DataFrame([new_row])
        df_ng = pd.concat([df_ng, new_row_df], ignore_index=True)
    ng_full = ng_fit(wavelengths)

    return df_ng, ng_full, wavelengths


def _neff_extract(foms_amzi_short, foms_amzi_long, neff0, ng, amzi_short_dips):
    df_neff = pd.DataFrame(columns=["die_id", "neff_sig", "neff_pmp", "neff_hrd"])

    x_data = np.array(foms_amzi_long['wavelength_m'][0]) * 1e6
    y_data = ng[0]
    a = neff0[0]
    wl_res = amzi_short_dips[0] * 1e6

    # ng fitting
    popt, pcov = curve_fit(lambda x, b, c: ng_full_fit(x, b, c, a, wl_res), x_data, unp.nominal_values(y_data),
                           sigma=unp.std_devs(y_data), absolute_sigma=True)

    # neff fitting
    b = unp.uarray(popt[0], np.sqrt(pcov[0, 0]))
    c = unp.uarray(popt[1], np.sqrt(pcov[1, 1]))

    new_row = {"die_id": foms_amzi_long["die_id"][0],
               "neff_sig": neff_full_fit(SIGNAL_WAVELENGTH_NM * 1e-3, a, b, c, wl_res),
               "neff_pmp": neff_full_fit(PUMP_WAVELENGTH_NM * 1e-3, a, b, c, wl_res),
               "neff_hrd": neff_full_fit(HERALD_WAVELENGTH_NM * 1e-3, a, b, c, wl_res),
               }
    # new_row_df = pd.DataFrame([new_row])
    df_neff = pd.DataFrame([new_row])

    # df_neff = pd.concat([df_neff, new_row_df], ignore_index=True)
    wavelengths = np.arange(1.52, 1.581, 0.01)
    neff_full = neff_full_fit(wavelengths, a, b, c, wl_res)
    coeffs = [x for x in [a, b, c, wl_res]]

    return df_neff, neff_full, coeffs


def ng_full_fit(x, b, c, a, wl_res):
    return a - b * wl_res - c * wl_res * (x - wl_res)


def neff_full_fit(x, a, b, c, wl_res):
    return a + b * (x - wl_res) + c * (x - wl_res) ** 2


def _plot_neff_ng_spectrum(
        wavelengths,
        neff_full,
        neff_sig,
        ng_full,
        ng_sig,
        die_id,
):
    fig, ax = plt.subplots(2, 1, figsize=(6.0, 9.5))
    ax[0].plot(wavelengths, unp.nominal_values(neff_full), label="neff", color="blue")
    ax[0].fill_between(
        wavelengths,
        unp.nominal_values(neff_full) - unp.std_devs(neff_full),
        unp.nominal_values(neff_full) + unp.std_devs(neff_full),
        color='blue',
        alpha=0.2,
        label='neff ± std'
    )
    ax[0].axvline(x=1.56061, color='r', linestyle='--')
    ax[0].text(1.561, np.mean(unp.nominal_values(neff_full)), 'signal', rotation=90, color='red', fontsize=8)
    ax[0].text(1.563, np.max(unp.nominal_values(neff_full)) - 0.001,
               f'neff_signal={round(neff_sig[0].nominal_value, 5)}\nstd={neff_sig[0].std_dev:.5e}', rotation=0, color='black',
               fontsize=10)
    ax[0].set_xlabel('wavelength (um)')
    ax[0].set_ylabel('neff')
    ax[0].set_title(f"neff - Die_id:{die_id}")
    ax[0].grid(True)

    ax[1].plot(wavelengths, unp.nominal_values(ng_full), label="ng", color="green")
    ax[1].fill_between(
        wavelengths,
        unp.nominal_values(ng_full) - unp.std_devs(ng_full),
        unp.nominal_values(ng_full) + unp.std_devs(ng_full),
        color='green',
        alpha=0.2,
        label='ng ± std'
    )
    ax[1].axvline(x=1.56061, color='r', linestyle='--')
    ax[1].text(1.561, np.mean(unp.nominal_values(ng_full)), 'signal', rotation=90, color='red', fontsize=8)
    ax[1].text(1.563, np.max(unp.nominal_values(ng_full)) - 0.001,
               f'ng_signal={round(ng_sig[0].nominal_value, 5)}\nstd={ng_sig[0].std_dev:.5e}', rotation=0, color='black',
               fontsize=10)
    ax[1].set_xlabel('wavelength (um)')
    ax[1].set_ylabel('ng')
    ax[1].set_title(f"ng - Die_id:{die_id}")
    ax[1].grid(True)

    plt.close()

    return fig
