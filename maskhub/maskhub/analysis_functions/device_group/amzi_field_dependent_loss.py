from maskhub import models
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
)
from maskhub.analysis_functions.utils.queries import (
    die_query,
    device_group_query,
    measurement_query,
)
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataset,
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.utils.resonances import peak_detect
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.output_validation import ensure_json_serializable
import copy
from typing import Optional
import numpy as np
import pandas as pd
import xarray as xr
from itertools import product
import matplotlib.pyplot as plt
from scipy.optimize import least_squares, minimize
from scipy.interpolate import interp1d
from scipy.ndimage import maximum_filter1d, gaussian_filter
from scipy.signal import find_peaks as find_peaks_scipy
from sklearn.linear_model import LinearRegression


# %% The main function
def amzi_fdl_cutback(
    device_group_id: int,
    run_id: int = None,
    die_id: int = None,
    device_subset: Optional[list[str]] = None,
    setpoint_voltage: Optional[list[float]] = [0, 40, 15, 0, -40, -15, 0],
    wavelength_range_nm: Optional[list[float]] = [
        SIGNAL_WAVELENGTH_NM - 5,
        SIGNAL_WAVELENGTH_NM + 5,
    ],
    fit_method: Optional[str] = "log",
    cross_port_weight: Optional[float] = 0.95,
    judge_threshold: Optional[float] = 0.2,
    show_linear_fit: Optional[bool] = False,
):
    """
    Field dependent loss from fitting AMZI spectra with curve
    The function will fit the AMZI spectra with a curve, and then calculate the loss at signal wavelength.
    The loss will be normalized and fitted to a linear function of the voltage.
    The output will be the aggregated normalized loss v.s. voltage for each device in the device group.

    Args:
        device_group_id: The device group id.
        run_id: The run id.
        die_id: The die id.
        device_subset: The device subset.
        wavelength_range_nm: The wavelength range of fitting.
        fit_method: The method of fitting, use 'log' for log scale, 'linear' for linear scale. Default is 'log'.
        cross_port_weight: The weight of the cross port in the fitting. Default is 0.95.
        judge_threshold: The threshold for the deviation of the fitted curve from the original curve. Default is 0.2.

    Returns:
        The Analysis output given the device group id, and the fitting results for each device.
        Metadata of the analysis including traceability information of die_id, run_id, and measurement_ids.
        A summary plot of the normalized field dependent loss of each device.
        Supplementary plots of the fitting results for each device.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                "fom_field_dependent_loss": the field dependent loss of the device group
                "cell_name": the cell name of the device
                "setpoint": the voltage of the device
                'fit_success': the fitting success of the device at each setpoint
                'fit_dev': the deviation of the fitted curve from the original curve
                'signal_diff_loss': the loss at the signal wavelength
                'slope_fdl': the slope of the linear fit of the normalized loss vs. setpoint, outlier excluded
                'intercept_fdl': the intercept of the linear fit of the normalized loss vs. setpoint, outlier excluded
                'filtered_setpoint': the setpoint after outlier exclusion
                'filtered_loss': the loss after outlier exclusion
                'normalized_loss': the normalized loss at each setpoint, outlier excluded
                'mean_loss': the mean loss at each setpoint, outlier excluded
                'fom_field_dependent_loss': the average field dependent loss increase of the device group
            }

        The :code:`meta` fields are specified as follows:
        :code:`meta`: ::
            {
                "run_id": run_id,
                **die_meta(die),
                "device_subset": device_subset,
                "wavelength_range_nm": wavelength_range_nm,
                "fit_method": fit_method,
                "judge_threshold": judge_threshold,
                "measurement_ids": measurement_ids,
            }

    Owner:
        Jingwei Ling (jling@psiquantum.com)

    """
    device_group = device_group_query(device_group_id=device_group_id).one_or_none()
    die = die_query(die_id=die_id).one_or_none()
    # get the test dataframe
    try:
        dut_df = get_test_df(device_group, device_subset, run_id, die_id)
    except Exception as e:
        raise ValueError(f"Error in getting the test dataframe: {e}")
    measurement_ids = [m.id for m in dut_df["measurement"].unique()]
    dut_df[["setpoint", "io_polarity", "FSR"]] = None
    # shift the wavelength, and do all the pre-processing
    for idx, row in dut_df.iterrows():
        if row["valid_measurement"]:
            dut_df.at[idx, "setpoint"] = row["dataset"].setpoint.values
            shifted_ds = shift_ds(row["dataset"])
            # find the io_polarity and FSR
            dut_df.at[idx, "io_polarity"] = find_polarity(shifted_ds)
            FSR = find_FSR(shifted_ds)
            dut_df.at[idx, "FSR"] = FSR
            # normalize the dataset
            normalized_ds = normalize_ds(shifted_ds, envelope_window_nm=FSR)
            # extract the wavelength range
            normalized_ds = normalized_ds.sel(
                wavelength_nm=slice(wavelength_range_nm[0], wavelength_range_nm[1])
            )
            dut_df.at[idx, "dataset"] = normalized_ds

    # explode the dataframe to have the setpoint as a separate column
    dut_df_exploded = dut_df.copy(deep=True)
    # re-assign the dataset for each setpoint
    dut_df_exploded = dut_df_exploded.explode("setpoint").reset_index(drop=True)
    for idx, row in dut_df_exploded.iterrows():
        dut_df_exploded.at[idx, "dataset"] = dut_df_exploded.at[idx, "dataset"].sel(
            setpoint=row["setpoint"]
        )
    dut_df = dut_df_exploded
    # fit the curve for each device at each setpoint
    dut_df["fit_success"] = False
    dut_df["fit_dev"] = None
    dut_df["fit_params"] = None
    dut_df["fig"] = None
    for idx, row in dut_df.iterrows():
        if row["valid_measurement"]:
            wl, S = gen_S_from_ds(row["dataset"], io_polarity=row["io_polarity"])
            try:
                segmented_spectra = segment_spectra_by_peaks(
                    wl, S, window_size_nm=row["FSR"] * 0.5
                )
                fitted_segments = fit_spectra_by_segments(
                    segmented_spectra=segmented_spectra,
                    cross_port_weight=cross_port_weight,
                )
                wl, original_spectra, fitted_spectra, fit_params = (
                    connect_fitted_segments(fitted_segments)
                )
                dut_df.at[idx, "fit_params"] = fit_params
                fitting_success, fit_dev = judge_fit(
                    wl,
                    fitted_spectra,
                    original_spectra,
                    judge_threshold=judge_threshold,
                )
                title = f"""Fitting Results for:
                {row['cell_name']}
                {row['device']} - {row['measurement']}
                setpoint={row['setpoint']:.2f}V
                , dev={fit_dev:.3f}, fit {'ok' if fitting_success else 'fail'}"""
                dut_df.at[idx, "fig"] = plot_fit_results(
                    wl,
                    original_spectra,
                    fitted_spectra,
                    fit_params,
                    main_title=title,
                    fit_method=fit_method,
                )
                dut_df.at[idx, "fit_dev"] = fit_dev
                dut_df.at[idx, "fit_success"] = fitting_success
            except Exception as e:
                dut_df.at[idx, "fit_success"] = f"error:{str(e)}"
                raise e
    # generate the output
    dut_df["signal_diff_loss"] = dut_df.fit_params.apply(
        _calculate_mean_param,
        param_name="d_loss",
        wavelength_range_nm=wavelength_range_nm,
    )
    # Convert dut_df to dict with selected columns and convert arrays to lists
    output_df = _convert_to_output_df(dut_df)
    output_df = filter_and_regression(output_df, setpoint_voltage=setpoint_voltage)
    output_dict = {col: output_df[col].tolist() for col in output_df.columns}

    supplementary_figs = (
        dut_df.dropna(subset=["fig"])
        .set_index(dut_df["cell_name"] + dut_df["setpoint"].astype(str))["fig"]
        .to_dict()
    )
    supplementary_plots = matplotlib_fig_dict_to_png_dict(supplementary_figs)

    summary_fig = make_summary_plot(output_df, show_linear_fit=show_linear_fit)
    summary_plot = matplotlib_fig_to_png(summary_fig)
    fom_field_dependent_loss = output_df.slope_fdl.mean()
    output_dict["fom_field_dependent_loss"] = fom_field_dependent_loss
    output_dict = ensure_json_serializable(output_dict)
    return AnalysisFunctionOutput(
        device_group_id=device_group_id,
        output={
            **output_dict,
        },
        meta={
            "run_id": run_id,
            **die_meta(die),
            "device_subset": device_subset,
            "wavelength_range_nm": wavelength_range_nm,
            "fit_method": fit_method,
            "judge_threshold": judge_threshold,
            "measurement_ids": measurement_ids,
        },
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
    )


# %%  The utiliti functions
def die_meta(die: models.Die):
    return {
        "wafer_name": die.wafer.name,
        "die_x": die.x,
        "die_y": die.y,
    }


def stack_ds(ds: xr.Dataset) -> xr.Dataset:
    """
    Stack the datasets together.
    """
    ds_ = ds.stack(ports=("input", "output"))
    ds_ = ds_.dropna(dim="ports")
    return ds_


def sort_ds(ds: xr.Dataset) -> xr.Dataset:
    """
    Enforce port symmetry by ensuring all input-output pairs are ordered (input ≤ output).
    """
    ds = stack_ds(ds)
    ports_to_keep = []
    ports_to_flip = []
    # Separate ports into those to keep and those to flip
    for port in ds.ports.values:
        input_port, output_port = port
        if input_port <= output_port:
            ports_to_keep.append(port)
        else:
            ports_to_flip.append(port)

    # Select the ports to keep
    ds_keep = ds.sel(ports=ports_to_keep)

    # Select and flip the ports that need flipping
    ds_flip = ds.sel(ports=ports_to_flip)
    flipped_ports = [tuple(port[::-1]) for port in ds_flip.ports.values]

    # Create new dataset with flipped ports
    if len(flipped_ports) > 0:
        multi_index = pd.MultiIndex.from_tuples(
            flipped_ports, names=["input", "output"]
        )
        ds_flipped = ds_flip.drop_vars(["ports", "input", "output"])
        ds_flipped = ds_flipped.assign_coords(ports=("ports", multi_index))

        # Combine kept and flipped ports
        final_ds = xr.concat([ds_keep, ds_flipped], dim="ports")
    else:
        final_ds = ds_keep
    final_ds = final_ds.unstack("ports")
    ds_sorted = final_ds.sortby("input").sortby("output")

    return ds_sorted


def get_test_df(
    device_group,
    device_subset=None,
    run_id=None,
    die_id=None,
    drop=False,
    saturated_power=None,
):
    """
    Get the test dataframe for the device group.
    """
    # Initialize an empty DataFrame
    df = pd.DataFrame(
        columns=["device", "cell_name", "measurement", "valid_measurement"]
    )
    df["device"] = device_group.devices
    df["cell_name"] = [device.cell.name for device in device_group.devices]
    # if device_subset is not provided, use all the devices
    if device_subset is None:
        device_subset = [device.cell.name for device in device_group.devices]
    df = df[df["cell_name"].isin(device_subset)]
    df[["dataset", "ps_length"]] = None
    # Iterate over the rows to populate the rest of the columns
    for idx, row in df.iterrows():
        # Query device based on the cell name
        device = row["device"]
        # Query measurement for the device and other parameters
        m = (
            measurement_query(
                device_id=device.id,
                run_id=run_id,
                die_id=die_id,
                measurement_type="Spectrum IV",
            )
            .order_by(models.Measurement.timestamp.desc())
            .first()
        )

        # Set measurement and 'valid_measurement' status
        df.loc[idx, "measurement"] = m
        df.loc[idx, "valid_measurement"] = m is not None and m.is_bad is False
        try:
            analysis_keys = eval(device.cell.meta["analysis_keys"])
            df.loc[idx, "ps_length"] = (
                analysis_keys["phase_shifter_length_um"]
                * analysis_keys["number_of_phase_shifters"]
            )
        except Exception:
            print(f"No analysis keys for {row['cell_name']}")
        ds = measurement_to_dataset(
            m,
            stack_columns=("optical_out", "optical_in", "setpoint_num", "wavelength_m"),
            wavelength_nm=True,
        )
        # drop all the other data variables except the optical power
        ds = ds.drop_vars(ds.data_vars.keys() - ["optical_power_dBm"])
        # check if the optical power is saturated
        if saturated_power is None:
            if np.isinf(ds.optical_power_dBm).any():
                raise ValueError(f"Inf in the optical power for {row['cell_name']}")
        else:
            ds.optical_power_dBm = np.minimum(ds.optical_power_dBm, saturated_power)
        ds = ds.rename({"setpoint_num": "setpoint"})
        ds = sort_ds(ds)
        # Reindex the coordinates (this forces the new order)
        desired_order = ["input", "output", "wavelength_nm", "setpoint"]
        ds = ds.transpose(*desired_order)
        df.at[idx, "dataset"] = sort_ds(ds)
    # Drop the entire ps_length column if any None in the column
    if df["ps_length"].isnull().any():
        df = df.drop(columns=["ps_length"])
    # Drop bad measurements and reset the index
    if drop:
        df = df[df["valid_measurement"]].reset_index(drop=True)
    return df


# %% data processing
def find_polarity(dut_ds: xr.Dataset):
    """
    find the polarity based on the similarity of different io
    if input 0 output 1 is similar to input 1 output 0, then io_polarity is 1
    """
    inputs = dut_ds.input.values
    outputs = dut_ds.output.values
    power_01 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[1]).values
    power_10 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[0]).values
    power_00 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[0]).values
    power_11 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[1]).values
    # Calculate the variance (oscillation) of different port combinations
    var_01_10 = np.var(power_01) * np.var(power_10)
    var_00_11 = np.var(power_00) * np.var(power_11)
    # Determine polarity based on which combination has larger oscillation
    if var_01_10 > var_00_11:
        io_polarity = 1  # power_01 and power_10 has larger oscillation
    else:
        io_polarity = -1  # power_00 and power_11 has larger oscillation

    return io_polarity


def find_wavelength_shift(dut_ds: xr.Dataset, io_polarity=None):
    """
    Find the relative wavelength shift between different input ports.
    """
    inputs = dut_ds.input.values
    outputs = dut_ds.output.values
    setpoint = dut_ds.setpoint.values
    if dut_ds.setpoint.size > 1:
        dut_ds = dut_ds.sel(setpoint=setpoint[0])
    if io_polarity is None:
        io_polarity = find_polarity(dut_ds)
    if io_polarity == 1:
        power_x1 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[1])
        power_x2 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[0])
    else:
        power_x1 = dut_ds.optical_power_dBm.sel(input=inputs[0], output=outputs[0])
        power_x2 = dut_ds.optical_power_dBm.sel(input=inputs[1], output=outputs[1])
    wavelength_nm = dut_ds.wavelength_nm
    interp_power_x2 = interp1d(
        wavelength_nm, power_x2, kind="linear", fill_value="extrapolate"
    )

    def _spectral_difference(shift):
        shifted_wavelength = wavelength_nm + shift
        shifted_power_x2 = interp_power_x2(shifted_wavelength)
        difference = np.sum(
            (power_x1 - shifted_power_x2) ** 2
        )  # Sum of squared differences
        return difference

    result = minimize(_spectral_difference, x0=0, bounds=[(-1, 1)])
    wavelength_shift = result.x[0]
    return wavelength_shift


def find_FSR(dut_ds: xr.Dataset):
    """
    Find the FSR of the dataset by averaging correlations across all dimensions.
    Uses xarray's apply method for efficient computation.
    """
    wavelength_nm = dut_ds.wavelength_nm.values
    wavelength_step = wavelength_nm[1] - wavelength_nm[0]

    # Define a function to compute correlation for a single power curve
    def _compute_correlation(power_data):
        correlation = np.correlate(power_data, power_data, mode="full")
        return correlation[len(correlation) // 2 :]  # return positive lags only

    # Apply the correlation function across all dimensions
    correlations = xr.apply_ufunc(
        _compute_correlation,
        dut_ds.optical_power_dBm,
        input_core_dims=[["wavelength_nm"]],
        output_core_dims=[["lag"]],
        vectorize=True,
        dask="parallelized",
        output_dtypes=[float],
    )
    # Average correlations across all dimensions except wavelength_nm
    avg_correlation = correlations.median(
        dim=[dim for dim in correlations.dims if dim != "lag"]
    )
    # Find the first peak after the zero lag
    peaks, _ = find_peaks_scipy(avg_correlation[1:].values, height=0)
    if len(peaks) == 0:
        raise ValueError("No peaks found in the correlation function")
    # Get the wavelength difference corresponding to the first peak
    peak_index = peaks[0] + 1  # Add 1 because we skipped the zero lag
    FSR = peak_index * wavelength_step
    return FSR


# shift the wavelength of the dataset for the second input port to match the first
def shift_ds(ds: xr.Dataset):
    shifted_ds = ds.copy(deep=True)
    shift_input = ds.input.values[-1]
    for setpoint in ds.setpoint.values:
        # Get wavelength shift for this setpoint
        shift_val = find_wavelength_shift(ds.sel(setpoint=setpoint))
        # Select the data (ensure all dimensions are present)
        data = shifted_ds.optical_power_dBm.sel(input=shift_input, setpoint=setpoint)
        # Calculate shifted wavelengths
        shifted_wavelength = data.wavelength_nm + shift_val
        # Interpolate - preserve all original dimensions
        shifted_data = data.interp(
            wavelength_nm=shifted_wavelength,
            method="cubic",
            kwargs={"fill_value": None},  # Optional: handle out-of-bounds
        )
        # Ensure exact dimension order match
        shifted_data = shifted_data.transpose(*data.dims)
        # Direct assignment with numpy arrays to avoid coordinate issues
        shifted_ds.optical_power_dBm.loc[
            {"input": shift_input, "setpoint": setpoint}
        ] = shifted_data.values
    return shifted_ds


def smoothen_ds(ds: xr.Dataset, smooth_window_nm=0.5) -> xr.Dataset:
    wavelength_nm = ds.wavelength_nm.values
    wavelength_range_nm = wavelength_nm[-1] - wavelength_nm[0]
    window_length = int(smooth_window_nm / wavelength_range_nm * len(wavelength_nm))
    ds_smooth = ds.copy(deep=True)
    for input in ds_smooth.input.values:
        for output in ds_smooth.output.values:
            data = ds_smooth.sel(
                input=input, output=output
            ).optical_power_dBm.to_numpy()
            smoothed_data = gaussian_filter(data, sigma=window_length)
            ds_smooth.optical_power_dBm.loc[dict(input=input, output=output)] = (
                smoothed_data
            )
    return ds_smooth


def extract_envelope(ds: xr.Dataset, envelope_window_nm=1) -> xr.Dataset:
    wavelength_nm = ds.wavelength_nm.values
    wavelength_range_nm = wavelength_nm[-1] - wavelength_nm[0]
    window_length = int(envelope_window_nm / wavelength_range_nm * len(wavelength_nm))
    ds_new = ds.copy(deep=True)
    for input in ds_new.input.values:
        for output in ds_new.output.values:
            data = ds_new.sel(input=input, output=output).optical_power_dBm.to_numpy()
            envelope = maximum_filter1d(data, size=window_length)
            ds_new.optical_power_dBm.loc[dict(input=input, output=output)] = envelope
    # smoothen the envelope
    ds_new = smoothen_ds(ds_new, smooth_window_nm=envelope_window_nm)
    return ds_new


# normalize the dataset on the optical_power_dBm
def normalize_ds(ds: xr.Dataset, envelope_window_nm=1) -> xr.Dataset:
    """
    Normalize the dataset on the optical_power_dBm
    """
    envelope_ds = extract_envelope(ds, envelope_window_nm=envelope_window_nm)
    ds_normalized = ds - envelope_ds
    return ds_normalized


def gen_S_from_ds(ds, io_polarity=1, wl_range=[1520, 1580], *Args, **Kwargs):
    optical_in = [0, 1]
    optical_out = optical_in[::io_polarity]  # io polarity is 1 or -1
    filtered_ds = ds.sel(wavelength_nm=slice(wl_range[0], wl_range[1]))
    wl = filtered_ds.wavelength_nm.values
    S_shape = (len(filtered_ds.wavelength_nm), 2, 2)
    S = np.zeros(S_shape)
    for o_in, o_out in product([0, 1], [0, 1]):
        input = filtered_ds.input.values[optical_in[o_in]]
        output = filtered_ds.output.values[optical_out[o_out]]
        S[:, o_in, o_out] = filtered_ds.sel(
            input=input, output=output
        ).optical_power_dBm.values
    return wl, S


# %% The fitting functions
# physics functions
def DC_coupler(cos_theta):
    sin_theta = np.sqrt(1 - cos_theta**2)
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
    t1 = 10 ** (c_loss / 20 + d_loss / 40) * np.exp(
        1j * d_phi
    )  # arm 1 loss + grating coupler loss
    t2 = 10 ** (c_loss / 20 - d_loss / 40)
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
    S = np.abs(s) ** 2
    # add the GC coupler loss
    S[:, 0, 1] = S[:, 0, 1] * 10 ** (gc01 / 10)
    S[:, 1, 0] = S[:, 1, 0] * 10 ** (gc10 / 10)
    # gc11=gc10+gc01 should be there, but just in case GC is instable
    S[:, 1, 1] = S[:, 1, 1] * 10 ** ((gc10 + gc01) / 10)  # gc11=gc10+gc01
    return S


def MZI_spectra_dB(cos_theta, c_loss, d_loss, d_phi, gc01=0, gc10=0):
    return 10 * np.log10(MZI_spectra(cos_theta, c_loss, d_loss, d_phi, gc01, gc10))


# function for fitting


def flatten_params(params):
    """Convert a dictionary of parameters into a flat array."""
    flat_params = []
    n_pars = {}
    for key in ["cos_theta", "c_loss", "d_loss", "d_phi", "gc01", "gc10"]:
        if key in params:
            flat_params.extend(
                params[key]
                if isinstance(params[key], (list, np.ndarray))
                else [params[key]]
            )
            n_pars[key] = len(params[key])
    return (np.array(flat_params), n_pars)


def reconstruct_params(flat_params, n_pars):
    """Reconstruct the dictionary of parameters from a flat array."""
    params = {}
    idx = 0
    for key in ["cos_theta", "c_loss", "d_loss", "d_phi", "gc01", "gc10"]:
        params[key] = flat_params[idx : idx + n_pars[key]]
        idx += n_pars[key]
    return params


def fit_spectra_to_poly(
    wl,
    spectra_dB,
    params,
    fit_method="log",
    regularization_weight=0.0,
    cross_port_weight=0.5,
    *Args,
    **Kwargs,
):
    def model(flat_params, wl, n_pars):
        params = reconstruct_params(flat_params, n_pars)
        for key in params.keys():
            params[key] = np.polyval(params[key][::-1], wl)
        if fit_method == "linear":
            spectra_pred = MZI_spectra(**params)
        elif fit_method == "log":
            spectra_pred = MZI_spectra_dB(**params)
        return spectra_pred

    def residuals(flat_params, wl, spectra, n_pars):
        spectra_pred = model(flat_params, wl, n_pars)
        diff = spectra_pred - spectra
        # apply the cross port weight
        diff[:, 0, 1] = diff[:, 0, 1] * cross_port_weight * 2
        diff[:, 1, 0] = diff[:, 1, 0] * cross_port_weight * 2
        diff[:, 0, 0] = diff[:, 0, 0] * (1 - cross_port_weight) * 2
        diff[:, 1, 1] = diff[:, 1, 1] * (1 - cross_port_weight) * 2
        # Regularization term: penalize deviation from initial guess
        regularization = regularization_weight * np.sum(
            (flat_params - flat_params_init) ** 2
        )
        return np.concatenate([diff.flatten(), [regularization]])

    flat_params_init, n_pars = flatten_params(params)
    # set the bounds for the parameters, especially cos_theta and gc
    bounds = (
        [-1.0, -70, -50, -2 * np.pi, -np.inf] + [-3.0] * (len(flat_params_init) - 5),
        [1.0, 10, 50, 2 * np.pi, np.inf] + [3.0] * (len(flat_params_init) - 5),
    )
    if fit_method == "linear":
        spectra = 10 ** (spectra_dB / 10)
        result = least_squares(
            residuals, flat_params_init, args=(wl, spectra, n_pars), bounds=bounds
        )  # , xtol=1e-10, ftol=1e-10, gtol=1e-10)
    elif fit_method == "log":
        result = least_squares(
            residuals, flat_params_init, args=(wl, spectra_dB, n_pars), bounds=bounds
        )  # , xtol=1e-10, ftol=1e-10, gtol=1e-10)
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


# %% function for spectrum processing


def _verify_lookahead(x, lookahead_x):
    """
    Utility function to obtain the number of points in an interval by allowing the user to
        specify the length of the interval (lookahead_x) in units of the initial array (x)
    """
    lookahead_pts = int(float(lookahead_x) / (abs(x[-1] - x[0]) / (len(x))))
    if lookahead_pts < 2:
        lookahead_pts = 2
        Warning(
            "Lookahead points for peakfind window must be at least 2. Setting lookahead_pts to 2."
        )
    return lookahead_pts


def _find_peaks(wl_nm, spectra_dB, window_size_nm=0.05, std_factor=None):
    lookahead_pts = _verify_lookahead(wl_nm, window_size_nm)
    idx_p = {}
    # generate the std_factor from spectrum variance if not provided
    if std_factor is None:
        std_factor = np.std(spectra_dB) / np.abs(np.mean(spectra_dB)) / 10
    for i, j in product(range(2), range(2)):
        power_dB = spectra_dB[:, i, j]
        idx_p[(i, j)] = peak_detect(power_dB, "min", lookahead_pts, std_factor)
    return idx_p


def segment_spectra_by_peaks(
    wl_nm, spectra_dB, window_size_nm=0.05, std_factor=None, *Args, **Kwargs
):
    idx_p = _find_peaks(wl_nm, spectra_dB, window_size_nm, std_factor)
    segments = []
    # Segment the spectra_dB[:, i, j] based on the peaks of s01, crossport
    idx_p01 = idx_p[(0, 0)][1:-1]  # exclude the first and last peaks
    # Only include segments between peaks (exclude the first and last segments)
    for i in range(len(idx_p01) - 1):
        segments += [
            {
                "wl_nm": wl_nm[idx_p01[i] : idx_p01[i + 1]],
                "spectra_dB": spectra_dB[idx_p01[i] : idx_p01[i + 1], :, :],
            }
        ]
    return segments


def fit_spectra_by_segments(
    segmented_spectra,
    fit_method="log",
    continuity=0.03,
    cross_port_weight=0.95,
    *Args,
    **Kwargs,
):
    segments = copy.deepcopy(segmented_spectra)
    # fit for the first segment
    segment = segments[0]
    wl_seg, spec_seg = segment["wl_nm"], segment["spectra_dB"]
    smax, smin = np.zeros((2, 2)), np.zeros((2, 2))
    for i, j in product(range(2), range(2)):
        smax[i, j] = np.max(spec_seg[:, i, j])
        smin[i, j] = np.min(spec_seg[:, i, j])
    # wave hand and get some initial guesses
    gc01_ = 0
    gc10_ = 0
    c_loss_ = smax[0, 0]
    # wl=wl[0] d_phi= 0
    d_phi1_ = 2 * np.pi / (wl_seg[-1] - wl_seg[0])
    d_phi0_ = (0 - d_phi1_ * wl_seg[0]) % (2 * np.pi)
    params_init = {
        "cos_theta": [0.5],
        "c_loss": [c_loss_],
        "d_loss": [1],
        "d_phi": [d_phi0_, d_phi1_],
        "gc01": [gc01_],
        "gc10": [gc10_],
    }
    # print(f"Initial guess: {params_init}")
    segments[0]["fit_param"] = fit_spectra_to_poly(
        wl=wl_seg,
        spectra_dB=spec_seg,
        params=params_init,
        fit_method=fit_method,
        regularization_weight=continuity,
        cross_port_weight=cross_port_weight,
    )
    # use the fitted parameters to fit the rest of the segments
    for i in range(1, len(segments)):
        segment = segments[i]
        wl_seg, spec_seg = segment["wl_nm"], segment["spectra_dB"]
        segments[i]["fit_param"] = fit_spectra_to_poly(
            wl=wl_seg,
            spectra_dB=spec_seg,
            params=segments[i - 1]["fit_param"],
            regularization_weight=continuity,
            cross_port_weight=cross_port_weight,
            fit_method=fit_method,
        )
    for i in range(len(segments)):
        segments[i]["fit_spectra"] = gen_fit_spectra(
            segments[i]["wl_nm"], segments[i]["fit_param"]
        )
    return segments


def connect_fitted_segments(segments):
    # return wl, original spectra, fitted spectra
    wl = np.concatenate([segments[i]["wl_nm"] for i in range(len(segments))], axis=0)
    original_spectra = np.concatenate(
        [segments[i]["spectra_dB"] for i in range(len(segments))], axis=0
    )
    fitted_spectra = np.concatenate(
        [segments[i]["fit_spectra"] for i in range(len(segments))], axis=0
    )
    wl_s = np.array(
        [
            segments[i]["wl_nm"][0] / 2 + segments[i]["wl_nm"][-1] / 2
            for i in range(len(segments))
        ]
    )
    fit_params = {}
    for key in segments[0]["fit_param"].keys():
        fit_params[key] = np.array(
            [segments[i]["fit_param"][key][0] for i in range(len(segments))]
        )
    fit_params["wl_s"] = wl_s
    fit_params["cross_fraction"] = 1 - np.abs(fit_params["cos_theta"]) ** 2
    original_spectra = 10 ** (original_spectra / 10)
    return wl, original_spectra, fitted_spectra, fit_params


# %% post processing
# judging the fitting quality at interested range
def judge_fit(
    wl,
    fitted_spectra,
    original_spectra,
    judge_threshold=0.05,
    judge_wl_range=[SIGNAL_WAVELENGTH_NM - 5, SIGNAL_WAVELENGTH_NM + 5],
    *Args,
    **Kwargs,
):
    mask = (wl > judge_wl_range[0]) & (wl < judge_wl_range[1])
    fitted_spectra = fitted_spectra[mask]
    original_spectra = original_spectra[mask]
    original_dev = np.std(original_spectra, axis=0)
    dev = np.abs(fitted_spectra - original_spectra) ** 2 / original_dev**2
    mean_dev = float(np.mean(dev))
    print(f"Mean deviation: {mean_dev}")
    return bool(mean_dev < judge_threshold), mean_dev


def _calculate_mean_param(
    fit_params,
    param_name="d_loss",
    wavelength_range_nm=[SIGNAL_WAVELENGTH_NM - 5, SIGNAL_WAVELENGTH_NM + 5],
):
    if fit_params is None:
        return None
    wl_s = fit_params["wl_s"]
    param = fit_params[param_name]
    mask = (wl_s >= wavelength_range_nm[0]) & (wl_s <= wavelength_range_nm[1])
    return np.mean(param[mask])


def _convert_to_output_df(dut_df):
    columns_to_keep = [
        "cell_name",
        "measurement",
        "setpoint",
        "fit_success",
        "fit_dev",
        "signal_diff_loss",
    ]
    if "ps_length" in dut_df.columns:
        columns_to_keep.append("ps_length")
    output_df = pd.DataFrame(columns=columns_to_keep)
    agg_dict = {
        "measurement": lambda x: np.unique([m.id for m in x]).tolist()[0],
        "setpoint": list,
        "fit_success": list,
        "fit_dev": list,
        "signal_diff_loss": list,
    }
    if "ps_length" in dut_df.columns:
        agg_dict["ps_length"] = list
    output_df = dut_df.groupby("cell_name", as_index=False).agg(agg_dict)
    return output_df


def filter_and_regression(
    df: pd.DataFrame, setpoint_voltage: list[float] = [0, 40, 15, 0, -40, -15, 0]
):
    df["voltage_V"] = df.apply(lambda row: setpoint_voltage, axis=1)

    def _filter_data(row):
        # Get indices where fit was successful
        success_idx = [
            i for i, success in enumerate(row["fit_success"]) if success is True
        ]
        # Filter setpoint and loss using these indices
        filtered_setpoint = [row["setpoint"][i] for i in success_idx]
        filtered_voltage_V = [row["voltage_V"][i] for i in success_idx]
        filtered_loss = [row["signal_diff_loss"][i] for i in success_idx]
        return pd.Series(
            [filtered_setpoint, filtered_voltage_V, filtered_loss],
            index=["filtered_setpoint", "filtered_voltage_V", "filtered_loss"],
        )

    # Apply filtering
    filtered_data = df.apply(_filter_data, axis=1)
    df = pd.concat([df, filtered_data], axis=1)

    # normalize the loss by the mean
    def _normalize_by_mean(row):
        if len(row["filtered_loss"]) > 0:
            loss_array = np.array(row["filtered_loss"])
            mean_loss = np.mean(loss_array)
            normalized = loss_array / mean_loss
            return pd.Series(
                [normalized, mean_loss], index=["normalized_loss", "mean_loss"]
            )
        return pd.Series([[], np.nan], index=["normalized_loss", "mean_loss"])

    def _normalize_by_ps_length(row, offset):
        """
        Normalizes the loss using the fitted offset and slope.
        """
        loss_array = np.array(row["filtered_loss"])
        ps_length = row["ps_length"][0]
        normalized = (loss_array - offset) / ps_length * 1000  # convert mm to m
        mean_loss = np.mean(loss_array)

        return pd.Series(
            [normalized, mean_loss], index=["normalized_loss", "mean_loss"]
        )

    if "ps_length" in df.columns:
        # Aggregate all loss values and corresponding ps_length values
        all_losses = np.concatenate(df["filtered_loss"].values)
        all_ps_lengths = np.concatenate(
            [
                np.full_like(losses, row["ps_length"][0])
                for losses, row in zip(df["filtered_loss"], df.to_dict("records"))
            ]
        )
        # Reshape for sklearn
        X = all_ps_lengths.reshape(-1, 1)
        y = all_losses
        # Fit linear regression
        model = LinearRegression(fit_intercept=True)
        model.fit(X, y)
        offset = model.intercept_
        df["loss_offset"] = offset
        normalized_data = df.apply(
            lambda row: _normalize_by_ps_length(row, offset), axis=1
        )
        df["normalize_unit"] = "dB/m"
    else:
        normalized_data = df.apply(_normalize_by_mean, axis=1)
        df["normalize_unit"] = "a.u."
        df["loss_offset"] = 0
    df = pd.concat([df, normalized_data], axis=1)
    # perform the linear regression
    results = []
    for _, row in df.iterrows():
        if len(row["normalized_loss"]) > 1:  # Need at least 2 points for regression
            X = np.array(row["filtered_voltage_V"]).reshape(-1, 1)
            y = np.array(row["normalized_loss"])
            # Perform linear regression
            model = LinearRegression()
            model.fit(X, y)
            # Store results
            results.append(
                {
                    "cell_name": row["cell_name"],
                    "slope_fdl": model.coef_[0],
                    "intercept_fdl": model.intercept_,
                    "num_points": len(X),
                }
            )
        else:
            results.append(
                {
                    "cell_name": row["cell_name"],
                    "slope_fdl": None,
                    "intercept_fdl": None,
                    "num_points": len(row["normalized_loss"]),
                }
            )
    # Convert results to DataFrame
    results_df = pd.DataFrame(results)
    # Merge with original data if needed
    final_df = pd.merge(df, results_df, on="cell_name")
    final_df = final_df[
        [
            "cell_name",
            "measurement",
            "voltage_V",
            "fit_success",
            "fit_dev",
            "signal_diff_loss",
            "filtered_voltage_V",
            "filtered_loss",
            "normalized_loss",
            "loss_offset",
            "normalize_unit",
            "mean_loss",
            "slope_fdl",
            "intercept_fdl",
        ]
    ]
    final_df.normalized_loss = final_df.normalized_loss.apply(
        lambda x: x.tolist() if isinstance(x, np.ndarray) else x
    )
    return final_df


# %% The plotting functions
# for debugging
def plot_s(wl, S_meas, x_lims=None):
    import plotly.graph_objects as go

    fig = go.Figure()
    # Add traces for each S-parameter
    fig.add_trace(go.Scatter(x=wl, y=S_meas[:, 0, 0], name="S00", mode="lines"))
    fig.add_trace(go.Scatter(x=wl, y=S_meas[:, 0, 1], name="S01", mode="lines"))
    fig.add_trace(go.Scatter(x=wl, y=S_meas[:, 1, 0], name="S10", mode="lines"))
    fig.add_trace(go.Scatter(x=wl, y=S_meas[:, 1, 1], name="S11", mode="lines"))
    # Update layout
    fig.update_layout(
        width=800,
        height=600,
        xaxis_title="Wavelength (m)",
        yaxis_title="Optical power (dBm)",
        showlegend=True,
    )
    # Set x-axis limits if provided
    if x_lims:
        fig.update_xaxes(range=x_lims)
    return fig


def plot_ds(ds, setpoint=0, xlim=[1555, 1565]):
    import plotly.graph_objects as go

    fig = go.Figure()
    wl = ds.wavelength_nm.values
    if ds.setpoint.size > 1:
        ds_sel = ds.sel(setpoint=setpoint)
    else:
        ds_sel = ds
        setpoint = None
    for input in ds.input.values:
        for output in ds.output.values:
            fig.add_trace(
                go.Scatter(
                    x=wl,
                    y=ds_sel.optical_power_dBm.sel(input=input, output=output).values,
                    mode="lines",
                    name=f"Input {input} -> Output {output}, setpoint {setpoint}",
                )
            )
    fig.update_layout(
        title="Optical Power vs. Wavelength",
        xaxis_title="Wavelength (nm)",
        yaxis_title="Optical Power (dBm)",
        xaxis=dict(range=xlim),
        width=1000,
        height=600,
    )
    fig.show()
    return fig


# subplot for the fit results
def plot_fit_results(
    wl,
    original_spectra,
    fitted_spectra,
    fit_params,
    main_title="Fit Results",
    fit_method="log",
    *Args,
    **Kwargs,
):
    with plt.ioff():  # Disable interactive plotting
        fig, axes = plt.subplots(2, 2, figsize=(12, 10))
        # Add a big title for the entire figure
        fig.suptitle(
            main_title, fontsize=16, y=1.02
        )  # `y` adjusts the vertical position
        # 1st subplot: original vs fitted spectra
        ax = axes[0, 0]
        colors = ["#FF6F61", "#6B5B95", "#88B04B"]
        for i in range(original_spectra.shape[1]):
            for j in range(original_spectra.shape[2]):
                if fit_method == "linear":
                    ax.plot(
                        wl,
                        original_spectra[:, i, j],
                        label=f"Original $S_{{{i+1}{j+1}}}$",
                        linestyle="-",
                    )
                    ax.plot(
                        wl,
                        fitted_spectra[:, i, j],
                        label=f"Fitted  $S_{{{i+1}{j+1}}}$",
                        linestyle="--",
                    )
                elif fit_method == "log":
                    ax.plot(
                        wl,
                        10 * np.log10(original_spectra[:, i, j]),
                        label=f"Original $S_{{{i+1}{j+1}}}$",
                        linestyle="-",
                    )
                    ax.plot(
                        wl,
                        10 * np.log10(fitted_spectra[:, i, j]),
                        label=f"Fitted  $S_{{{i+1}{j+1}}}$",
                        linestyle="--",
                    )
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylabel("Spectra Value")
        ax.set_title("Original vs Fitted Spectra")
        ax.legend(fontsize="small", ncol=2)

        # 2nd subplot: c_loss vs. wl_s
        ax = axes[0, 1]
        ax.plot(fit_params["wl_s"], fit_params["c_loss"], "o-", color=colors[0])
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylabel("Common Loss (dB)")
        ax.set_title("Fit Params: Common Loss vs. wl")

        # 3rd subplot: d_loss vs. wl_s
        ax = axes[1, 0]
        ax.plot(fit_params["wl_s"], fit_params["d_loss"], "o-", color=colors[1])
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylabel("Diff Loss (dB)")
        ax.set_title("Fit Params: Diff Loss vs. wl")

        # 4th subplot: cross_fraction vs. wl_s
        ax = axes[1, 1]
        ax.plot(
            fit_params["wl_s"],
            (1 - np.abs(fit_params["cos_theta"]) ** 2) * 100,
            "o-",
            color=colors[2],
        )
        ax.set_xlabel("Wavelength (nm)")
        ax.set_ylabel("cross_fraction (%)")
        ax.set_title("Fit Params: cross_fraction vs. wl")

        plt.tight_layout()
        plt.close(fig)
        return fig


def make_summary_plot(output_df, show_linear_fit=False):
    fig, ax = plt.subplots(figsize=(10, 7))
    unit = output_df["normalize_unit"].unique()[0]
    for cell_name in output_df["cell_name"]:
        row = output_df[output_df["cell_name"] == cell_name].iloc[0]
        if row.slope_fdl is not None:
            data_setpoint = np.array(row.filtered_voltage_V)
            data_normalized_loss = np.array(row.normalized_loss)
            fit_slope = row.slope_fdl
            fit_intercept = row.intercept_fdl
            ax.plot(
                data_setpoint, data_normalized_loss, "o", label=cell_name
            )  # labeled
            if show_linear_fit:
                ax.plot(
                    data_setpoint,
                    fit_slope * data_setpoint + fit_intercept,
                    "--",
                    color=ax.lines[-1].get_color(),
                )
    ax.legend()
    ax.set_xlabel("Voltage (V)")
    ax.set_ylabel(f"Normalized Loss ({unit})")
    ax.set_title("Field Dependent Loss, normalized_loss vs. Voltage")
    plt.tight_layout()
    plt.close(fig)
    return fig
