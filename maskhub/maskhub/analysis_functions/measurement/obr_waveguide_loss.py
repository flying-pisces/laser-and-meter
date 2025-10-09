from typing import Union

import numpy as np
from scipy.signal import find_peaks
from scipy.constants import speed_of_light as C0
from scipy.stats import linregress
import matplotlib.pyplot as plt

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    get_length_analysis_key_from_cell_meta,
    measurement_to_dataframe,
)
from maskhub import models
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def obr_waveguide_loss(
    measurement_id: int,
    coupler_min_reflection_dB: float = -60,
    time_within_dut_lower_bound_ns: float = 0.12,
    start_of_dut_peak_index: int = 0,
    end_of_dut_definition: str = "last_peak",
    analysis_dead_zone_at_dut_borders_ns: float = 0.2,
    subsampling_reps: int = 1000,
    dut_length_m: Union[float, None] = None,
    group_index_source_for_loss_calc: Union[str, float] = "estimate_from_trace",
):
    """
    Reads an OBR (Optical Backscatter Reflectometer) trace and deduces loss within an integrated optical waveguide by
    analyzing Rayleigh backscattering between two reflecting events.

    Args:
        measurement_id (int): measurement ID to run this function on coupler_min_reflection_dB (float): minimum height of reflection peaks
            at the start and end couplers of the DUT, used for peak detection, default is -60
        time_within_dut_lower_bound_ns (float): lower bound of any DUT length (in units of ns),
            default is 0.12ns which is ~2cm at 1.8 group index
        start_of_dut_peak_index (int): which one of the detected peaks is the start of the DUT? default is 0, first peak
        end_of_dut_definition (str): how do we want to define the end of DUT? ['last_peak', 'next_peak', 'time_delta']
        analysis_dead_zone_at_dut_borders_ns (float): reflection peaks at each end of DUT are somewhat broad and need to be excluded
            from loss analysis, this parameter sets the width of the exclusion zone. default 0.2ns
        subsampling_reps (int): How many times should the sampling be repeated for the Bootstrapping statistical method? default 1000
        dut_length_m (float or None): if you enter a DUT length here,
            this value will be assumed for the physical length of the measured DUT,
            leave to None to use the analysis key "length" given in the cell metadata as physical DUT length
        group_index_source_for_loss_calc (str or float): what group index should we take for the time-to-distance conversion
            for the loss number? defaults to 'estimate_from_trace' which calculates the group index based on a known DUT length

    Raises:
        ValueError: if given parameters are either out of allowed range or did not yield useful results on the data

    Returns:
        An estimation of the waveguide loss experienced by the light that the OBR probed the device under test with.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'warnings': dict,                        # warnings raised during execution algorithm, please observe!
                'DUT_start_ns': float,                   # photon flight time at which the DUT start was identified (ns)
                'DUT_end_ns': float,                     # photon flight time at which the DUT end was identified (ns)
                'DUT_length_ns': float,                  # photon flight time inside DUT section (ns)
                'time_resolution_ns': float,             # resolution of the time axis involved (ns)
                'peaks_found_x_ns': float,               # x-locations of the detected peaks (ns)
                'peaks_found_y_dB': float,               # y-heights of the detected peaks (dB)
                'analysis_window_length_samples': int,   # samples inside the DUT that were considered for loss analysis
                'group_index_unit_conversion': float,    # group index for loss-per-time to loss-per-distance, unitless
                'wg_loss_mean_dB_ns': float,             # mean loss-per-photon-flight-time in the DUT waveguide (dB/ns)
                'wg_loss_stddev_dB_ns': float,           # standard deviation loss-per-photon-flight-time MDATA (dB/ns)
            }

        :code:`output`: ::

            {
                'wg_loss_mean_dB_m': float,     # mean loss-per-distance in the DUT waveguide, units of [dB/m]
                'wg_loss_stddev_dB_m': float,   # standard deviation of the loss-per-distance FOM, units of [dB/m]
                'group_index_mean': float,      # mean group index in the DUT waveguide, unitless number
            }

    """

    # return values
    output = {}
    meta = {"warnings": {}}

    # the physical DUT length must be known from somewhere, we populate this variable in preprocess
    physical_dut_length_m = None

    #
    # parameter checks
    #
    if time_within_dut_lower_bound_ns < 0.0:
        raise ValueError("Parameter time_within_dut_lower_bound_ns must be non-negative float!")

    if start_of_dut_peak_index < 0:
        raise ValueError("Parameter start_of_dut_peak_index must be non-negative integer!")

    end_of_dut_definition = str(end_of_dut_definition).strip().lower()
    if end_of_dut_definition not in ["last_peak", "next_peak", "time_delta"]:
        raise ValueError('Parameter end_of_dut_definition must be either "last_peak", "next_peak" or "time_delta"!')

    if analysis_dead_zone_at_dut_borders_ns < 0.0:
        raise ValueError("Parameter analysis_dead_zone_at_dut_borders_ns must be non-negative float!")

    if subsampling_reps < 0:
        raise ValueError("Parameter subsampling_reps must be non-negative integer!")

    if isinstance(group_index_source_for_loss_calc, str):
        group_index_source_for_loss_calc = group_index_source_for_loss_calc.strip().lower()
        if group_index_source_for_loss_calc not in [
            "estimate_from_trace",
            "measurement_parameter",
        ]:
            raise ValueError('Group index source must be either "estimate_from_trace" or "measurement_parameter"!')
    elif type(group_index_source_for_loss_calc) is float:
        if group_index_source_for_loss_calc < 1.0:
            raise ValueError("Group index must be a float larger or equal to 1.0!")
    else:
        raise TypeError("Parameter group_index_source_for_loss_calc must be either a float or a str.")

    if (dut_length_m is not None) and (dut_length_m <= 0.0):
        raise ValueError("Parameter dut_length_m cannot be non-positive.")

    #
    # pre-processing
    #
    measurement = models.Measurement.query.get(measurement_id)

    if measurement.type != "OBR Trace":
        raise ValueError('Measurement is not of type "OBR Trace" - cannot continue.')

    measurement_data = measurement_to_dataframe(measurement)

    # check if data is complete
    for colname in ["Amplitude (dB)", "Time (ns)"]:
        if colname not in measurement_data:
            raise ValueError(f"Measurement data does not contain column with name {colname:s}. Data check failed.")

    # load DUT length information from cell metadata, if available
    if dut_length_m is not None:
        physical_dut_length_m = dut_length_m
    else:
        try:
            physical_dut_length_m = get_length_analysis_key_from_cell_meta(measurement=measurement)
        except ValueError:
            meta["warnings"]["unknown_dut_length"] = (
                "Could not find length analysis_key in metadata. Group index estimation will not be done."
            )

    #
    # run
    #

    data_x = measurement_data["Time (ns)"].to_numpy()
    data_y = measurement_data["Amplitude (dB)"].to_numpy()

    #
    # identify DUT within trace, find group index
    #

    # the lower bound of the DUT length tells us how far apart the reflection peaks must be
    dx_ns = np.diff(data_x)[0]
    h_min_dist_samples = int(np.ceil(time_within_dut_lower_bound_ns / dx_ns))

    if np.max(data_y) < coupler_min_reflection_dB:
        raise ValueError(
            "Minimum coupler reflection is larger than highest data point in trace. No peak "
            "can be detected and analysis is not able to determine start of DUT."
        )

    # identify start of DUT with peak finding
    peaks, _ = find_peaks(data_y, height=coupler_min_reflection_dB, distance=h_min_dist_samples)
    if len(peaks) <= start_of_dut_peak_index:
        raise ValueError(f"Peak index for start of DUT ({start_of_dut_peak_index:d}) out of range. Tune peak-finding parameters!")
    dut_start_idx = peaks[start_of_dut_peak_index]

    # identify end of DUT by either next found peak or a set time delta
    if end_of_dut_definition == "next_peak":
        if len(peaks) <= start_of_dut_peak_index + 1:
            raise ValueError(f"Peak index for end of DUT ({start_of_dut_peak_index + 1:d}) out of range. Tune peak-finding parameters!")
        dut_end_idx = peaks[start_of_dut_peak_index + 1]
    elif end_of_dut_definition == "last_peak":
        if len(peaks) == 1:
            raise ValueError("Only detected a single peak, cannot infer DUT length! Tune peak-finding parameters!")
        dut_end_idx = peaks[-1]
    else:  # end_of_dut_definition == 'time_delta'
        dut_end_idx = dut_start_idx + h_min_dist_samples

    # estimate group index based on photon flight time and known DUT length
    # this does only really make sense if the location of the peaks are measured,
    # and the DUT length is not inferred from a time delta
    time_of_photon_inside_DUT_ns = data_x[dut_end_idx] - data_x[dut_start_idx]
    if (end_of_dut_definition != "time_delta") and (physical_dut_length_m is not None):
        group_index_estimate = C0 * time_of_photon_inside_DUT_ns * 1e-9 / physical_dut_length_m
    else:
        meta["warnings"]["group_index_estimation_impossible"] = (
            "Unable to estimate group index because DUT end was not deduced from trace or because physical DUT length is unknown."  # noqa
        )
        group_index_estimate = None

    #
    # infer DUT loss per photon flight time (using Bootstrapping)
    #

    # slightly shorten analysis range within DUT to not capture broadened reflection peaks
    dut_start_analysis_idx = dut_start_idx + int(np.ceil(analysis_dead_zone_at_dut_borders_ns / dx_ns))
    dut_end_analysis_idx = dut_end_idx - int(np.ceil(analysis_dead_zone_at_dut_borders_ns / dx_ns))
    if dut_start_analysis_idx >= dut_end_analysis_idx:
        raise ValueError("Analysis dead-zone too large for DUT trace, no samples left to analyze.")

    data_x_analysis = data_x[dut_start_analysis_idx:dut_end_analysis_idx]
    data_y_analysis = data_y[dut_start_analysis_idx:dut_end_analysis_idx]
    n_samples_analysis = len(data_x_analysis)

    # apply Bootstrapping method
    dut_loss_refl_slopes = []
    for _ in range(subsampling_reps):
        random_samples = np.random.randint(0, n_samples_analysis, n_samples_analysis)
        this_pop_x = data_x_analysis[random_samples]
        this_pop_y = data_y_analysis[random_samples]

        lin_fit = linregress(x=this_pop_x, y=this_pop_y)
        dut_loss_refl_slopes.append(lin_fit.slope)

    # find group index for dB/ns to dB/m conversion
    if group_index_source_for_loss_calc == "estimate_from_trace":
        if group_index_estimate is None:
            raise ValueError("Actual group index cannot be estimated but is chosen as unit conversion source. Cannot continue.")
        group_index_unitconv = group_index_estimate
    else:
        group_index_unitconv = float(group_index_source_for_loss_calc)

    # convert units and find mean and std dev of DUT loss
    dut_loss_dB_ns = np.array(dut_loss_refl_slopes) / 2
    dut_loss_dB_m = dut_loss_dB_ns * (group_index_unitconv / C0 * 1e9)
    dut_loss_mu = np.mean(dut_loss_dB_m)
    dut_loss_sigma = np.std(dut_loss_dB_m)

    output["wg_loss_mean_dB_m"] = dut_loss_mu
    output["wg_loss_stddev_dB_m"] = dut_loss_sigma
    output["group_index_mean"] = group_index_estimate

    meta["DUT_start_ns"] = data_x[dut_start_idx]
    meta["DUT_end_ns"] = data_x[dut_end_idx]
    meta["DUT_length_ns"] = time_of_photon_inside_DUT_ns
    meta["time_resolution_ns"] = dx_ns
    meta["peaks_found_x_ns"] = str(data_x[peaks])
    meta["peaks_found_y_dB"] = str(data_y[peaks])
    meta["analysis_window_length_samples"] = n_samples_analysis
    meta["group_index_unit_conversion"] = group_index_unitconv
    meta["wg_loss_mean_dB_ns"] = np.mean(dut_loss_dB_ns)
    meta["wg_loss_stddev_dB_ns"] = np.std(dut_loss_dB_ns)

    #
    # plotting
    #

    fig, ax = plt.subplots(1, 1, figsize=(6.4, 4.8))
    ax.plot(data_x, data_y, color="C0", label="raw data")
    ax.set_xlabel("Time [ns]")
    ax.set_ylabel("Amplitude [dB]")
    ax.set_xlim(
        [
            data_x[dut_start_idx] - 2 * analysis_dead_zone_at_dut_borders_ns,
            data_x[dut_end_idx] + 2 * analysis_dead_zone_at_dut_borders_ns,
        ]
    )
    ax.set_ylim([np.min(data_y), np.max(data_y) + 15])

    # peaks all get orage x markers
    ax.plot(
        data_x[peaks],
        data_y[peaks],
        linestyle="none",
        marker="x",
        markersize=5,
        color="C1",
    )

    # mark the 'start of dut' peak with nice text
    ax.text(
        data_x[dut_start_idx],
        data_y[dut_start_idx],
        f"peak {start_of_dut_peak_index:d}",
        va="bottom",
        ha="center",
        bbox={"facecolor": "white"},
    )

    # mark the 'end of dut' peak
    if end_of_dut_definition == "next_peak":
        ax.text(
            data_x[dut_end_idx],
            data_y[dut_end_idx],
            f"peak {start_of_dut_peak_index + 1:d}",
            va="bottom",
            ha="center",
            bbox={"facecolor": "white"},
        )

    # draw group index measurement method and result
    arrow_y_level = max(data_y[dut_start_idx], data_y[dut_end_idx])
    text_x_level = (data_x[dut_start_idx] + data_x[dut_end_idx]) / 2
    if physical_dut_length_m is not None:
        dut_length_string = f"{physical_dut_length_m * 1000:.3f}mm"
    else:
        dut_length_string = "N/A"
    if dut_length_m is not None:
        length_source_str = "parameter"
    else:
        length_source_str = "analysis key"
    gi_text_annotation = (
        f"DUT length from {length_source_str:s} = {dut_length_string:s}\n"
        + f"DUT length in trace = {time_of_photon_inside_DUT_ns:.3f}ns\n"
        + f"est. group index = {(group_index_estimate or np.nan):.3f}"
    )

    ax.axvline(x=data_x[dut_start_idx], ls="--", color="k", zorder=-3)
    ax.axvline(x=data_x[dut_end_idx], ls="--", color="k", zorder=-3)
    ax.annotate(
        text="",
        xy=(data_x[dut_start_idx], arrow_y_level),
        xytext=(data_x[dut_start_idx] + time_of_photon_inside_DUT_ns, arrow_y_level),
        arrowprops=dict(arrowstyle="<->"),
    )
    ax.text(x=text_x_level, y=arrow_y_level - 1, s=gi_text_annotation, va="top", ha="center")

    # draw loss analysis method and results
    ax.plot(data_x_analysis, data_y_analysis, color="C1", label="analyzed for loss")
    ax.text(
        np.mean(data_x_analysis),
        np.mean(data_y_analysis) - 5,
        f"DUT optical loss\n$\mu$ = {dut_loss_mu:.3f}dB/m\n$\sigma$ = {dut_loss_sigma:.3f}dB/m",
        ha="center",
        multialignment="center",
        va="top",
        bbox={"facecolor": "white", "alpha": 0.7, "edgecolor": "none"},
    )

    #
    # assemble output
    #

    return AnalysisFunctionOutput(
        output=output,
        meta=meta,
        summary_plot=matplotlib_fig_to_png(fig),
        measurement_id=measurement_id,
    )
