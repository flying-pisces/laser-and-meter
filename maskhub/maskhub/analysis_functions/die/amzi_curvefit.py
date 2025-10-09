from maskhub import models
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    # HERALD_WAVELENGTH_NM,
    # PUMP_WAVELENGTH_NM,
    # C_MPS
)
from maskhub.analysis_functions.die.utils import (
    die_query, die_meta,
    device_query,
    measurement_query, measurement_to_dataset,
)
# from maskhub.analysis_functions.utils.queries import die_title
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.utils.resonances import peak_detect
from maskhub.analysis_functions.format import AnalysisFunctionOutput
import copy
from typing import Optional
import numpy as np
import pandas as pd
import xarray as xr
from itertools import product
import matplotlib.pyplot as plt
from scipy.optimize import least_squares, minimize
from scipy.interpolate import interp1d
from sklearn.linear_model import LinearRegression


def amzi_curvefit(
    die_id: int,
    mask_name: str = None,
    run_id: int = None,
    # gc_group_name: str = None,
    gc_cell_names: list[str] = [],
    gc_polyfit_degree: int = 4,
    device_group_id: str = None,
    dut_cell_names: list[str] = [],
    default_params: Optional[dict] = {
        'fit_method': 'linear',
        'segment_method': 'by_peaks',
        'io_polarity': -1,
        'continuity': 0.2,
        'cross_port_weight': 0.5,
        },
    dut_params: dict = {},
    dut_wavelength_correction: Optional[bool] = True,
    dut_saturated_power: Optional[float] = None,
    cutback_parameters: Optional[list[float]] = None,
    cutback_unit: Optional[str] = None,
    cutback_through_0: Optional[bool] = False,
    ignore_invalid_points: Optional[bool] = True,
    *Args,
    **Kwargs,
):
    """
    Curve fitting for AMZI, with grating coupler loss de-embedding.

    Args:
        die_id: The die ID.
        mask_name: The name of the mask.
        run_id: The run ID.
        gc_cell_names: The list of grating coupler cell names.
        device_group_id: Actually the device group name, used for querying the analysis only.
        dut_cell_names: The list of DUT cell names.
        gc_polyfit_degree: The degree of the polynomial fit, default is 4.
        default_params: The default parameters for the curve fitting. Leave blank to use the default values.
        The :code:`default parameters` have the following default values:
        :code:`default_params`: ::

            {
                'wl_range': [1520, 1580],
                'fit_method': 'linear',
                'segment_method': 'by_peaks',
                # you can choose to segment the spectra by peaks or by values
                'window_size_nm': 0.3, 'std_factor':0.05,
                # if segment by peaks, you can specify the window_size_nm and std_factor
                'wl_segment': np.linspace(1550, 1570, 10),
                # if segment by values, you can specify the wl_segment# if segment by values
                # you can specify the wl_segment as list of wavelengths
                'continuity': 0.2,
                # this parameter is used to ensure the continuity of the fitting
                # use smaller value for less continuity
                'cross_port_weight': 0.5,
                # this parameter is to adjust the weight of the cross port in fitting, from 0 to 1
                'judge_threshold':0.05,
                'judge_wl_range':[1555, 1565],
                # judge_threshold is the threshold for the fitting quality
                # judge_wl_range is the range for the fitting quality judgement near the signal wavelength
            }

        dut_params: The parameters for each DUT, that will overwrite the default_params.
        dut_wavelength_correction: If True, the wavelength correction will be performed.
        dut_saturated_power: The saturated power of the DUTs, will set highest power to the saturated power.\
        Leave as None, then the maaf will complain if the power is saturated.
        cutback_parameters: The cutback parameters for the DUTs, needs to have the same length as dut_cell_names.\
        Leave the uninterested DUTs as None or 0.
        cutback_units: The units of the cutback parameters.
        cutback_throgh_0: If True, the cutback will force the cutback to go through 0.

    Returns:
        The Analysis output given the die id, and optionally the run id and device group id.
        Metadata of the analysis including traceability information.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                "run_id": run_id,
                "wafer_name": die.wafer.name,
                "die_x": die.x,
                "die_y": die.y,
                "dut_cell_names": dut_df.cell_names
                "dut_valid_measurement": for each cell_name, a flag indicating if the measurement is good
                "dut_de_embed": for each cell_name, a flag indicating if the de-embedding is successful
                "dut_fit_success": for each cell_name, a flag indicating if the fitting is successful
                "dut_fit_dev": for each cell_name, the deviation of the fitting
                # the fit flag will have the error message if fitting failed
                "signal_common_loss": average loss of the two arms at the signal wavelength
                "signal_diff_loss": average differential loss of the two arms at the signal wavelength
                "signal_cross_fraction": split cross fraction at the signal wavelength
                **cutback_output: optional output for cutback, including common_loss_cutback and diff_loss_cutback
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                "die_id": die.id,
                "gc_measurement_ids": measurement ids for the grating couplers
                "measurement_ids": measurement ids for the DUTs
                "gc_polyfit": the polynomial fit results for the grating couplers
                "dut_meta": the fitting meta-results for the DUTs
            }
    Owner:
        Jingwei Ling (jling@psiquantum.com)
    """
    # get the die and devices, drop the bad measurements for GC
    die = die_query(die_id=die_id).one_or_none()  # .first()
    gc_df = get_test_df(gc_cell_names, die_id, run_id, mask_name, drop=True)
    dut_df = get_test_df(dut_cell_names, die_id, run_id, mask_name, drop=False)
    if dut_df.measurement.isna().all():
        raise ValueError("No valid measurements for the DUTs")
    # preprossing the input parameters
    dut_df['params'] = [copy.deepcopy(default_params) for _ in range(len(dut_df))]
    for key, value in dut_params.items():
        if key in dut_df.cell_name.to_list():
            # print(f"Updating {key} with {value}")
            dut_df.at[dut_df.index[dut_df.cell_name == key][0], 'params'].update(value)

    # generate the gc_loss_polyfit for gc de-embedding
    gc_loss, gc_polyfit = calculate_gc_loss_polyfit(gc_df, gc_polyfit_degree)
    gc_fig = plot_GC(gc_loss, gc_polyfit)

    # get dataset for each DUT, and do de-embedding
    dut_df['dataset'] = None
    dut_df['de_embed'] = None
    dut_df['fit_success'] = False
    dut_df['fit_dev'] = None
    dut_df['fit_params'] = None
    dut_df['fig'] = None
    for idx, row in dut_df.iterrows():
        if row['valid_measurement']:
            # if measurement is valid, get the dataset, otherwise, no bother
            dut_ds = measurement_to_dataset(row['measurement'])
            # check for saturation
            if dut_saturated_power is None:
                # complain if there is inf in ds
                if np.isinf(dut_ds.optical_power_dBm).any():
                    raise ValueError(f"Inf in the optical power for {row['cell_name']}")
            else:
                # set the highest power to the saturated power
                dut_ds.optical_power_dBm = np.minimum(dut_ds.optical_power_dBm, dut_saturated_power)
            if dut_wavelength_correction:
                wavelength_drift = find_wavelength_shift(dut_ds, io_polarity=row['params']['io_polarity'])
                print(f"Found wavelength drift of {wavelength_drift:.3f} nm for {row['cell_name']}")
                dut_ds = shift_ds(dut_ds, shift_wavelength=wavelength_drift)
            dut_df.at[idx, 'dataset'] = dut_ds  # asign pointer
            if all([x in gc_polyfit for x in product(dut_ds.input.values, dut_ds.output.values)]):
                # if can find the gc_polyfit, do de-embedding, otherwise keep the original data
                dut_df.at[idx, 'de_embed'] = True
                dut_ds = de_embed_gc(dut_ds, gc_polyfit)  # de-embedding, pointer, no need to re-asign

    # process each DUT dataset to get the fitting
    for idx, row in dut_df.iterrows():
        # for the valid measurements, do the fitting
        if row['valid_measurement']:
            wl, S = gen_S_from_ds(row['dataset'], **row['params'])
            # print(f'spectra shape: {S.shape}')
            try:
                if row['params']['segment_method'] == 'by_values':
                    segmented_spectra = segment_spectra_by_values(wl, S, **row['params'])
                else:
                    segmented_spectra = segment_spectra_by_peaks(wl, S, **row['params'])
                fitted_segments = fit_spectra_by_segments(segmented_spectra=segmented_spectra, **row['params'])
                wl, original_spectra, fitted_spectra, fit_params = connect_fitted_segments(fitted_segments)
                # add a judging function here to check if the fitting is successful
                dut_df.at[idx, 'fit_params'] = fit_params.copy()
                fitting_success, fit_dev = judge_fit(wl, fitted_spectra, original_spectra, **row['params'])
                title = f"""Fitting Results for:
                {row['cell_name']}
                {row['device']} - {row['measurement']} - {row['measurement'].timestamp}
                gc_de_embed ={row.de_embed}, dev={fit_dev:.3f}, fit {'ok' if fitting_success else 'fail'}"""
                dut_df.at[idx, 'fig'] = plot_fit_results(wl, original_spectra, fitted_spectra, fit_params,
                                                         main_title=title, **row['params'])
                dut_df.at[idx, 'fit_dev'] = fit_dev
                dut_df.at[idx, 'fit_success'] = fitting_success
            except Exception as e:
                # print(f"Failed to fit {row['cell_name']}")
                dut_df.at[idx, 'fit_success'] = f'error:{str(e)}'
                # raise e
    # generate the output

    dut_df["signal_common_loss"] = dut_df.fit_params.apply(_calculate_mean_param, param_name='c_loss',
                                                           center_wl=SIGNAL_WAVELENGTH_NM)
    dut_df["signal_diff_loss"] = dut_df.fit_params.apply(_calculate_mean_param, param_name='d_loss',
                                                         center_wl=SIGNAL_WAVELENGTH_NM)
    dut_df["signal_cross_fraction"] = dut_df.fit_params.apply(_calculate_mean_param, param_name='cross_fraction',
                                                              center_wl=SIGNAL_WAVELENGTH_NM)
    # for cutback, if cutback_parameters is not None, do the cutback
    cutback_output = {}
    cb_fig = None
    if cutback_parameters is not None:
        output_unit = 'dB' if cutback_unit is None else f'dB/{cutback_unit}'
        cutback_output['cutback_unit'] = output_unit
        dut_df['cutback_param'] = cutback_parameters
        # Filter out rows where 'cutback_param' is None or 0
        cutback_df = dut_df[dut_df['cutback_param'].notnull() & (dut_df['cutback_param'] != 0)].copy()
        cutback_df = cutback_df[['cutback_param', 'signal_common_loss',
                                'signal_diff_loss', 'fit_success']]
        # take the absolute value of the loss
        cutback_df['signal_common_loss'] = cutback_df['signal_common_loss'].apply(
            lambda x: abs(x) if x is not None else None)
        cutback_df['signal_diff_loss'] = cutback_df['signal_diff_loss'].apply(
            lambda x: abs(x) if x is not None else None)
        cutback_df['fit_success'] = cutback_df['fit_success'].apply(
            lambda x: True if x is True else False)
        # choose if ignore the invalid points
        if ignore_invalid_points:
            cutback_df = cutback_df[cutback_df['fit_success']]
        # if the cutback_df is not empty and the remaining rows are all successful
        if cutback_df.empty or not all(cutback_df['fit_success']):
            cutback_output['common_loss_cutback'] = None
            cutback_output['common_loss_intercept'] = None
            cutback_output['diff_loss_cutback'] = None
            cutback_output['diff_loss_intercept'] = None
        else:
            slope, intercept = calculate_slope(cutback_df, 'cutback_param', 'signal_common_loss',
                                               cutback_through_0=cutback_through_0)
            cutback_output['common_loss_cutback'] = slope
            cutback_output['common_loss_intercept'] = intercept
            slope, intercept = calculate_slope(cutback_df, 'cutback_param', 'signal_diff_loss',
                                               cutback_through_0=cutback_through_0)
            cutback_output['diff_loss_cutback'] = slope
            cutback_output['diff_loss_intercept'] = intercept
            cb_fig = plot_cutback(cutback_df, cutback_unit, cutback_through_0)
    # generate the meta output, convert everything to json serializable
    gc_polyfit_meta = {}
    gc_measurement_ids = gc_df.measurement.apply(lambda x: x.id).to_list()
    for key, value in gc_polyfit.items():
        gc_polyfit_meta[str(key)] = value.tolist()
    columns_to_keep = ['cell_name', 'device', 'measurement', 'valid_measurement', 'de_embed',
                       'fit_success', 'fit_params']
    dut_df_output = dut_df[columns_to_keep].copy()
    dut_df_output['device'] = dut_df_output['device'].apply(lambda x: x.id)
    dut_df_output['measurement'] = dut_df_output['measurement'].apply(lambda x: x.id)
    dut_df_output['fit_params'] = dut_df_output['fit_params'].apply(
        lambda x: {k: v.tolist() for k, v in x.items()} if type(x) is dict else None)
    dut_meta = dut_df_output.to_dict(orient='list')

    # generate the output plots
    supplementary_figs = dut_df.dropna(subset=['fig']).set_index('cell_name')['fig'].to_dict()

    if cb_fig is not None:
        summary_plot = matplotlib_fig_to_png(cb_fig)
        supplementary_figs['gc_fit'] = gc_fig
    else:
        summary_plot = matplotlib_fig_to_png(gc_fig)
    supplementary_plots = matplotlib_fig_dict_to_png_dict(supplementary_figs)
    # return the output
    return AnalysisFunctionOutput(
            die_id=die.id,
            output={
                "run_id": run_id,
                "wafer_name": die.wafer.name,
                "die_x": die.x,
                "die_y": die.y,
                "dut_cell_names": dut_df.cell_name.to_list(),
                "dut_valid_measurement": dut_df.valid_measurement.to_list(),
                "dut_de_embed": dut_df.de_embed.to_list(),
                "dut_fit_success": dut_df.fit_success.to_list(),
                "dut_fit_dev": dut_df.fit_dev.to_list(),
                "signal_common_loss": dut_df.signal_common_loss.to_list(),
                "signal_diff_loss": dut_df.signal_diff_loss.to_list(),
                "signal_cross_fraction": dut_df.signal_cross_fraction.to_list(),
                **cutback_output,
            },
            meta={
                **die_meta(die),
                "gc_measurement_ids": gc_measurement_ids,
                "measurement_ids": gc_measurement_ids+dut_meta['measurement'],
                "gc_polyfit": gc_polyfit_meta,
                "dut_meta": dut_meta,
            },
            summary_plot=summary_plot,
            supplementary_plots=supplementary_plots,
        )

# %% The utiliti functions


def convert_ds_to_df(ds: xr.Dataset) -> pd.DataFrame:
    """
    Convert the dataset to a pandas dataframe.
    """
    df = ds.to_dataframe().reset_index()
    df_cleaned = df.dropna(subset=["optical_power_dBm"]).reset_index(drop=True)
    # rename the column input to optical_in and output to optical_out
    df_cleaned = df_cleaned.rename(columns={"input": "optical_in", "output": "optical_out"})
    return df_cleaned


def stack_ds(ds: xr.Dataset) -> xr.Dataset:
    """
    Stack the datasets together.
    """
    ds = ds.sortby("input").sortby("output")  # sort the dataset first
    ds_ = ds.stack(ports=("input", "output"))
    ds_ = ds_.dropna(dim="ports")
    return ds_


def get_test_df(cell_names, die_id, run_id, mask_name, drop=False):
    # Initialize an empty DataFrame
    df = pd.DataFrame(columns=['cell_name', 'device', 'measurement', 'valid_measurement'])
    df['cell_name'] = cell_names

    # Iterate over the rows to populate the rest of the columns
    for idx, row in df.iterrows():
        # Query device based on the cell name
        device = device_query(cell_name=row['cell_name'], mask_name=mask_name).one_or_none()
        df.loc[idx, 'device'] = device

        # Query measurement for the device and other parameters
        m = measurement_query(
            die_id=die_id,
            device_id=device.id,
            run_id=run_id,
            mask_name=mask_name,
            measurement_type="Spectrum"
        )
        m = m.order_by(models.Measurement.timestamp.desc())
        m = m.first()
        # Set measurement and 'valid_measurement' status
        df.loc[idx, 'measurement'] = m
        df.loc[idx, 'valid_measurement'] = m is not None and m.is_bad is False

    # Drop bad measurements and reset the index
    if drop:
        df = df[df['valid_measurement']].reset_index(drop=True)

    return df


def calculate_gc_loss_polyfit(gc_df, gc_polyfit_degree=4):
    # generate the gc_loss_polyfit for gc de-embedding
    gc_loss = {}
    for idx, row in gc_df.iterrows():
        ds = measurement_to_dataset(row['measurement'])
        ds = stack_ds(ds)
        for x, y in ds.ports.to_numpy():
            ds_sel = ds.sel(input=x, output=y)
            # if the optical power is too low, skip the gc data, it is not good
            if ds_sel.optical_power_dBm.max() < -40:
                continue
            if (x, y) not in gc_loss:
                gc_loss[(x, y)] = [[], []]
                gc_loss[(y, x)] = [[], []]
            gc_loss[(x, y)][0].extend(ds_sel.wavelength_nm.to_numpy())
            gc_loss[(x, y)][1].extend(ds_sel.optical_power_dBm.to_numpy())
            # inversion symmetry gc_loss[(y, x)] = gc_loss[(x, y)]
            gc_loss[(y, x)][0].extend(ds_sel.wavelength_nm.to_numpy())
            gc_loss[(y, x)][1].extend(ds_sel.optical_power_dBm.to_numpy())

    gc_loss_polyfit = {}
    for key, value in gc_loss.items():
        gc_loss_polyfit[key] = np.polyfit(value[0], value[1], gc_polyfit_degree)

    return gc_loss, gc_loss_polyfit


def de_embed_gc(dut_ds, gc_polyfit):
    # Create a new variable in the dataset to store de-embedded power
    dut_ds['de_embedded_power'] = dut_ds.optical_power_dBm
    # Iterate over input and output combinations
    for (x, y) in product(dut_ds.input.values, dut_ds.output.values):
        # Get the polynomial coefficients for this input/output pair
        coeffs = gc_polyfit[(x, y)]
        # Subtract the polynomial fit from the optical power
        dut_ds.sel(input=x, output=y)['de_embedded_power'] -= np.polyval(
            coeffs, dut_ds.sel(input=x, output=y)['wavelength_nm'])
    # Return the modified dataset (optional, since modifications are in-place)
    return dut_ds


# find the relative wavelength drift between different input port
def find_wavelength_shift(dut_ds: xr.Dataset, io_polarity=1):
    inputs = dut_ds.input.values
    outputs = dut_ds.output.values
    if io_polarity == 1:
        power_x1 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[1])
        power_x2 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[0])
    else:
        power_x1 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[0])
        power_x2 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[1])
    wavelength_nm = dut_ds.wavelength_nm
    interp_power_x2 = interp1d(wavelength_nm, power_x2, kind='linear', fill_value="extrapolate")

    def _spectral_difference(shift):
        shifted_wavelength = wavelength_nm + shift
        shifted_power_x2 = interp_power_x2(shifted_wavelength)
        difference = np.sum((power_x1 - shifted_power_x2) ** 2)  # Sum of squared differences
        return difference
    result = minimize(_spectral_difference, x0=0, bounds=[(-1, 1)])
    wavelength_shift = result.x[0]
    return wavelength_shift


# shift the wavelength of the dataset for the second input port to match the first
def shift_ds(ds: xr.Dataset, shift_wavelength=0):
    shifted_ds = ds.copy(deep=True)
    shift_input = ds.input.values[-1]
    data = shifted_ds.optical_power_dBm.sel(input=shift_input)
    shifted_wavelength = shifted_ds.wavelength_nm + shift_wavelength
    shifted_data = data.interp(wavelength_nm=shifted_wavelength, method='linear')
    shifted_ds.optical_power_dBm.loc[dict(input=shift_input)] = shifted_data
    return shifted_ds


def gen_S_from_ds(ds, io_polarity=1,
                  wl_range=[1520, 1580], *Args, **Kwargs):
    optical_in = [0, 1]
    optical_out = optical_in[::io_polarity]  # io polarity is 1 or -1
    filtered_ds = ds.sel(wavelength_nm=slice(wl_range[0], wl_range[1]))
    wl = filtered_ds.wavelength_nm.values
    S_shape = (len(filtered_ds.wavelength_nm), 2, 2)
    S = np.zeros(S_shape)
    for o_in, o_out in product([0, 1], [0, 1]):
        input = filtered_ds.input.values[optical_in[o_in]]
        output = filtered_ds.output.values[optical_out[o_out]]
        S[:, o_in, o_out] = filtered_ds.sel(input=input, output=output).optical_power_dBm.values
    return wl, S


# %% The fitting functions
# physics functions
def DC_coupler(cos_theta):
    sin_theta = np.sqrt(1-cos_theta**2)
    # Initialize the output array with the correct shape
    output_shape = (cos_theta.size, 2, 2)
    output = np.zeros(output_shape, dtype=complex)

    # Fill in the values
    output[:, 0, 0] = cos_theta
    output[:, 0, 1] = 1j * sin_theta
    output[:, 1, 0] = 1j * sin_theta
    output[:, 1, 1] = cos_theta

    return output


def Waveguides(c_loss, d_loss, d_phi):
    # c_loss is common loss, d_loss is differential loss, d_phi is differential phase
    t1 = 10**(c_loss/20+d_loss/40)*np.exp(1j*d_phi)  # arm 1 loss + grating coupler loss
    t2 = 10**(c_loss/20-d_loss/40)
    output_shape = (c_loss.size, 2, 2)
    output = np.zeros(output_shape, dtype=complex)
    output[:, 0, 0] = t1
    output[:, 0, 1] = 0
    output[:, 1, 0] = 0
    output[:, 1, 1] = t2
    return output


def MZI(cos_theta, c_loss, d_loss, d_phi):
    C = DC_coupler(cos_theta)
    A = Waveguides(c_loss, d_loss, d_phi)
    # get the transfer matrix of the MZI
    S = np.matmul(C, np.matmul(A, C))
    return S


def MZI_spectra(cos_theta, c_loss, d_loss, d_phi, gc01=0, gc10=0):
    s = MZI(cos_theta, c_loss, d_loss, d_phi)
    S = np.abs(s)**2
    # add the GC coupler loss
    S[:, 0, 1] = S[:, 0, 1] * 10 ** (gc01/10)
    S[:, 1, 0] = S[:, 1, 0] * 10 ** (gc10/10)
    # gc11=gc10+gc01 should be there, but just in case GC is instable
    S[:, 1, 1] = S[:, 1, 1] * 10 ** ((gc10+gc01)/10)  # gc11=gc10+gc01
    return S


def MZI_spectra_dB(cos_theta, c_loss, d_loss, d_phi, gc01=0, gc10=0):
    return 10*np.log10(MZI_spectra(cos_theta, c_loss, d_loss, d_phi, gc01, gc10))


# function for fitting

def flatten_params(params):
    """Convert a dictionary of parameters into a flat array."""
    flat_params = []
    n_pars = {}
    for key in ['cos_theta', 'c_loss', 'd_loss', 'd_phi', 'gc01', 'gc10']:
        if key in params:
            flat_params.extend(params[key] if isinstance(params[key], (list, np.ndarray)) else [params[key]])
            n_pars[key] = len(params[key])
    return (np.array(flat_params), n_pars)


def reconstruct_params(flat_params, n_pars):
    """Reconstruct the dictionary of parameters from a flat array."""
    params = {}
    idx = 0
    for key in ['cos_theta', 'c_loss', 'd_loss', 'd_phi', 'gc01', 'gc10']:
        params[key] = flat_params[idx:idx + n_pars[key]]
        idx += n_pars[key]
    return params


def fit_spectra_to_poly(wl, spectra_dB, params, fit_method='linear',
                        regularization_weight=0.0, cross_port_weight=0.5,
                        *Args, **Kwargs):
    def model(flat_params, wl, n_pars):
        params = reconstruct_params(flat_params, n_pars)
        for key in params.keys():
            params[key] = np.polyval(params[key][::-1], wl)
        if fit_method == 'linear':
            spectra_pred = MZI_spectra(**params)
        elif fit_method == 'log':
            spectra_pred = MZI_spectra_dB(**params)
        return spectra_pred

    def residuals(flat_params, wl, spectra, n_pars):
        spectra_pred = model(flat_params, wl, n_pars)
        diff = spectra_pred - spectra
        # apply the cross port weight
        diff[:, 0, 1] = diff[:, 0, 1] * cross_port_weight*2
        diff[:, 1, 0] = diff[:, 1, 0] * cross_port_weight*2
        diff[:, 0, 0] = diff[:, 0, 0] * (1-cross_port_weight)*2
        diff[:, 1, 1] = diff[:, 1, 1] * (1-cross_port_weight)*2
        # Regularization term: penalize deviation from initial guess
        regularization = regularization_weight * np.sum((flat_params - flat_params_init)**2)
        return np.concatenate([diff.flatten(), [regularization]])

    flat_params_init, n_pars = flatten_params(params)
    # set the bounds for the parameters, especially cos_theta and gc
    bounds = ([-1.0, -70, -50, -2*np.pi, -np.inf]+[-3.0]*(len(flat_params_init)-5),
              [1.0, 10, 50, 2*np.pi, np.inf]+[3.0]*(len(flat_params_init)-5))
    if fit_method == 'linear':
        spectra = 10**(spectra_dB / 10)
        result = least_squares(residuals, flat_params_init, args=(wl, spectra, n_pars),
                               bounds=bounds)  # , xtol=1e-10, ftol=1e-10, gtol=1e-10)
    elif fit_method == 'log':
        result = least_squares(residuals, flat_params_init, args=(wl, spectra_dB, n_pars),
                               bounds=bounds)  # , xtol=1e-10, ftol=1e-10, gtol=1e-10)
    params_final = reconstruct_params(result.x, n_pars)
    return params_final


def gen_fit_spectra(wl, params):
    params_spec = {}
    for key in params.keys():
        params_spec[key] = np.polyval(params[key][::-1], wl)
    spectra = MZI_spectra(**params_spec)
    return spectra


def gen_fit_spectra_dB(wl, params):
    params_spec = {}
    for key in params.keys():
        params_spec[key] = np.polyval(params[key][::-1], wl)
    spectra_dB = MZI_spectra_dB(**params_spec)
    return spectra_dB

# function for spectrum processing


def _verify_lookahead(x, lookahead_x):
    """
    Utility function to obtain the number of points in an interval by allowing the user to
        specify the length of the interval (lookahead_x) in units of the initial array (x)
    """
    lookahead_pts = int(float(lookahead_x) / (abs(x[-1] - x[0]) / (len(x))))
    if lookahead_pts < 2:
        lookahead_pts = 2
        Warning("Lookahead points for peakfind window must be at least 2. Setting lookahead_pts to 2.")
    return lookahead_pts


def _envelope_from_throughs(idx_t, wavelength_m, power_s):

    """
    get the envelope from the troughs/maxima of the spectrum
    """
    fit = np.polyfit(wavelength_m[idx_t], power_s[idx_t], 4)
    envelope = np.polyval(fit, wavelength_m)

    return envelope


def find_peaks(wl_nm, spectra_dB, window_size_nm=0.05, std_factor=0.1):
    lookahead_pts = _verify_lookahead(wl_nm, window_size_nm)
    idx_p = {}
    for i, j in product(range(2), range(2)):
        power_dB = spectra_dB[:, i, j]
        idx_p[(i, j)] = peak_detect(power_dB, "min", lookahead_pts, std_factor)
    return idx_p


def segment_spectra_by_peaks(wl_nm, spectra_dB, window_size_nm=0.05, std_factor=0.1,
                             *Args, **Kwargs):
    idx_p = find_peaks(wl_nm, spectra_dB, window_size_nm, std_factor)
    segments = []
    # Segment the spectra_dB[:, i, j] based on the peaks of s01, crossport
    idx_p01 = idx_p[(0, 0)][1:-1]  # exclude the first and last peaks
    # Only include segments between peaks (exclude the first and last segments)
    for i in range(len(idx_p01) - 1):
        segments += [{
            'wl_nm': wl_nm[idx_p01[i]:idx_p01[i + 1]],
            'spectra_dB': spectra_dB[idx_p01[i]:idx_p01[i + 1], :, :],
        }]
    return segments


def segment_spectra_by_values(wl_nm=None, spectra_dB=None,
                              wl_segment=np.linspace(1550, 1570, 10),
                              *Args, **Kwargs):
    segments = []
    wl_nm = np.array(wl_nm)
    for i in range(len(wl_segment)-1):
        idx = np.where((wl_nm >= wl_segment[i]) & (wl_nm < wl_segment[i+1]))[0]
        segments += [{
            'wl_nm': wl_nm[idx],
            'spectra_dB': spectra_dB[idx, :, :],
        }]
    return segments


def fit_spectra_by_segments(segmented_spectra, fit_method='linear', continuity=0.2,
                            cross_port_weight=0.5, *Args, **Kwargs):
    segments = copy.deepcopy(segmented_spectra)
    # fit for the first segment
    segment = segments[0]
    wl_seg, spec_seg = segment['wl_nm'], segment['spectra_dB']
    smax, smin = np.zeros((2, 2)), np.zeros((2, 2))
    for i, j in product(range(2), range(2)):
        smax[i, j] = np.max(spec_seg[:, i, j])
        smin[i, j] = np.min(spec_seg[:, i, j])
    # wave hand and get some initial guesses
    gc01_ = 0
    gc10_ = 0
    c_loss_ = smax[0, 0]
    # wl=wl[0] d_phi= 0
    d_phi1_ = 2*np.pi/(wl_seg[-1]-wl_seg[0])
    d_phi0_ = (0-d_phi1_*wl_seg[0]) % (2*np.pi)
    params_init = {
                'cos_theta': [0.5],
                'c_loss': [c_loss_],
                'd_loss': [1],
                'd_phi': [d_phi0_, d_phi1_],
                'gc01': [gc01_],
                'gc10': [gc10_],
                }
    # print(f"Initial guess: {params_init}")
    segments[0]['fit_param'] = fit_spectra_to_poly(wl=wl_seg,
                                                   spectra_dB=spec_seg,
                                                   params=params_init,
                                                   fit_method=fit_method,
                                                   regularization_weight=continuity,
                                                   cross_port_weight=cross_port_weight,)
    # use the fitted parameters to fit the rest of the segments
    for i in range(1, len(segments)):
        segment = segments[i]
        wl_seg, spec_seg = segment['wl_nm'], segment['spectra_dB']
        segments[i]['fit_param'] = fit_spectra_to_poly(wl=wl_seg,
                                                       spectra_dB=spec_seg,
                                                       params=segments[i-1]['fit_param'],
                                                       regularization_weight=continuity,
                                                       cross_port_weight=cross_port_weight,
                                                       fit_method=fit_method)
    for i in range(len(segments)):
        segments[i]['fit_spectra'] = gen_fit_spectra(segments[i]['wl_nm'], segments[i]['fit_param'])
    return segments


def connect_fitted_segments(segments):
    # return wl, original spectra, fitted spectra
    wl = np.concatenate([segments[i]['wl_nm'] for i in range(len(segments))], axis=0)
    original_spectra = np.concatenate([segments[i]['spectra_dB'] for i in range(len(segments))], axis=0)
    fitted_spectra = np.concatenate([segments[i]['fit_spectra'] for i in range(len(segments))], axis=0)
    wl_s = np.array([segments[i]['wl_nm'][0]/2+segments[i]['wl_nm'][-1]/2 for i in range(len(segments))])
    fit_params = {}
    for key in segments[0]['fit_param'].keys():
        fit_params[key] = np.array([segments[i]['fit_param'][key][0] for i in range(len(segments))])
    fit_params['wl_s'] = wl_s
    fit_params['cross_fraction'] = 1 - np.abs(fit_params['cos_theta'])**2
    original_spectra = 10**(original_spectra/10)
    return wl, original_spectra, fitted_spectra, fit_params


# post processing, judging the fitting quality at interested range
def judge_fit(wl, fitted_spectra, original_spectra, judge_threshold=0.05,
              judge_wl_range=[SIGNAL_WAVELENGTH_NM-5, SIGNAL_WAVELENGTH_NM+5],
              *Args, **Kwargs):
    mask = (wl > judge_wl_range[0]) & (wl < judge_wl_range[1])
    fitted_spectra = fitted_spectra[mask]
    original_spectra = original_spectra[mask]
    original_dev = np.std(original_spectra, axis=0)
    dev = np.abs(fitted_spectra - original_spectra)**2/original_dev**2
    mean_dev = float(np.mean(dev))
    print(f"Mean deviation: {mean_dev}")
    return bool(mean_dev < judge_threshold), mean_dev

# %% output data processing functions


def _calculate_mean_param(fit_params, param_name='c_loss', center_wl=SIGNAL_WAVELENGTH_NM):
    if fit_params is None:
        return None
    wl_min = center_wl - 5
    wl_max = center_wl + 5
    wl_s = fit_params['wl_s']
    param = fit_params[param_name]
    mask = (wl_s >= wl_min) & (wl_s <= wl_max)
    return np.mean(param[mask])


def calculate_slope(df=None, x: str = None, y: str = None, cutback_through_0=False):
    # Check if all values in df.x are the same
    if df[x].nunique() == 1:
        # If all x values are the same, return the average slope (y/x)
        return (df[y] / df[x]).mean(), 0
    else:
        # Perform linear regression
        X = df[[x]]  # Reshape to 2D array for sklearn
        Y = df[y]
        model = LinearRegression(fit_intercept=not cutback_through_0)
        model.fit(X, Y)
        # If cutback_through_0 is True, the intercept is forced to be 0
        intercept = 0 if cutback_through_0 else model.intercept_
        return model.coef_[0], intercept


# %% The plotting functions


def plot_s(wl, S_meas, x_lims=None):
    with plt.ioff():  # Disable interactive plotting
        fig = plt.figure()
        plt.plot(wl, S_meas[:, 0, 0], label='S00')
        plt.plot(wl, S_meas[:, 0, 1], label='S01')
        plt.plot(wl, S_meas[:, 1, 0], label='S10')
        plt.plot(wl, S_meas[:, 1, 1], label='S11')
        plt.xlabel("Wavelength (m)")
        plt.ylabel("Optical power (dBm)")
        if x_lims:
            plt.xlim(x_lims)
        plt.legend()
        plt.close(fig)
    return fig


def plot_GC(gc_loss, gc_loss_polyfit):
    with plt.ioff():  # Disable interactive plotting
        fig = plt.figure(figsize=(10, 6))
        for key, coeffs in gc_loss_polyfit.items():
            x, y = key
            # Generate 100 points for smooth curve
            wavelengths = np.linspace(min(gc_loss[key][0]), max(gc_loss[key][0]), 100)
            # Evaluate the polynomial at the wavelengths
            fitted_power = np.polyval(coeffs, wavelengths)

            # Plot the fitted curve
            plt.plot(wavelengths, fitted_power, label=f'Fit ({x}, {y})')

            # Plot the raw data points
            plt.scatter(gc_loss[key][0], gc_loss[key][1], label=f'Raw Data ({x}, {y})', alpha=0.4)

        # Add labels, title, and legend
        plt.xlabel('Wavelength (nm)')
        plt.ylabel('Optical Power (dBm)')
        plt.title('Polynomial Fit and Raw Data for Grating Couplers')
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', prop={'size': 5}, borderaxespad=0., ncol=2)
        # Place legend outside the plot
        plt.grid(True)
        plt.tight_layout()  # Adjust layout to prevent overlap
        plt.close()
    return fig


def plot_fit_results(wl, original_spectra, fitted_spectra, fit_params,
                     main_title="Fit Results", fit_method='linear', *Args, **Kwargs):
    with plt.ioff():  # Disable interactive plotting
        fig, axes = plt.subplots(2, 2, figsize=(12, 10))
        # Add a big title for the entire figure
        fig.suptitle(main_title, fontsize=16, y=1.02)  # `y` adjusts the vertical position
        # 1st subplot: original vs fitted spectra
        ax = axes[0, 0]
        colors = ['#FF6F61', '#6B5B95', '#88B04B']
        for i in range(original_spectra.shape[1]):
            for j in range(original_spectra.shape[2]):
                if fit_method == 'linear':
                    ax.plot(wl, original_spectra[:, i, j],
                            label=f'Original $S_{{{i+1}{j+1}}}$', linestyle='-')
                    ax.plot(wl, fitted_spectra[:, i, j],
                            label=f'Fitted  $S_{{{i+1}{j+1}}}$', linestyle='--')
                elif fit_method == 'log':
                    ax.plot(wl, 10*np.log10(original_spectra[:, i, j]),
                            label=f'Original $S_{{{i+1}{j+1}}}$', linestyle='-')
                    ax.plot(wl, 10*np.log10(fitted_spectra[:, i, j]),
                            label=f'Fitted  $S_{{{i+1}{j+1}}}$', linestyle='--')
        ax.set_xlabel('Wavelength (nm)')
        ax.set_ylabel('Spectra Value')
        ax.set_title('Original vs Fitted Spectra')
        ax.legend(fontsize='small', ncol=2)

        # 2nd subplot: c_loss vs. wl_s
        ax = axes[0, 1]
        ax.plot(fit_params['wl_s'], fit_params['c_loss'], 'o-', color=colors[0])
        ax.set_xlabel('Wavelength (nm)')
        ax.set_ylabel('Common Loss (dB)')
        ax.set_title("Fit Params: Common Loss vs. wl")

        # 3rd subplot: d_loss vs. wl_s
        ax = axes[1, 0]
        ax.plot(fit_params['wl_s'], fit_params['d_loss'], 'o-', color=colors[1])
        ax.set_xlabel('Wavelength (nm)')
        ax.set_ylabel('Diff Loss (dB)')
        ax.set_title("Fit Params: Diff Loss vs. wl")

        # 4th subplot: cross_fraction vs. wl_s
        ax = axes[1, 1]
        ax.plot(fit_params['wl_s'], (1 - np.abs(fit_params['cos_theta'])**2) * 100, 'o-',
                color=colors[2])
        ax.set_xlabel('Wavelength (nm)')
        ax.set_ylabel('cross_fraction (%)')
        ax.set_title("Fit Params: cross_fraction vs. wl")

        plt.tight_layout()
        plt.close(fig)
        return fig


def plot_cutback(cutback_df, cutback_unit, cutback_through_0=False):
    output_unit = 'dB' if cutback_unit is None else f'dB/{cutback_unit}'
    cutback_unit = '' if cutback_unit is None else cutback_unit
    with plt.ioff():  # Disable interactive plotting
        fig, axes = plt.subplots(2, 1, figsize=(10, 10))
        # Add a big title for the entire figure
        fig.suptitle("Cutback Results", fontsize=16, y=1.02)  # `y` adjusts the vertical position
        # 1st subplot: common_loss_cutback vs. cutback_param
        ax = axes[0]
        ax.plot(cutback_df['cutback_param'], cutback_df['signal_common_loss'], 'o', label='Data')
        common_loss_slope, intercept = calculate_slope(cutback_df, 'cutback_param', 'signal_common_loss',
                                                       cutback_through_0=cutback_through_0)
        x_values = cutback_df['cutback_param'].unique().tolist()
        if len(x_values) == 1:
            x_values = [0, x_values[0]]
        y_values = np.polyval([common_loss_slope, intercept], x_values)
        ax.plot(x_values, y_values, '--',
                label=f'Fit: {common_loss_slope:.2f} {output_unit}')
        ax.set_xlabel(f'Cutback Parameter ({cutback_unit})')
        ax.set_ylabel('Common Loss (dB)')
        ax.set_title('Common Loss Cutback')
        ax.legend()

        # 2nd subplot: diff_loss_cutback vs. cutback_param
        ax = axes[1]
        ax.plot(cutback_df['cutback_param'], cutback_df['signal_diff_loss'], 'o', label='Data')
        diff_loss_slope, intercept = calculate_slope(cutback_df, 'cutback_param', 'signal_diff_loss',
                                                     cutback_through_0=cutback_through_0)
        x_values = cutback_df['cutback_param'].unique().tolist()
        if len(x_values) == 1:
            x_values = [0, x_values[0]]
        y_values = np.polyval([diff_loss_slope, intercept], x_values)
        ax.plot(x_values, y_values, '--',
                label=f'Fit: {diff_loss_slope:.2f} {output_unit}')
        ax.set_xlabel(f'Cutback Parameter ({cutback_unit})')
        ax.set_ylabel('Diff Loss (dB)')
        ax.set_title('Diff Loss Cutback')
        ax.legend()

        plt.tight_layout()
        plt.close(fig)
        return fig
