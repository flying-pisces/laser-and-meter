from __future__ import annotations
from typing import cast
import pandas as pd
import numpy as np
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    measurement_to_dataframe,
    measurement_title,
)

from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)

from maskhub.analysis_functions.utils import lazyvpi
from maskhub.analysis_functions.utils.lazyvpi import maskhub as lazyhub

# import lazyvpi
# from lazyvpi import maskhub as lazyhub


def time_domain_ac_vpi(
    measurement_id: int,
    downsample_points: int = 100,
    polyorder: int = 4,
    window_radians: float = np.pi / 8,
    ps_length_cm: float | list[float] | None = None,
    fit_segments_simultaneously: bool = True,
) -> AnalysisFunctionOutput:
    """
    Calculate AC Vpi from spectrum IV measurements.
    This function has an associated analysis view (analysis_time_domain_ac_vpi).

    Args:
        measurement_id (int): Measurement ID for the device to be analyzed.
        downsample_points (int): [OPTIONAL] Data will be downsampled to this many points for fitting
        polyorder (int): [OPTIONAL] polyorder parameter for :code:`scipy.signal.savgol_filter`
        window_radians (float): [OPTIONAL] window size for :code:`scipy.signal.savgol_filter`, measured in radians
        ps_length_cm (float): [OPTIONAL] length of phase shifter, in cm; if present, used to calculate VpiL = Vpi * L
        fit_segments_simultaneously: [OPTIONAL] if traces from several phase shifters are concatenated, and they
            have the same frequency, bias, poling and other measurement conditions, treat these as segments
            of a single phase shifter and fit their curves together.

    Returns:
        AC Vpi output given the :code:`measurement_id`.

        The essential output fields are :code:`vpi_V, vpi_error_V, rel_err, rms_err, rms_noise`. Some experimental
        conditions are returned for convenience: :code:`rf_amp_Vpp, frequency_Hz, bias_voltage_V,
        poling_duration_s, wavelength_um, ps_length_cm`. The remaining fields are raw fitter parameters.

        :code:`output`: ::

            {
                'vpi_V': list[float],             # AC Vpi in volts
                'vpi_error_V': list[float],       # [🔨 WIP May 2024] Estimated error in vpi_V
                'vpil_Vcm': list[float],          # [CONDITIONAL] if ps_length_cm is provided, = vpi_V * ps_length_cm
                'vpil_error_Vcm': list[float],    # [CONDITIONAL] if ps_length_cm is provided,
                                                  #   = vpi_error_V * ps_length_cm
                'r_squared': list[float],         # R-squared goodness of fit metric; 0 is awful and 1 is perfect
                'mu_opt': list[float],            # Fitted mu parameter, defined by mu = 0.5 * vpp_V / vpi_V
                'nu_opt': list[float],            # Fitted nu parameter, defined by nu = 0.5 * vpp_V / vpi_V
                'phi_opt': list[float],           # Fitted phi parameter, phase of driving voltage
                'ampl_opt': list[float],          # Fitted ampl parameter, defined by
                                                  #   v_out_V = ampl_opt * optical transmission + bias_opt
                'bias_opt': list[float],          # Fitted bias parameter, defined by
                                                  #   v_out_V = ampl_opt * optical transmission + bias_opt
                'mu_error': list[float],          # [🔨 WIP May 2024] Estimated error in mu
                'nu_error': list[float],          # [🔨 WIP May 2024] Estimated error in nu
                'phi_error': list[float],         # [🔨 WIP May 2024] Estimated error in phi
                'ampl_error': list[float],        # [🔨 WIP May 2024] Estimated error in ampl
                'bias_error': list[float],        # [🔨 WIP May 2024] Estimated error in bias
                'rel_err': list[float],           # Relative error in the norm, norm(residual) / norm(data)
                'rms_err': list[float],           # RMS of residual = np.std(residual)
                'rms_noise': list[float],         # Estimated RMS noise, calculated after smoothing the raw data
                'frequency_Hz': list[float],      # Frequency of driving signal
                'bias_voltage_V': list[float],    # Voltage the device was poled at, for poling_duration_s seconds
                'poling_duration_s': list[float], # Duration for which the device was poled, at bias_voltage_V volts
                'rf_amp_Vpp': list[float],        # Peak-to-peak driving voltage
                'wavelength_um': list[float],     # Wavelength in microns
                'ps_length_cm': list[float],      # Length of phase shifter (cm), if provided
            }

        The :code:`meta` fields have messages about whether the fit succeeded or failed. This used to have
        more diagnostic fields but they didn't seem terribly helpful.

        :code:`meta`: ::

            {
                'meta': list[str]                   # plain text success or failure message
                'success': list[bool]               # flag indicating whether the fit succeeded or failed
            }

    Owner:
        Paul Hansen (phansen@psiquantum.com)
    """
    # --- load and clean

    measurement = models.Measurement.query.get(measurement_id)
    assert isinstance(measurement, models.Measurement)

    measurement_data = measurement_to_dataframe(measurement)
    assert isinstance(measurement_data, pd.DataFrame)

    device = measurement.device
    assert isinstance(device, models.Device)
    analysis_keys = get_analysis_keys(device)
    if "phase_shifter_length_um" in analysis_keys:
        ps_length_um = analysis_keys["phase_shifter_length_um"]
        if isinstance(ps_length_um, (float, int)):
            ps_length_cm = ps_length_um * 1e-4
        else:
            assert isinstance(ps_length_um, list)
            ps_length_cm = [psl * 1e-4 for psl in cast(list[float], ps_length_um)]

    # In 2023, there was a column called "V_poling_V". In 2024, we have "bias_voltage_V".
    # Let's rename that column, if present.

    if "V_poling_V" in measurement_data:
        measurement_data["bias_voltage_V"] = measurement_data["V_poling_V"]

    # Shared fit configuration

    config = lazyvpi.FitConfig(
        downsample_points=downsample_points,
        polyorder=polyorder,
        window_radians=window_radians,
        fit_opts={"maxfev": 10000},
    )

    title_postfix = measurement_title("", measurement).lstrip()

    combined_df, summary_plot, supplementary_figs = lazyhub.time_domain_ac_vpi(
        measurement_data, ps_length_cm, fit_segments_simultaneously, title_postfix, config
    )

    return AnalysisFunctionOutput(
        output={col: combined_df[col].to_list() for col in lazyhub.OUTPUT_COLS},
        summary_plot=matplotlib_fig_to_png(summary_plot),
        measurement_id=measurement_id,
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supplementary_figs),
        meta={col: combined_df[col].to_list() for col in lazyhub.META_COLS},
    )
