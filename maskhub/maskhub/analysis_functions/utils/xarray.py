import xarray as xr
import pandas as pd
import numpy as np
from scipy.signal import find_peaks, savgol_filter
from scipy.fft import fft
from scipy.stats import distributions
from typing import Iterable


def dataframe_to_dataset(data: pd.DataFrame, stack_columns: Iterable[str]):
    index = pd.MultiIndex.from_frame(data[list(stack_columns)])
    dataset = xr.Dataset()
    for column in data.columns:
        if column not in stack_columns:
            dataset[column] = (
                xr.DataArray(
                    data=data[column].to_numpy(),
                    dims=["index"],
                    coords={"index": index},
                )
                .drop_duplicates("index")
                .unstack()
            )
    return dataset


pandas_to_xarray = dataframe_to_dataset


def autodeembed(raw: xr.DataArray, num_iterations: int = 100, db_units: bool = True):
    """Apply the Sinkhorn-Knopp algorithm to rescale the rows and cols of the data.

    See Also:
        https://d-nb.info/991912322/34
        http://notes.psiquantum.lan/wQ5fsM71QNm_XAqIXcwAeg

    Args:
        raw: Raw measurements to deembed along :code:`output` and :code:`input` dimensions
        num_iterations: Total number of iterations (row+column norm) to run the Sinkhorn-Knopp
        db_units: Whether dB units are specified for the autodeembedding.

    """

    if not (raw.input.size == raw.output.size and "output" in raw.dims):
        raise ValueError("Require raw data to have equal first two dimensions.")

    n = raw.input.size

    data_norm = 10 ** (raw / 10) if db_units else raw

    io_coupler_spectra = data_norm.sum("output").mean("input")
    data_norm = data_norm / io_coupler_spectra

    diag_1 = xr.ones_like(raw.isel(output=0))
    diag_2 = xr.ones_like(raw.isel(input=0))

    for _ in range(num_iterations):
        inp = data_norm.sum("input")
        data_norm /= inp
        diag_2 *= inp
        out = data_norm.sum("output")
        data_norm /= out
        diag_1 *= out

    dims = raw.dims
    dims = ["side", "port"] + list(dims)
    dims.remove("output")
    dims.remove("input")

    if "device" in dims:
        dims.remove("device")
        dims = [dims[0], "device"] + dims[1:]

    coords = {
        "side": ["left", "right"],
        "port": np.arange(n),
        **{dim: raw.coords[dim] for dim in dims if dim not in ("side", "port")},
    }

    deembed_losses = xr.DataArray(
        coords=coords, dims=dims, data=np.array([diag_1.data, diag_2.data])
    )

    return xr.merge(
        [
            raw.to_dataset(name="raw"),
            data_norm.to_dataset(name="processed"),
            io_coupler_spectra.to_dataset(name="io_coupler_spectra"),
            deembed_losses.to_dataset(name="deembed"),
        ]
    )


def polyfit(
    data: xr.DataArray,
    dim: str = None,
    degree: int = 1,
    center: float = 0,
    confidence_interval: float = 0.95,
):
    """Polynomial fit of data along dimension

    Note:
        Use :code:`xarray`'s polyfit (decorator around :code:`numpy`'s polyfit).
        This will collapse a dimension of the array (e.g. wavelength) and find
        polynomial coefficients representing the dimension in an approximate compact form.
        The goal is to provide all relevant statistics (not given by python by default!)
        and also preserve all other relevant dimensions in the tensor in :code:`data`.
        This is all made possible by this function.

        We want to estimate :math:`\widehat{\mathbf{y}} = f(\mathbf{x}; \mathbf{p}) \in \mathbb{R}^N`
        where :math:`\mathbf{x}` represents the dimension over which to polyfit.
        We want to compute :math:`D + 1` polynomial coefficients :math:`\mathbf{p} = (p_0, p_1, \ldots p_D)`
        that minimizes the differences (least square error) between the desired :math:`\mathbf{y}`
        and :math:`\widehat{\mathbf{y}}`.

        Along the way, we need to track certain statistics of the goodness of fit, which
        include the goodness of fit (:math:`R^2`) and the covariance in the coefficients
        :math:`\Sigma`, which can be used to compute the variance in the coeffients :math:`\sigma_d`
        (useful for loss) and the variance in the residuals :math:`\sigma_{y_i}`.

        The residuals of the polynomial fit :math:`\delta y_i` are needed
        to calculate the correlation coefficient :math:`R^2`, a normalized fit quantity. This is given
        by taking ratio of the variances:

        .. math::
            R^2 = \\frac{\\sum_{i = 1}^{N} \|\widehat{y}_i - y_i\|^2 }{\mathrm{Var}[\mathbf{y}]}

        Another output of the fit is a covariance matrix :math:`\Sigma \succcurlyeq 0` for the polyfit
        coefficients.

        .. math::
            \Sigma = \\begin{bmatrix}
                \Sigma_{11} & \dots  & \Sigma_{1D}\\\\
                \\vdots & \ddots & \\vdots\\\\
                \Sigma_{D1} & \dots  & \Sigma_{DD}
                \end{bmatrix}

        To get the final variances, we have

        .. math::
            \sigma_{y_i}^2 = \mathbf{p}^T \Sigma \mathbf{p} \\\\
            \sigma_{d}^2 = \Sigma_{dd}

        Finally, we report confidence intervals, which are based on the
        :math:`t`-distribution, which involves calculating the
        percent-point-function or PPF given the confidence interval:

        .. math::
            t(\\alpha, N) = \mathrm{PPF}_t(1 - \\frac{1 - \\alpha}{2}; N - D - 1)

        Getting the 95% confidence interval for a coefficient corresponds to
        :math:`\mathrm{CI}(95\%, \sigma_d, N) = \sigma_d t(0.95, N)`. This :math:`t`-factor
        is a proportionality factor that depends on the number
        of fit points :math:`N` and the confidence interval given by :math:`\\alpha`,
        representing the uncertainty given the fit. This uncertainty is
        especially relevant when fitting a small number of points (eg less than 10),
        or more explicitly when :math:`N - D - 1` (number of degrees of freedom in polyfit)
        is a small number.


    Args:
        data: Data for the polynomial fit.
        dim: Dimension along which to perform the polynomial fit.
        degree: Degree of the polynomial fit.
        center: Might want to have a center value for a more intuitive set of coefficients.

    Returns:
        Results of polynomial fit, in form of xarray dataset with following structure:
         - :code:`coeffs` (:math:`\mathbf{p}`),
         - :code:`r2` (:math:`R^2`),
         - :code:`coeff_sigma` (:math:`\sigma_d`),
         - :code:`sigma` (:math:`\sigma_{y_i}`),
         - :code:`cov` (:math:`\Sigma`),
         - :code:`coeff_conf_interval` (:math:`\sigma_{y_i}t(N, \\alpha)`),
         - :code:`conf_interval` (:math:`\sigma_{d}t(N, \\alpha)`).

    """
    dim = data.dims[0] if dim is None else dim
    data[dim] = data[dim] - center
    ignore_coeff_sigma = False
    try:
        dataset = data.polyfit(dim, degree, cov=True)
    except ValueError:
        dataset = data.polyfit(dim, degree, cov="unscaled")
        ignore_coeff_sigma = True

    coeffs = dataset.polyfit_coefficients
    cov = dataset.polyfit_covariance
    deg = np.arange(degree + 1)
    cov = cov.reindex({"cov_i": deg[::-1], "cov_j": deg[::-1]}).transpose(
        "cov_i", "cov_j", ...
    )
    mse = ((xr.polyval(data[dim], coeffs) - data) ** 2).mean(dim)
    vander = xr.DataArray(
        np.vander(data[dim], degree + 1),
        dims=[dim, "cov_i"],
        coords=[data[dim], deg[::-1]],
    )
    sigma = np.sqrt(xr.dot(vander, xr.polyval(data[dim], cov, "cov_j"), dims="cov_i"))
    dof = max(data[dim].size - degree - 1, 0)  # dof is the degrees of freedom
    tval = distributions.t.ppf(1.0 - (1 - confidence_interval) / 2.0, dof)
    coeff_sigma = (
        (np.sqrt(np.array([cov[i, i] for i in range(cov.shape[0])])) + coeffs * 0)
        if not ignore_coeff_sigma
        else coeffs * 0
    )
    data[dim] = data[dim] + center
    variation = (data - data.mean(dim)) ** 2
    r2 = 1 - mse / variation.mean(dim)
    return xr.Dataset(
        {
            "coeffs": coeffs,
            "r2": r2,
            "mse": mse,
            "rmse": np.sqrt(mse),
            "coeff_sigma": coeff_sigma,
            "sigma": sigma,
            "cov": cov,
            "coeff_conf_interval": coeff_sigma * tval,
            "conf_interval": sigma * tval,
        }
    )


def smoothen(
    dataarray: xr.DataArray,
    smooth_window: float = 0,
    polyfit_degree: int = 0,
    peak_removal_window: bool | float = False,
    interpolate_na: bool = False,
    use_axis_units: bool = True,
    dim: str = "wavelength_nm",
):
    """Smoothen the data.

    Note:
        There are several different options to choose from for smoothen:

        1. Savitzky-Golay (``savgol``) smoothing (``polyfit_degree > 0, smooth_window > 0``).
        2. Polyfit smoothing (``polyfit_degree > 0``, fit polynomial to the entire window).
        3. Rolling window smoothing (``smooth_window>0``).

        The units for the windows are determined by the ``use_axis_units``, but the ``polyfit_degree``
        will always be in terms of the index.


    Args:
        dataarray: The data to be smoothened.
        smooth_window: Smooth window (rolling if polyfit iz zero, else use Savitzky-Golay). Defaults to 0.
        polyfit_degree: Polyfit degree for polyfit-based smoothening function if nonzero. Defaults to 0.
        savgol_window: Use scipy :code:`savgol_filter` and :code:`polyfit_degree` to smooth the array along a
          dimension if >0 (some fraction of the total wavelength range if <= 1, else specify window size).
          Defaults to 0.
        envelope_shift_max: Shift based on the max envelope (useful for loss). Defaults to False.
        interpolate_na: Interpolate na values after the smoothing. Defaults to False.
        use_axis_units: Use the axis units to define the window for the smoothing. Defaults to True.
        dim: Dimension to smoothen the dataarray (e.g. :code:`['time', 'voltage']`). Defaults to 'wavelength_nm'.

    Returns:
        Smoothened data.
    """
    points_per_unit = dataarray[dim].size / np.ptp(dataarray[dim].data)
    smooth_window = (
        int(points_per_unit * smooth_window) if use_axis_units else smooth_window
    )
    if (smooth_window > 0) and polyfit_degree > 0:
        dataarray_smooth = (
            savgol_filter(
                dataarray,
                smooth_window,
                polyorder=polyfit_degree,
                axis=dataarray.get_axis_num(dim),
            )
            + dataarray * 0
        )  # hack to fill in the dimensions of dataarray
    elif polyfit_degree > 0:
        dataarray_coeffs = polyfit(dataarray, dim=dim, degree=polyfit_degree)["coeffs"]
        dataarray_smooth = xr.polyval(dataarray[dim], dataarray_coeffs).transpose(
            ..., dim
        )
    else:
        dataarray_smooth = (
            dataarray.rolling({dim: smooth_window}, center=True).mean()
            if smooth_window > 0
            else dataarray
        )
    if peak_removal_window:
        dataarray_smooth = nd_remove_peaks(dataarray_smooth, peak_removal_window)
    dataarray_smooth = (
        dataarray_smooth.interpolate_na(
            dim=dim, method="linear", fill_value="extrapolate"
        )
        if interpolate_na
        else dataarray_smooth
    )
    return dataarray_smooth


def db_to_linear(db: xr.DataArray):
    """Convert dB measurements to linear.

    We simply apply the formula :math:`x = 10^{\\mathrm{dB / 10}}`.

    Args:
        db: dB measurement to be converted to linear

    Returns:
        dB to linear unit conversion result.

    """
    return 10 ** (db / 10)


def linear_to_db(x: xr.DataArray, noise_floor: float = -np.inf):
    """Convert linear measurements to dB given a noise floor.

    We simply apply the formula :math:`\\mathrm{dB} = 10\\log_{10}x`

    Args:
        x: linear measurement to be converted to dB

    Returns:
        Linear to dB unit conversion result.

    """
    return np.maximum(
        10 * np.log10(x + np.nextafter(0, 1)), noise_floor
    )  # avoid divide by zero error


def total_power(
    dataarray: xr.DataArray,
    noise_floor_dbm: float = -70.0,
    input_port: int = None,
    output_port: int = None,
) -> xr.DataArray:
    """Total power function for MaskHub

    Note:
        Another light analysis which gets the total power output by the component given the input.

    Args:
        dataarray: The dataarray for optical_power_dBm in maskhub.
        noise_floor_dbm: The noise floor for measurements.
        input_port: Filter on the input port(s) to average over, otherwise average over all.
        output_port: Filter on the output port(s) to sum over, otherwise sum over all.

    Returns:
        The total power at each of the wavelengths if provided.
    """
    dataarray = (
        dataarray.sel(output=output_port) if output_port is not None else dataarray
    )
    dataarray = dataarray.sel(input=input_port) if input_port is not None else dataarray
    data_linear = (
        db_to_linear(dataarray).sum("output")
        if output_port is None
        else db_to_linear(dataarray)
    )
    data_linear = (
        data_linear.mean("input") if input_port is None else data_linear.squeeze()
    )
    data_total_db = linear_to_db(data_linear)
    return np.maximum(data_total_db, noise_floor_dbm).rename("Power (dBm)")


def peak_envelope(
    data: xr.DataArray, distance: int = 0, upper: bool = True, clip_factor: int = 10
):
    """Determine the envelope of the data (upper or lower specified) by interpolating between the peaks.

    Note:
        Assumes the data is normalized, i.e. maxes out at 1, for the lower envelope.

    Args:
        data: Data with peaks over which to compute the peak envelope
        distance: Distance between peaks in wavelength units, autofilled if distance is 0.
        upper: Whether to extract the upper envelope (otherwise lower envelope)
        clip_factor: clip factor to remove spurious peaks from beginning and end of signal. Defaults to 10.

    Return:
        Upper or lower interpolated peaks
    """
    if upper:
        return nd_find_peaks(data, distance, clip_factor=clip_factor)
    else:
        return 1 - nd_find_peaks(1 - data, distance, height=0, clip_factor=clip_factor)


def get_peak_distance_estimate(data: xr.DataArray):
    return data.shape[-1] / np.mean(
        (np.argmax(np.abs(fft(data.data))[..., 2:-2], axis=-1) + 2)
    )


def nd_remove_peaks(
    data: xr.DataArray,
    width: float = 20,
    dim: str = "wavelength_nm",
):
    """N-D peak finding function for the data, assuming FINAL dimension is the wavelength/time dimension.

    Notes:
        Helper function for peak filtering.

    Args:
        data: Data used to calculate the extinction based on peak-finding.
        distance: Distance threshold between peaks used by scipy's find_peaks. Defaults to 0.
        height: Minimum height of a peak. Defaults to 0.
        clip_factor: clip factor to remove spurious peaks from beginning and end of signal. Defaults to 10.

    """
    if data.ndim == 1:
        peaks, _ = find_peaks(-data, prominence=1)
        transformed_data = data.copy()
        min_wl = data[dim].min()
        max_wl = data[dim].max()
        for peak_index in peaks:
            wl = data[dim][peak_index]
            transformed_data.loc[
                max(min_wl + 1, wl - width / 2) : min(max_wl - 1, wl + width / 2)
            ] = np.nan
        transformed_data = transformed_data.interpolate_na(dim=dim, method="linear")
    else:
        transformed_data = np.array(
            [nd_remove_peaks(data[i], width=width) for i in range(data.shape[0])]
        )
    return xr.DataArray(data=transformed_data, dims=data.dims, coords=data.coords)


def nd_find_peaks(
    data: xr.DataArray,
    distance: int = None,
    height: float = 0,
    clip_factor: float = 10,
    dim: str = "wavelength_nm",
):
    """N-D peak finding function for the data, assuming FINAL dimension is the wavelength/time dimension.

    Notes:
        Helper function for peak filtering.

    Args:
        data: Data used to calculate the extinction based on peak-finding.
        distance: Distance threshold between peaks used by scipy's find_peaks. Defaults to 0.
        height: Minimum height of a peak. Defaults to 0.
        clip_factor: clip factor to remove spurious peaks from beginning and end of signal. Defaults to 10.

    """
    if data.ndim == 1:
        idx = peak_indices(
            data, distance=distance, height=height, clip_factor=clip_factor
        )
        if len(idx) == 0:
            return data
        transformed_data = np.interp(data[dim].data, data[dim][idx], data.data[idx])
    else:
        transformed_data = np.array(
            [nd_find_peaks(data[i], distance=distance) for i in range(data.shape[0])]
        )
    return xr.DataArray(data=transformed_data, dims=data.dims, coords=data.coords)


def peak_indices(
    data: xr.DataArray,
    distance: int = None,
    height: float = None,
    clip_factor: float = 10,
    dim: str = "wavelength_nm",
):
    """Peak indices for data using scipy's find_peaks.

    Note:
        Helper function for peak filtering.
        See https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html.

    Args:
        data: Data used to calculate the extinction based on peak-finding
        distance: Distance threshold between peaks used by scipy's find_peaks.
        height: Minimum height of a peak. Defaults to 0.
        clip_factor: clip factor to remove spurious peaks from beginning and end of signal. Defaults to 10.

    Returns:
        The peak indices.

    """
    if distance == 0:
        distance = get_peak_distance_estimate(data)
    elif distance is not None:
        distance = distance * data[dim].size / np.ptp(data[dim].data)
    idx = find_peaks(data.data, distance=distance, height=height)[0]
    # heuristic to ensure that spurious peaks aren't chosen from the ends of the signal
    if distance is not None:
        idx = idx[idx >= distance // clip_factor]
        idx = idx[idx <= data.data.size - distance // clip_factor]
    return idx


def all_peaks_1d(
    data: xr.DataArray,
    distance: int = None,
    height: float = None,
    clip_factor: float = 10,
):
    """All peaks in a 1D signal in xarray form using scipy's find_peaks.

    Notes:
        See See https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html.

    Args:
        data: The :code:`xr.DataArray` with labelled dimension, e.g. wavelength, embedded in coords.
        distance: Distance threshold between peaks used by scipy's find_peaks.
        height: Minimum height of a peak. Defaults to 0.
        clip_factor: clip factor to remove spurious peaks from beginning and end of signal. Defaults to 10.

    Returns:
        The upper and lower peak data.
    """
    upper_indices = peak_indices(data, distance, height, clip_factor)
    lower_indices = peak_indices(-data, distance, height, clip_factor)
    return data[upper_indices], data[lower_indices]


def select_wavelength(data: xr.DataArray, wavelength: float, to_list: bool = True):
    """Select wavelength from a data format.

    Args:
        data: DataArray from which to select a wavelength.
        wavelength: Wavelength(s) to select.
        to_list: Convert to serializable format if specified.

    Returns:
        The output data with wavelengths selected.
    """
    selected = data.sel(wavelength_nm=wavelength, method="nearest")
    return selected.data.tolist() if to_list else selected
