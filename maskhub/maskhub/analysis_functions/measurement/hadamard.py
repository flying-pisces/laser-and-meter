from maskhub.analysis_functions.measurement.utils import (
    measurement_id_to_dataset_and_measurement,
    fom_spectrum_roi,
)
from maskhub.analysis_functions.utils.xarray import autodeembed, smoothen, linear_to_db
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import SIGNAL_WAVELENGTH_NM

import numpy as np
import xarray as xr


def hadamard_crosstalk(
    measurement_id: int,
    port_selection_type: str = "symmetric_wrap",
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    num_samples: int = 21,
    center_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
):
    """Crosstalk and crosstalk extinction (dB) for Hadamard assuming perfect phases.

    Note:
        *Given*:

        - :math:`P(\lambda)`: a full :math:`2^k \\times 2^k` detected power matrix.

        *Protocol*:

        1. Autodeembed by iteratively normalizing rows and columns 100 times
           or until convergence (Sinkhorn Knopp algorithm).
           :math:`P^{(1)}(\lambda) = \mathrm{autodeembed}(P(\lambda))`,
           giving :math:`\sum_i P^{(1)}(\lambda) = \sum_j P^{(1)}(\lambda) = 1`.
        2. Compute the crosstalk using the equation :math:`c(\lambda) = 1 - |H|^T|H|` which
           assumes perfect phases in the Hadamard (best case) and no loss imbalances
           (all losses absorbed in the gratings at the input and output).
        3. Report the crosstalk :math:`c(\lambda)` or the crosstalk extinction ratio
           :math:`r(\lambda) = -10 \log_{10} c(\lambda)`.
        4. Run a polynomial fit function for splitter error compact models
           to return spectrum coefficients for each of the :math:`m \leq M` coeffs
           :math:`p_{md}, \ldots p_{m1}, p_{m0}` assuming :math:`d` is :code:`polyfit_degree`.

    Args:
        measurement_id: The measurement ID of the Hadamard.
        port_selection_type: [OPTIONAL] Define port order based on FAU routing. Defaults to "symmetric_wrap".
        polyfit_degree: [OPTIONAL] Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength. Defaults to 30 nm to capture
            herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        num_samples: [OPTIONAL] Number of samples to supply for wavelengths in the loss (equal in range), to go into
            the meta. Defaults to 21.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength, but the
            definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).

    Raises:
        NotImplementedError: If the port_selection_type specified is not yet implemented.

    Returns:
        The Analysis output for Hadamard crosstalk error assuming perfect phases.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': 1560, # Center wavelength for the polyfit
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],             # Polynomial coefficients for foms in polyfit window
                '[wvl]_[fom]': float                              # Value for raw fom at wavelength
                '[wvl]_polyfit_[fom]': float                      # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float                    # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be either :code:`[crosstalk, crosstalk_extinction]` unless specified otherwise.
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    dataset = autodeembed(
        smoothen(
            dataset.optical_power_dBm,
            smooth_window=smooth_rolling_window_nm,
            polyfit_degree=smooth_polyfit_degree,
        )
    )
    if port_selection_type == "symmetric_wrap":
        n = dataset.input.size
        idx = np.arange(n)
        optical_out = np.hstack(
            [idx[: n // 2][::-1], idx[: n // 2][::-1] + n // 2]
        ).tolist()
        dataarray = np.abs(dataset.processed.isel(output=optical_out))
    else:
        raise NotImplementedError(
            f"Invalid `port_selection_type`, expected in {['symmetric_wrap']}, got {port_selection_type}"
        )
    left_abs = np.sqrt(dataarray.rename({"output": "arm"}))
    right_abs = np.sqrt(dataarray.rename({"output": "arm", "input": "output"}))
    crosstalk = 1 - xr.dot(left_abs, right_abs, dims=["arm"]) ** 2
    crosstalk = crosstalk.mean(["output", "input"])
    ideal_wavelength_idx = np.abs(crosstalk).argmin()
    optimal_wavelength_nm = dataarray.wavelength_nm[ideal_wavelength_idx].data.tolist()
    foms = {
        "crosstalk": crosstalk.rename("crosstalk"),
        "crosstalk_extinction": -linear_to_db(crosstalk).rename(
            "crosstalk_extinction_db"
        ),
    }
    wavelengths = crosstalk.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )
    output, meta, plots = fom_spectrum_roi(
        foms,
        coeff_foms=["crosstalk", "crosstalk_extinction"],
        wavelength_map={
            "center": center_wavelength_nm,
            "optimal": optimal_wavelength_nm,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        wavelengths=wavelengths,
        plot_markers=["center", "optimal"],
    )
    output["optimal_wavelength_nm"] = optimal_wavelength_nm
    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots["crosstalk_extinction"],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )


def hadamard_b2b_gmzi_passive(
    measurement_id: int,
    port_selection_type: str = "symmetric_wrap",
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    num_samples: int = 21,
    center_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    smooth_rolling_window_nm: float = 20,
    smooth_polyfit_degree: int = 3,
):
    """Hadamard back to back GMZI passive analysis for computing crosstalk and crosstalk extinction.

    Note:
        *Given*:

        - :math:`P(\lambda)`: a full :math:`2^k \\times 2^k` detected power matrix.

        *Protocol*:

        1. Autodeembed by iteratively normalizing rows and columns 100 times
           or until convergence (Sinkhorn Knopp algorithm).
           :math:`P^{(1)}(\lambda) = \mathrm{autodeembed}(P(\lambda))`,
           giving :math:`\sum_i P^{(1)}(\lambda) = \sum_j P^{(1)}(\lambda) = 1`.
        2. Compute the crosstalk using the equation :math:`c(\lambda) = \sum_i \max_j P_{ij}^{(1)}`.
        3. Report the crosstalk :math:`c(\lambda)` or the crosstalk extinction ratio
           :math:`r(\lambda) = -10 \log_{10} c(\lambda)`.
        4. Run a polynomial fit function for splitter error compact models
           to return spectrum coefficients for each of the :math:`m \leq M` coeffs
           :math:`p_{md}, \ldots p_{m1}, p_{m0}` assuming :math:`d` is :code:`polyfit_degree`.

    Args:
        measurement_id: The measurement ID of the Hadamard.
        port_selection_type: [OPTIONAL] Define port order based on FAU routing. Defaults to "symmetric_wrap".
        polyfit_degree: [OPTIONAL] Polynomial fit degree. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength. Defaults to 30 nm to capture
            herald, signal around pump center default.
        num_samples: [OPTIONAL] Number of samples to represent interpolated curve. Defaults to 21.
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        num_samples: [OPTIONAL] Number of samples to supply for wavelengths in the loss (equal in range), to go into
            the meta. Defaults to 21.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit. Defaults to pump wavelength, but the
            definition is more flexible and can extend to other wavelengths if necessary (eg 775, 1310 nm).

    Raises:
        NotImplementedError: If the port_selection_type specified is not yet implemented.

    Returns:
        The Analysis output for Hadamard crosstalk error assuming perfect phases.

        The :code:`meta` and :code:`output` fields are formatted as follows:

        :code:`meta`: ::

            {
                'die_xy': [x, y],             # Die XY on the wafer for the measurement
                'device_xy': [x, y],          # Device XY on the die for the measurement
                'r2_[fom]': ...,              # R2 fit coefficient for fom
                'coeffs_[fom]': ...,          # Fit coefficients for fom
                'confidence_interval_[fom]': ...,  # 95 % confidence interval coefficients.
                'cell_name': name,            # Name of cell in GDS for test structure
                'center_wavelength_nm': 1560, # Center wavelength for the polyfit
                'sampled_[fom]': p(λ),            # Sampled values of smoothed data.
                'sampled_wavelength_nm': λ,       # Sampled wavelengths of smoothed data given by num_samples.
                'degree': 3                   # Degree of the polyfit polynomial
            }

        :code:`output`: ::

            {
                'coeffs_[fom]': [pd, ... p2, p1, p0],             # Polynomial coefficients for foms in polyfit window
                '[wvl]_[fom]': float                              # Value for raw fom at wavelength
                '[wvl]_polyfit_[fom]': float                      # Values for polyfit fom at wavelength
                'optimal_wavelength_nm': float                    # Best wavelength compared to ideal
            }

        where :code:`[fom]` can be either :code:`[crosstalk, crosstalk_extinction]` unless specified otherwise.
    """
    dataset, measurement = measurement_id_to_dataset_and_measurement(measurement_id)
    dataset = autodeembed(
        smoothen(
            dataset.optical_power_dBm,
            smooth_window=smooth_rolling_window_nm,
            polyfit_degree=smooth_polyfit_degree,
        )
    )
    n = dataset.input.size
    if port_selection_type == "symmetric_wrap":
        idx = np.arange(n)
        optical_out = np.hstack(
            [idx[: n // 2][::-1], idx[: n // 2][::-1] + n // 2]
        ).tolist()
        dataarray = np.abs(dataset.processed.isel(output=optical_out))
    else:
        raise NotImplementedError(
            f"Invalid `port_selection_type`, expected in {['symmetric_wrap']}, got {port_selection_type}"
        )

    crosstalk = 1 - xr.concat([dataarray.isel(input=i).max('output') for i in range(n)], 'port').mean('port')
    ideal_wavelength_idx = np.abs(crosstalk).argmin()
    optimal_wavelength_nm = dataarray.wavelength_nm[ideal_wavelength_idx].data.tolist()
    foms = {
        "crosstalk": crosstalk.rename("crosstalk"),
        "crosstalk_extinction": -linear_to_db(crosstalk).rename(
            "crosstalk_extinction_db"
        ),
    }

    wavelengths = crosstalk.dropna("wavelength_nm")["wavelength_nm"]
    wavelengths = np.linspace(
        wavelengths.data[0], wavelengths.data[-1],
        num_samples
    )

    output, meta, plots = fom_spectrum_roi(
        foms,
        coeff_foms=["crosstalk", "crosstalk_extinction"],
        wavelength_map={
            "center": center_wavelength_nm,
            "optimal": optimal_wavelength_nm,
        },
        center_wavelength_nm=center_wavelength_nm,
        polyfit_degree=polyfit_degree,
        polyfit_window_nm=polyfit_window_nm,
        measurement=measurement,
        wavelengths=wavelengths,
        plot_markers=["center", "optimal"],
    )
    output["optimal_wavelength_nm"] = optimal_wavelength_nm
    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=plots["crosstalk_extinction"],
        supplementary_plots=plots,
        measurement_id=measurement.id,
    )
