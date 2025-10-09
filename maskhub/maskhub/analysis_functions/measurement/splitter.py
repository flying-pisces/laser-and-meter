from maskhub.analysis_functions.measurement.utils import (
    measurement_id_to_dataset_and_measurement,
    fom_spectrum_roi,
    foms_xarray_plot
)
from maskhub.analysis_functions.utils.xarray import (
    autodeembed,
    smoothen,
    peak_envelope,
    linear_to_db,
    db_to_linear,
    select_wavelength
)
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.xarray_plotting import (
    plot_spectrum,
    deembed_meta_plots,
    plot_spectrum_peaks
)
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict
)
from maskhub.analysis_functions.utils.analysis_keys import (
    get_analysis_keys,
    AnalysisKeysParsingError
)
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
)

import warnings
import numpy as np
import xarray as xr


def standalone_splitter_2x2(
    measurement_id: int,
    ideal_cross_split_fraction: float = 0.5,
    optical_in: tuple[int, int] = (1, 2),
    optical_out: tuple[int, int] = (4, 3),
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    num_samples: int = 21,
    noise_floor_dbm: float = -70,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
    plot_markers: list[str] = ["signal", "herald", "optimal"],
):
    """
    Standalone coupler split fraction or coupling angle function.
    This function has an associated analysis view (analysis_standalone_splitter).

    Note:
        This method is a vanilla method to evaluate the standalone split ratio
        for DCs, RACs, etc. There are two possible return outputs:
        cross port split fraction coeffs and coupling angle coeffs.

        *Given*:

        - :math:`P(\lambda)`: a :math:`2 \\times 2` detected power matrix.
        - A spectrum of :math:`P(\lambda)` over different :math:`\lambda`.
        - The desired (ideal) cross split fraction, via analysis keys which
            overrides arg to this function.

        *Protocol*:

        1. Find :math:`P^{(1)}(\lambda) = \max(P(\lambda), \mathrm{noise})`.
        2. Smooth the signal :math:`P^{(2)}(\lambda) = \mathrm{smooth}(P^{(1)}(\lambda))`
           via rolling window.
        3. Autodeembed by iteratively normalizing rows and columns 100 times
           or until convergence (Sinkhorn Knopp algorithm).
           :math:`P^{(3)}(\lambda) = \mathrm{autodeembed}(P^{(2)}(\lambda))`,
           giving :math:`\sum_i P^{(3)}(\lambda) = \sum_j P^{(3)}(\lambda) = 1`.
           While deembedding we store the overall GC loss :math:`G(\lambda)` as well as the
           left and right differential loss factors :math:`G_L(\lambda), G_R(\lambda)`, a total
           of three degrees of freedom. In the four port method, the losses are
           :math:`G \pm G_s / 2` for :math:`s \in \{L, R\}` (left and right).
        4. Report the cross power fraction :math:`\kappa(\lambda) = P^{(3)}_{01}` and the coupling angle
           :math:`\\theta(\lambda) = \\arccos(\sqrt{P^{(3)}_{00}})`.
        5. Run a polynomial fit function for splitter error compact models
           to return spectrum coefficients
           :math:`p_d, \ldots, p_1,  p_0` assuming :math:`d` is :code:`polyfit_degree`.

    Args:
        measurement_id: Measurement ID.
        ideal_cross_split_fraction: [OPTIONAL] Ideal cross split fraction
            overridden by the ``analysis_keys`` entry. Overrides analysis keys
            if they are malformed. Defaults to 0.5.
        optical_in: [OPTIONAL] Optical input port labels. Defaults to (1, 2).
        optical_out: [OPTIONAL] Optical output port labels. Defaults to (4, 3).
        polyfit_degree: [OPTIONAL] Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength.
            Defaults to 30 nm to capture herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        noise_floor_dbm: [OPTIONAL] Noise floor in dBm, needed for standalone crossings. Defaults to -70.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength,
            but the definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal wavelength in nm for polyfit. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald wavelength in nm for polyfit. Defaults to herald wavelength constant.
        plot_markers: [OPTIONAL] Markers to capture different points
            (subset of ['gc_peak', 'optimal', 'center', 'signal', 'herald']). Defaults to ['signal', 'herald'].

    Returns:
        The Analysis output for split fraction or coupling angle for the standalone device.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': λc,   # Center wavelength for the polyfit (also in params)
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],         # Coefficients for cross_power_fraction and splitter_error
                '[wvl]_[fom]': float                          # Value for raw fom at wavelength
                '[wvl]_polyfit_[fom]': float                  # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float                # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be any of
        :code:`[cross_power_fraction, crosstalk_db, cross_fraction_error, coupling_angle, splitter_error]`.

        As a general guideline, the signal photon wavelength is what we want in most cases,
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(
        measurement_id)
    dataarray = dataset.optical_power_dBm
    dataarray_smooth = smoothen(
        np.maximum(
            dataarray.sel(input=list(optical_in), output=list(optical_out)),
            noise_floor_dbm,
        ),
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    )
    if len(optical_in) == 2:
        dataset = autodeembed(dataarray_smooth)
        dataarray = dataset["processed"]
    else:
        dataarray = db_to_linear(dataarray_smooth)
        dataarray = dataarray / dataarray.sum('output')
    cross_power_fraction = dataarray.isel(input=0, output=1).rename(
        "cross power fraction"
    )
    cross_fraction_error = (cross_power_fraction - ideal_cross_split_fraction).rename(
        "cross power fraction error"
    )
    coupling_angle = np.arccos(np.sqrt(1 - cross_power_fraction)).rename(
        "coupling angle"
    )
    splitter_error = (
        coupling_angle - np.arccos(np.sqrt(1 - ideal_cross_split_fraction))
    ).rename("splitter error")

    if "analysis_keys" in measurement.device.cell.meta:
        try:
            analysis_keys = get_analysis_keys(measurement.device)
            ideal_cross_split_fraction = analysis_keys.get(
                "ideal_cross_split_fraction", ideal_cross_split_fraction
            )
        except AnalysisKeysParsingError:
            warnings.warn(
                "Malformed analysis keys, use ideal_cross_split_fraction param to this function.")

    foms = {
        "cross_power_fraction": cross_power_fraction,
        "crosstalk_db": linear_to_db(1 - cross_power_fraction).rename("crosstalk_db"),
        "cross_fraction_error": cross_fraction_error,
        "coupling_angle": coupling_angle,
        "splitter_error": splitter_error,
    }

    if len(optical_in) == 2:
        foms = {
            **foms,
            "input_gc_diff_db": linear_to_db(dataset["deembed"].sel(side="left")[0]).rename(
                "input_gc_diff_db"
            ),
            "output_gc_diff_db": linear_to_db(
                dataset["deembed"].sel(side="right")[0]
            ).rename("output_gc_diff_db"),
            "average_total_power": dataset["io_coupler_spectra"],
        }

    ideal_wavelength_idx = np.abs(splitter_error).argmin()
    optimal_wavelength = dataarray.wavelength_nm[ideal_wavelength_idx].data.tolist(
    )
    wavelengths = splitter_error.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )
    default_fom = (
        "crosstalk_db" if ideal_cross_split_fraction == 1 else "cross_power_fraction"
    )

    output, meta, plots = fom_spectrum_roi(
        foms,
        coeff_foms=[default_fom, "splitter_error"],
        wavelengths=wavelengths,
        wavelength_map={
            "signal": signal_wavelength_nm,
            "herald": herald_wavelength_nm,
            "center": center_wavelength_nm,
            "optimal": optimal_wavelength,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        plot_markers=plot_markers,
    )
    output["optimal_wavelength_nm"] = optimal_wavelength
    if len(optical_in) == 2:
        plots.update(matplotlib_fig_dict_to_png_dict(
            deembed_meta_plots(dataset)))

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots[default_fom],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )


def standalone_splitter_1x2(
    measurement_id: int,
    optical_in: int = 2,
    optical_out: tuple[int, ...] = (4, 3),
    ideal_cross_split_fraction: float = 0.5,
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    num_samples: int = 21,
    noise_floor_dbm: float = -70,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
    plot_markers: list[str] = ["signal", "herald", "optimal"],
):
    """
    Standalone 1x2 coupler split fraction or coupling angle function.

    Note:
        See 2x2 analysis, which is the same except the deembed functionality is not required
        (only outputa are normalized).

    Args:
        measurement_id: Measurement ID.
        optical_in: [OPTIONAL] Optical input port label. Defaults to 2.
        optical_out: [OPTIONAL] Optical output port labels. Defaults to (4, 3).
        polyfit_degree: [OPTIONAL] Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength.
            Defaults to 30 nm to capture herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        noise_floor_dbm: [OPTIONAL] Noise floor in dBm, needed for standalone crossings. Defaults to -70.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength,
            but the definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal wavelength in nm for polyfit. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald wavelength in nm for polyfit. Defaults to herald wavelength constant.
        plot_markers: [OPTIONAL] Markers to capture different points
            (subset of ['gc_peak', 'optimal', 'center', 'signal', 'herald']). Defaults to ['signal', 'herald'].

    Returns:
        The Analysis output for split fraction or coupling angle for the standalone device.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': λc,   # Center wavelength for the polyfit (also in params)
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],         # Coefficients for cross_power_fraction and splitter_error
                '[wvl]_[fom]': float                          # Value for raw fom at wavelength
                '[wvl]_polyfit_[fom]': float                  # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float                # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be any of
        :code:`[cross_power_fraction, crosstalk_db, cross_fraction_error, coupling_angle, splitter_error]`.

        As a general guideline, the signal photon wavelength is what we want in most cases,
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """
    return standalone_splitter_2x2(
        measurement_id, ideal_cross_split_fraction,
        [optical_in], optical_out,
        polyfit_degree, polyfit_window_nm,
        center_wavelength_nm, signal_wavelength_nm,
        herald_wavelength_nm, num_samples,
        noise_floor_dbm, smooth_rolling_window_nm,
        smooth_polyfit_degree, plot_markers
    )


def standalone_splitter_1xn(
    measurement_id: int,
    optical_in: int = 2,
    optical_out: tuple[int, ...] = (4, 3),
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    num_samples: int = 21,
    noise_floor_dbm: float = -70,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
):
    """
    Standalone 1xn split fraction or coupling angle function
    (can be multiple inputs, but normalize on outputs).

    Note:
        *Given*:

        - :math:`P(\lambda)`: a :math:`2 \\times 2` detected power matrix.
        - A spectrum of :math:`P(\lambda)` over different :math:`\lambda`.
        - The desired (ideal) cross split fraction, via analysis keys which
            overrides arg to this function.

        *Protocol*:

        1. Find :math:`P^{(1)}(\lambda) = \max(P(\lambda), \mathrm{noise})`.
        2. Smooth the signal :math:`P^{(2)}(\lambda) = \mathrm{smooth}(P^{(1)}(\lambda))`
           via rolling window.
        3. Report the split across all the output ports.

    Args:
        measurement_id: Measurement ID.
        optical_in: [OPTIONAL] Optical input port label. Defaults to 2.
        optical_out: [OPTIONAL] Optical output port labels. Defaults to (4, 3).
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        noise_floor_dbm: [OPTIONAL] Noise floor in dBm, needed for standalone crossings. Defaults to -70.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength,
            but the definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal wavelength in nm for polyfit. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald wavelength in nm for polyfit. Defaults to herald wavelength constant.

    Returns:
        The Analysis output for split fraction or coupling angle for the standalone device.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'cell_name': name,            # Name of cell in GDS for test structure
                'sampled_[n]': p(λ),            # Sampled values of smoothed data at input n.
            }

        :code:`output`: ::

            {
                '[wvl]_split': float                          # Value for raw fom at wavelength
                'optimal_wavelength_nm': float          # Best wavelength compared to ideal
            }

        where :code:`[wvl]` can be any of :code:`[signal, center, herald, mean]`.

        As a general guideline, the signal photon wavelength is what we want in most cases (see summary plot),
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(
        measurement_id
    )
    dataarray = dataset.optical_power_dBm
    dataarray = smoothen(
        np.maximum(
            dataarray.sel(input=list(optical_in), output=list(optical_out)),
            noise_floor_dbm,
        ),
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    ).rename('split')
    wavelengths = dataarray.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )
    split = dataarray / dataarray.sum('output')
    sampled_split = {
        f'sampled_split_{inp}': select_wavelength(split.sel(input=inp), wavelengths)
        for inp in dataarray.input.data
    }
    foms = {
        'signal_split': split.sel(wavelength_nm=signal_wavelength_nm, method='nearest'),
        'center_split': split.sel(wavelength_nm=center_wavelength_nm, method='nearest'),
        'herald_split': split.sel(wavelength_nm=herald_wavelength_nm, method='nearest'),
        'mean_split': split.mean('wavelength_nm')
    }
    plots = matplotlib_fig_dict_to_png_dict(foms_xarray_plot(
        foms, f'{dataarray.input.size} x {dataarray.output.size} Split',
        measurement
    ))
    return AnalysisFunctionOutput(
        {k: f.data.tolist() for k, f in foms.items()},
        meta=sampled_split,
        summary_plot=plots['signal_split'],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )


def amzi_splitter_error(
    measurement_id: int,
    optical_in: tuple[int, int] = (1, 2),
    optical_out: tuple[int, int] = (4, 3),
    find_peaks_distance: float = 0,
    peak_index_clipping_factor: float = 10,
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    num_samples: int = 21,
    noise_floor_dbm: float = -70.0,
    smooth_rolling_window_nm: float = 0.05,
    smooth_polyfit_degree: int = 3,
):
    """
    Standalone coupler cross split fraction or coupling angle function.
    This function has an associated analysis view (analysis_amzi_splitter_error).

    Note:
        *Given*:

        - :math:`P(\lambda)`: a :math:`2 \\times 2` detected power matrix.
        - A spectrum of :math:`P(\lambda)` over different :math:`\lambda`.

        *Protocol*:

        1. Find :math:`P^{(1)}_{ij}(\lambda) = \max(P_{ij}(\lambda), \mathrm{noise})`.
        2. Smooth the signal :math:`P^{(2)}_{ij}(\lambda) = \mathrm{smooth}(P^{(1)}_{ij}(\lambda))`
           via rolling window.
        3. Autodeembed by iteratively normalizing rows and columns 100 times
           or until convergence (Sinkhorn Knopp algorithm).
           :math:`P^{(3)}_{ij}(\lambda) = \mathrm{autodeembed}(P^{(2)}_{ij}(\lambda))`,
           giving :math:`\sum_i P^{(3)}_{ij}(\lambda) = \sum_j P^{(3)}_{ij}(\lambda) = 1`.
        4. Find upper peak envelope using scipy find_peaks and interpolation across wavelengths.
           :math:`E^{\mathrm{max}}_{ij}(\lambda) = \mathrm{peak\_envelope}(P^{(3)}_{ij}(\lambda))`
        5. Find lower peak envelope using scipy find_peaks and interpolation across wavelengths.
           :math:`E^{\mathrm{min}}_{ij}(\lambda) = 1 - \mathrm{peak\_envelope}(1 - P^{(3)}_{ij}(\lambda))`.
        6. Use the below description to determine the individual coupling errors for the AMZI
           based on the upper and lower peak envelopes.
        7. Report the cross power fraction error :math:`\cos^2(\pi / 4 + \delta(\lambda)) - 0.5`
           or the coupling angle :math:`\delta(\lambda)`.
        8. Run a polynomial fit function for splitter error compact models
           to return spectrum coefficients
           :math:`p_d, \ldots, p_1,  p_0` assuming :math:`d` is :code:`polyfit_degree`.

        Note that AMZI error :math:`\\delta` is an MZI compact model param defined as:

        .. math::

            S = \\begin{bmatrix}
                \\cos(\\frac{\\pi}{4} + \delta) & -i\\sin(\\frac{\\pi}{4} + \delta)

                -i\\sin(\\frac{\\pi}{4} + \delta) & \\cos(\\frac{\\pi}{4} + \delta)
            \end{bmatrix}

        This is also approximately the error in the reflectivity
        :math:`|R|^2 = \\cos^2(\\frac{\\pi}{4} + \delta) \\approx \delta`.
        When put in an asymmetric MZI (AMZI), we find the inequality holds:

        .. math::

            |\sin(\delta_1 +\delta_2)|  \leq |R| \leq |\cos(\delta_1 -\delta_2)|

        These limits are leveraged by this function to find the errors of the splitters spanning
        the AMZI, i.e. :math:`\delta_1, \delta_2`.

        This function outputs the average splitter error :math:`(\delta_1 + \delta_2) / 2`.

    Args:
        measurement_id: Measurement ID.
        optical_in: Optical input port labels. Defaults to (1, 2).
        optical_out: Optical output port labels. Defaults to (4, 3).
        find_peaks_distance: See :code:`scipy`'s
            `find_peaks <https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html>`_,
            if 0 get from FFT (to estimate how far peaks are from each other).
            **Important**: distance must be given **in wavelength units**, unlike in scipy. Defaults to 0.
        peak_index_clipping_factor: Peak index clipping factor. Defaults to 10.
        polyfit_degree: Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength.
            Defaults to 30 nm to capture herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        center_wavelength: Center wavelength. Defaults to 1.56.
        noise_floor_dbm: Noise floor (in dBm) to apply to the original signal before finding peaks.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength,
            but the definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal photon wavelength in nm. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald photon wavelength in nm. Defaults to herald wavelength constant.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.

    Returns:
        The Analysis output for AMZI device splitter error.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': λc,   # Center wavelength for the polyfit (also in params)
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],        # Coefficients for cross_power_fraction and splitter_error
                '[wvl]_[fom]': float                         # Value for raw fom at wavelength
                '[wvl]_[fom]_std': float                     # Standard deviation of the fom at wavelength
                '[wvl]_[fom]_conf_interval': float           # Confidence interval of the fom at wavelength
                '[wvl]_polyfit_[fom]': float                 # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float               # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be either :code:`[cross_power_fraction, splitter_error]`,
        and :code:`[wvl]` can be one of :code:`[signal, herald, optimal, center]`.

        As a general guideline, the signal photon wavelength is what we want in most cases,
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.

        Splitter error indicates error from 0.5 (50/50 splitter)

    Owner:
        Sunil Pai (spai@psiquantum.com)
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(
        measurement_id
    )
    smoothed_dataarray = smoothen(
        dataset.optical_power_dBm,
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    )
    dataset = autodeembed(np.maximum(smoothed_dataarray, noise_floor_dbm))
    dataarray = dataset.processed.sel(
        input=list(optical_in),
        output=list(optical_out)
    )
    amzi_error = _amzi_splitter_error(
        dataarray=dataarray,
        find_peaks_distance=find_peaks_distance,
        peak_index_clipping_factor=peak_index_clipping_factor,
    ).mean("type")

    ideal_wavelength_idx = np.abs(amzi_error).argmin()
    optimal_wavelength = dataarray.wavelength_nm[ideal_wavelength_idx].data.tolist(
    )
    wavelengths = amzi_error.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )

    foms = {
        "cross_power_fraction": (amzi_error + 0.5).rename("cross_power_fraction"),
        "splitter_error": amzi_error.rename("splitter_error"),
    }

    output, meta, plots = fom_spectrum_roi(
        foms,
        coeff_foms=["splitter_error"],
        wavelengths=wavelengths,
        wavelength_map={
            "signal": signal_wavelength_nm,
            "herald": herald_wavelength_nm,
            "center": center_wavelength_nm,
            "optimal": optimal_wavelength,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        plot_markers=["signal", "herald"],
    )
    output["optimal_wavelength_nm"] = optimal_wavelength

    plots.update(
        {
            "Peak Finding Diagnostic": matplotlib_fig_to_png(
                plot_spectrum_peaks(dataarray[0, 1], find_peaks_distance)
            ),
            "AMZI Fringe / Peak Smoothing": matplotlib_fig_to_png(
                plot_spectrum(
                    raw=dataset.raw,
                    processed=smoothed_dataarray,
                    plot_title="AMZI Fringe / Peak Smoothing (Raw vs Processed)",
                )
            ),
            **matplotlib_fig_dict_to_png_dict(deembed_meta_plots(dataset)),
        }
    )

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots["cross_power_fraction"],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )


def hadamard_splitter(
    measurement_id: int,
    port_selection_type: str = "symmetric_wrap",
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    num_samples: int = 21,
):
    """Extract/estimate splitter errors from Hadamards.

    Note:
        *Given*:

        - :math:`P(\lambda)`: a full :math:`2^k \\times 2^k` detected power matrix.

        *Protocol*:

        1. Autodeembed by iteratively normalizing rows and columns 100 times
           or until convergence (Sinkhorn Knopp algorithm).
           :math:`P^{(1)}(\lambda) = \mathrm{autodeembed}(P(\lambda))`,
           giving :math:`\sum_i P^{(1)}(\lambda) = \sum_j P^{(1)}(\lambda) = 1`.
        2. Compute the cross split fraction :math:`\kappa` for each of the
           :math:`M = N \log_2 N / 2` splitters in the Hadamard using a recursive algorithm.
           The recursive algorithm at a high level adds up power exiting the through port
           and cross port of each splitter and averages this over all inputs to compute
           cross split fraction for each individual splitter.
        3. Report the cross power fraction :math:`\kappa(\lambda)` or the coupling angle
           :math:`\\theta = \\arccos(\sqrt{1 - \kappa(\lambda)^2})`.
        4. Run a polynomial fit function for splitter error compact models
           to return spectrum coefficients for each of the :math:`m \leq M` coeffs
           :math:`p_{md}, \ldots p_{m1}, p_{m0}` assuming :math:`d` is :code:`polyfit_degree`.

    Args:
        measurement_id: The measurement ID of the Hadamard.
        port_selection_type: Define port order based on FAU routing. Defaults to "symmetric_wrap".
        polyfit_degree: Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength.
            Defaults to 30 nm to capture herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        noise_floor_dbm: [OPTIONAL] Noise floor in dBm, needed for standalone crossings. Defaults to -70.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength,
            but the definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal photon wavelength in nm. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald photon wavelength in nm. Defaults to herald wavelength constant.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.

    Raises:
        NotImplementedError: If the port_selection_type specified is not yet implemented.

    Returns:
        The Analysis output for Hadamard splitter error.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': λc,   # Center wavelength for the polyfit (also in params)
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],        # Coefficients for cross_power_fraction and splitter_error
                '[wvl]_[fom]': float                         # Value for raw fom at wavelength
                '[wvl]_polyfit_[fom]': float                 # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float               # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be either :code:`[cross_power_fraction, coupling_angle, splitter_error]`,
        and :code:`[wvl]` can be one of :code:`[signal, herald, optimal, center]`.

        As a general guideline, the signal photon wavelength is what we want in most cases,
        herald and center may be helpful for modelling full optical behavior in herald and pump branches.
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(
        measurement_id
    )
    dataset = autodeembed(dataset.optical_power_dBm)
    if port_selection_type == "symmetric_wrap":
        n = dataset.input.size
        idx = np.arange(n)
        optical_out = np.hstack(
            [idx[: n // 2][::-1], idx[: n // 2][::-1] + n // 2]
        ).tolist()
        dataarray = dataset.processed.isel(output=optical_out)
    else:
        raise NotImplementedError(
            f"Invalidate `port_selection_type`, expected in {['symmetric_wrap']}, got {port_selection_type}"
        )
    dataarray_smooth = smoothen(
        dataarray,
        smooth_window=smooth_rolling_window_nm,
        polyfit_degree=smooth_polyfit_degree,
    )
    result = _extract_hadamard_reflectivities(dataarray_smooth)

    cross_power_fraction = xr.DataArray(
        data=result,
        coords={
            "index": np.arange(result.shape[0]),
            **{v: dataarray.coords[v] for v in dataarray.dims[2:]},
        },
        dims=["index"] + list(dataarray.dims[2:]),
    ).rename("cross_power_fraction")
    coupling_angle = np.arccos(
        np.sqrt(cross_power_fraction)
    ).rename("coupling_angle")
    ideal = np.arccos(np.sqrt(0.5))

    foms = {
        "cross_power_fraction": cross_power_fraction,
        "coupling_angle": coupling_angle,
        "splitter_error": (coupling_angle - ideal).rename("splitter_error"),
    }
    wavelengths = coupling_angle.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )

    output, meta, plots = fom_spectrum_roi(
        foms,
        coeff_foms=["splitter_error"],
        wavelengths=wavelengths,
        wavelength_map={
            "signal": signal_wavelength_nm,
            "herald": herald_wavelength_nm,
            "center": center_wavelength_nm,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        plot_markers=["signal"],
    )

    plots.update(matplotlib_fig_dict_to_png_dict(deembed_meta_plots(dataset)))

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots["splitter_error"],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )


def _extract_hadamard_reflectivities(data: xr.DataArray, column_major: bool = False):
    """Extract hadamard reflectivities based on the data (depth-ordered, then mode-ordered).

    Args:
        data: Hadamard data where the first two dimensions are (outputs, inputs).
        column_order: Column order for dataarray "index" labelling. Defaults to False.

    Returns:
        Hadamard reflectivities in a tensor indexed by (depth, top_mode / 2)
    """
    h = data.data if isinstance(data, xr.DataArray) else data
    n, m = h.shape[:2]
    if m > 2:
        k = m // 2
        h_split = np.split(h, n // m)
        x = np.vstack(
            [
                np.hstack(
                    [
                        np.sum(sub_h[:k], axis=0)[:, np.newaxis],
                        np.sum(sub_h[k:], axis=0)[:, np.newaxis],
                    ]
                )
                for sub_h in h_split
            ]
        )
        x = (x[::2, 0] + x[1::2, 1]) / 2
        if column_major:
            x = (
                x.reshape((n // 2 // k, k, *x.shape[1:]))
                .swapaxes(0, 1)
                .reshape(x.shape)
            )
        return np.vstack([x, _extract_hadamard_reflectivities(h[:, 1::2] + h[:, ::2])])
    else:
        return (h[::2, 0] + h[1::2, 1]) / 2


def _amzi_splitter_error(
    dataarray: xr.DataArray,
    find_peaks_distance: float = 0,
    peak_index_clipping_factor: float = 10,
    smooth_rolling_window: int = 0,
):
    """AMZI-derived coupler cross power fraction function for MaskHub

    Args:
        dataarray: The processed dataarray output by autodeembed.
        find_peaks_distance: Distance **in wavelength units**.
            See scipy's find_peaks, if 0 get from FFT. Defaults to 0.
        peak_index_clipping_factor: Peak index clipping factor. Defaults to 10.
        smooth_rolling_window: Smoothing window to smooth the AMZI peaks analysis. Defaults to 0.

    Returns:
        The sum and difference coupling angle error for the AMZI.
    """
    dataarray = smoothen(
        dataarray.isel(input=0, output=1),
        smooth_window=smooth_rolling_window,
        use_axis_units=False,
    )
    upper = np.sqrt(
        peak_envelope(
            dataarray,
            find_peaks_distance,
            upper=True,
            clip_factor=peak_index_clipping_factor,
        )
    )
    lower = np.sqrt(
        peak_envelope(
            dataarray,
            find_peaks_distance,
            upper=False,
            clip_factor=peak_index_clipping_factor,
        )
    )
    error = xr.concat(
        [
            (np.arccos(upper) - np.arcsin(lower)) / 2,
            (np.arccos(upper) + np.arcsin(lower)) / 2,
        ],
        dim="type",
    )
    error["type"] = ["sum", "diff"]
    return error.rename("Coupling Angle Error")
