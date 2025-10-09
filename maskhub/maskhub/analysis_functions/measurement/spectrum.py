from maskhub.analysis_functions.measurement.utils import (
    polyfit_analysis_result_measurement,
    measurement_id_to_dataset_and_measurement,
    fom_spectrum_roi,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.xarray import (
    total_power,
    smoothen,
    peak_indices,
    select_wavelength,
)
from maskhub.analysis_functions.utils.xarray_plotting import plot_spectrum
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput

import xarray as xr
import numpy as np


def spectrum_roi(
    measurement_id: int,
    noise_floor_dbm: float = -70.0,
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    input_port: int = None,
    output_port: int = None,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
    output_wavelengths_nm: list[float] = [1520, 1540, 1560, 1580],
    num_samples: int = 21,
):
    """Spectrum ROI function (useful for any generic spectrum analysis).

    Note:
        *Given*:

        - :math:`P_{ij}(\lambda)`: power at output :math:`i` given input :math:`j` at wavelength :math:`\lambda`.

        *Protocol*:

        1. Find maximum between :math:`P_{ij}(\lambda)`
           and specified noise floor :code:`noise_floor_dbm`.
        2. Convert dBm to mW to get :math:`P_{ij}(\lambda)`.
        3. Sum up the power :math:`P(\lambda) = \sum_{i, j} P_{ij}(\lambda)`
           detected at the outputs, averaged over inputs UNLESS :math:`i`
           or :math:`j` are specified.
        4. Convert mW to dBm.
        5. Run a polynomial fit function for compact models
           to return spectrum coefficients
           :math:`p_d, \ldots, p_1,  p_0` assuming :math:`d`
           is :code:`polyfit_degree`.

        This could be used for overall cutback loss measurements.

    Args:
        measurement_id: Measurement ID.
        noise_floor_dbm: Noise floor for the measurement in dBm. Defaults to -70.
        polyfit_degree: Polynomial fit degree. Defaults to 3.
        center_wavelength_nm: Center wavelength in nm. Defaults to 1560.
        input_port: Filter on the input port(s) to average over, otherwise average over all.
        output_port: Filter on the output port(s) to sum over, otherwise sum over all.
        output_wavelengths_nm: Output wavelengths in nm. Defaults to [1520, 1540, 1560, 1580].

    Returns:
        The Analysis output for polyfit given the measurement id.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_value': ...,              # R2 fit coefficient for fom
                'coeffs_value': ...,          # Fit coefficients for fom
                'confidence_interval_value': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': λc,   # Center wavelength for the polyfit (also in params)
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_value': [pd, ... p2, p1, p0],             # Polynomial coefficients
                'mean_value': float                               # Average value
                '[wvl]_value': float                              # Raw fom at wavelength (interpolated across peaks)
                '[wvl]_polyfit_value': float                      # Values for polyfit fom at wavelength
                'min_wavelength_nm': float                        # Min wavelength
                'max_wavelength_nm': float                        # Max wavelength
            }

        where :code:`[wvl]` can be one of :code:`[signal, herald, optimal, min, max]`.

        As a general guideline, the signal photon wavelength is what we want in most cases,
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.
        We report mean, min, and max for the spectrum, which can be useful for relevant devices.

    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    dataarray_smooth = smoothen(
        np.maximum(dataset.optical_power_dBm, noise_floor_dbm),
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    )
    data_to_fit = total_power(
        dataarray_smooth,
        noise_floor_dbm,
        input_port=input_port,
        output_port=output_port,
    )
    wavelengths = data_to_fit.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )
    min_wavelength_idx = data_to_fit.argmin("wavelength_nm")
    max_wavelength_idx = data_to_fit.argmax("wavelength_nm")
    min_wavelength = data_to_fit.wavelength_nm[min_wavelength_idx].data.tolist()
    max_wavelength = data_to_fit.wavelength_nm[max_wavelength_idx].data.tolist()
    output, meta, plots = fom_spectrum_roi(
        {"value": data_to_fit},
        coeff_foms=["value"],
        wavelengths=wavelengths,
        wavelength_map={
            "signal": signal_wavelength_nm,
            "herald": herald_wavelength_nm,
            "center": center_wavelength_nm,
            "min": min_wavelength,
            "max": max_wavelength,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        plot_markers=["signal", "min", "max"],
        include_average=True,
    )
    output["min_wavelength_nm"] = min_wavelength
    output["max_wavelength_nm"] = max_wavelength
    output["output_value"] = select_wavelength(data_to_fit, output_wavelengths_nm)
    output["output_wavelength_nm"] = output_wavelengths_nm

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots["value"],
        measurement_id=measurement.id,
    )


def extinction_ratio(
    measurement_id: int,
    optical_in: int = 1,
    optical_out: int = 3,
    noise_floor_dbm: float = -70.0,
    find_peaks_distance: float = 0,
    peak_index_clipping_factor: float = 10,
    smooth_rolling_window: int = 0,
    polyfit_degree: int = 3,
    center_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
):
    """Extinction ratio function calculation (useful for MZI or AMZI).

    Note:
        For a given measurement, we determine the extinction ratio based on
        a spectrum sweep of wavelength in an AMZI or, with some future tweaks,
        a voltage sweep for an MZI. This is used to determine dispersion or
        phase-voltage relationships for calibration purposes.

        *Given*:

        - :math:`P_{ij}(\lambda)`: power at output :math:`i` given input :math:`j` at wavelength :math:`\lambda`.
        - Choice of output :math:`i` and input :math:`j`

        *Protocol*:

        1. Find :math:`P^{(1)}_{ij}(\lambda) = \max(P_{ij}(\lambda), \mathrm{noise})`.
        2. Smooth the signal :math:`P^{(2)}_{ij}(\lambda) = \mathrm{smooth}(P^{(1)}_{ij}(\lambda))`
           via rolling window.
        3. Subtract the upper peak envelope ( peaksroughly :code:`find_peaks_distance` apart)
           :math:`E_{ij}(\lambda) = \mathrm{upper\_envelope}(P^{(2)}_{ij}(\lambda))`
           using scipy's :code:`find_peaks` and interpolation across wavelengths.
           :math:`P^{(3)}_{ij}(\lambda) = P^{(2)}_{ij}(\lambda) - E_{ij}(\lambda)`.
        4. Find the extinction ratio (peaks roughly :code:`find_peaks_distance` apart)
           :math:`\mathrm{ER}_{ij}(\lambda) = \mathrm{upper\_envelope}(-P^{(3)}_{ij}(\lambda))`
           using scipy's :code:`find_peaks` and interpolation across wavelengths.
        5. Run a polynomial fit function for extinction ratio compact models
           on :math:`\mathrm{ER}_{ij}(\lambda)` to return spectrum coefficients
           :math:`p_d, \ldots, p_1,  p_0` assuming :math:`d` is :code:`polyfit_degree`.


    Args:
        measurement_id: Measurement ID.
        optical_in: Optical input port labels. Defaults to 1.
        optical_out: Optical output port labels. Defaults to 2.
        noise_floor_dbm: Noise floor for the measurement in dBm. Defaults to -70.
        find_peaks_distance: Rough estimate for distance between peaks,
            if 0, uses the FFT to automatically determine this.
            Distance must be given **in wavelength units**. Defaults to 0.
        peak_index_clipping_factor: Peak index clipping factor. Defaults to 10.
        smooth_rolling_window: If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window before fitting. Defaults to 0.
        polyfit_degree: Polynomial fit degree. Defaults to 3.
        center_wavelength_nm: Center wavelength. Defaults to 1560.

    Returns:
        The Analysis output for polyfit given the measurement id.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'die_xy': [int, int],          # Die XY on the wafer for the measurement
                'r2': float,                   # R2 fit coefficient
                'cell_name': name,             # Name of cell in GDS for test structure
                'center_wavelength_nm': float, # Center wavelength in nm for the polyfit
                'polyfit_degree': int          # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs': [pd, ... p2, p1, p0]   # Polynomial coefficients
            }

    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    dataarray = dataset.optical_power_dBm.sel(input=optical_in, output=optical_out)
    er, er_meta = _extinction_ratio_db(
        dataarray=dataarray,
        noise_floor_dbm=noise_floor_dbm,
        find_peaks_distance=find_peaks_distance,
        peak_index_clipping_factor=peak_index_clipping_factor,
        smooth_rolling_window=smooth_rolling_window,
    )
    result = polyfit_analysis_result_measurement(
        data_to_fit=er,
        measurement=measurement,
        plot_title=f"Extinction Ratio for Input {optical_in}, Output {optical_out}",
        polyfit_degree=polyfit_degree,
        center=center_wavelength_nm,
    )
    peak_distance = er_meta["peak_distance"]
    result.supplementary_plots.update(
        {
            "Curve Smoothing": matplotlib_fig_to_png(
                plot_spectrum(
                    dataarray,
                    "Curve Smoothing",
                    er_meta["data_smooth"].rename("Power (dBm)"),
                )
            ),
            "Upper Envelope": matplotlib_fig_to_png(
                plot_spectrum(
                    er_meta["data_smooth"],
                    f"Upper Envelope, Peak Distance {peak_distance:.2f}",
                    er_meta["upper_envelope"].rename("Power (dBm)"),
                    titles=("data", "envelope"),
                )
            ),
            "Extinction Envelope": matplotlib_fig_to_png(
                plot_spectrum(
                    er_meta["extinction_data"],
                    f"Extinction Envelope, Peak Distance {peak_distance:.2f}",
                    er.rename("Extinction Data (dB)"),
                    titles=("data", "envelope"),
                )
            ),
        }
    )
    return result


def _extinction_ratio_db(
    dataarray: xr.DataArray,
    noise_floor_dbm: float = -70.0,
    find_peaks_distance: float = 0,
    peak_index_clipping_factor: float = 10,
    smooth_rolling_window: int = 0,
    dim: str = "wavelength_nm",
):
    """Extinction ratio data in decibels (dB), currently assumes 1D data.

    Args:
        dataset: The original dataset converted from raw MaskHub dataframe.
        noise_floor_dbm: Noise floor in decibels. Defaults to -70.
        find_peaks_distance: Rough estimate for distance between peaks,
            if 0, uses the FFT to automatically determine this. Defaults to 0.
        peak_index_clipping_factor: Peak index clipping factor. Defaults to 10.
        smooth_rolling_window: Smooth rolling window. Defaults to 0.

    Returns:
        A tuple of the extinction ratio and relevant metadata for plotting / diagnostics.
    """
    if dataarray.ndim > 1:
        raise NotImplementedError(
            "DataArray should have at most 1 dimensions for this analysis method."
        )
    dataarray = np.maximum(dataarray, noise_floor_dbm)
    data = smoothen(dataarray, smooth_rolling_window)
    upper_indices = peak_indices(
        data, find_peaks_distance, None, peak_index_clipping_factor
    )
    upper_envelope = np.interp(
        x=data[dim].data, xp=data[dim][upper_indices], fp=data.data[upper_indices]
    )
    extinction_data = upper_envelope - data
    er_indices = peak_indices(
        extinction_data, find_peaks_distance, None, peak_index_clipping_factor
    )
    er = np.interp(
        x=data[dim].data, xp=data[dim][er_indices], fp=extinction_data.data[er_indices]
    )
    er = xr.DataArray(data=er, dims=data.dims, coords=data.coords)
    return er, {
        "data_smooth": data,
        "upper_peak_indices": upper_indices,
        "extinction_data": extinction_data,
        "upper_envelope": xr.DataArray(
            upper_envelope, dims=data.dims, coords=data.coords
        ),
        f"peak_{dim}": data[dim][er_indices],
        "peak_er": extinction_data.data[er_indices],
        "peak_distance": find_peaks_distance,
    }
