from maskhub.analysis_functions.die.utils import die_data_and_models, die_meta
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
    matplotlib_fig_dict_to_png_dict,
)
from maskhub.analysis_functions.utils.xarray import (
    polyfit,
    smoothen,
    total_power,
    select_wavelength,
)

from maskhub.analysis_functions.utils.queries import die_title

from maskhub.analysis_functions.utils.xarray_plotting import (
    plot_spectrum,
    plot_loss_spectrum_polyfit,
)

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.constants import (
    SIGNAL_WAVELENGTH_NM,
    HERALD_WAVELENGTH_NM,
    PUMP_WAVELENGTH_NM,
)

import numpy as np
import xarray as xr
import pint


def loss_cutback(
    die_id: int,
    device_ids: list[str] = [],
    device_group_id: str = "",
    smooth_polyfit_degree: int = 3,
    smooth_rolling_window_nm: float = 20,
    smooth_interpolate_na: bool = False,
    peak_removal_shift: float = 0,
    peak_removal_window_nm: float | bool = False,
    mask_name: str = None,
    run_id: int = None,
    variable: str = "n_elements",
    noise_floor_dbm: float = -70.0,
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    average_inputs: bool = True,
    num_samples: int = 21,
    confidence_interval_percentage: float = 90.0,
    loss_unit_mdb: bool = True,
    variable_length_unit: str = "m",
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    output_wavelengths_nm: list[float] = [1520, 1540, 1560, 1580],
    nan_threshold_dbm: float = -190,
    plot_markers: list[str] = ["signal", "herald"],
):
    """Loss cutback function for MaskHub

    Note:

        Here, we compute total power for a list of devices and fit
        the total power to the variable (e.g.,'n_elements' or 'length_um')
        to extract the loss. If there are multiple runs for a given device
        on the die, only the latest measurement will be used.

        *Given*:

        - :math:`P_{ij}(N, \lambda)`: detected power at output :math:`i`
          given input :math:`j` at wavelength :math:`\lambda`
          varying linearly with number of elements :math:`N`.

        Note that :math:`\lambda` varies within a measurement, while :math:`N`
        is specified via device group or a list of cell names corresponding
        to different analysis keys that specify the length or number of elements
        :math:`N`.

        *Protocol*:

        Note that the protocol begins with the same procedure as :code:`total_power_dbm`.
        That is why this is referred to as a "total power" cutback function.

        1. Find maximum between :math:`P_{ij}(N, \lambda)`
           and specified noise floor :code:`noise_floor_dbm`, and interpolate all points
           that give a power below :code:`nan_threshold_dbm`.
        2. Convert dBm to mW to get :math:`P_{ij}(N, \lambda)`.
        3. Sum up the power :math:`P(N, \lambda) = \sum_{i, j} P_{ij}(N, \lambda)`
           detected at the outputs, averaged over inputs or, if specified, separate
           along the different inputs.
        4. Convert mW back to dBm.
        5. Run a linear cutback fit of the form
           :math:`P(N, \lambda) = P_0(\lambda) + \\alpha(\lambda) N`.
           Where :math:`\\alpha` is the loss per device.
        6. Run a polynomial fit function on :math:`\\alpha(\lambda)`
           to return spectrum coefficients
           :math:`p_d, \ldots, p_1,  p_0` assuming :math:`d`
           is :code:`polyfit_degree`.


    Args:
        die_id: The die ID used to trigger the cutback function.
        device_ids: List of cellnames for the loss cutback (assumes :code:`device_group_id` param empty).
        device_group_id: Device group name (assumes :code:`device_ids` param empty).
        smooth_polyfit_degree: [OPTIONAL] If nonzero, smooth total power
            using polyfit degree before fitting. Defaults to 0.
        smooth_rolling_window_nm: [OPTIONAL] If nonzero and :code:`smooth_polyfit_degree == 0`, smooth total power
            using rolling average window in terms of nm before fitting. Defaults to 0.
        smooth_interpolate_na: [OPTIONAL] Interpolate NaN values when smoothing with linear extrapolate to edges.
            Defaults to False.
        peak_removal_shift: [OPTIONAL] Unused argument...ignore this!
        peak_removal_window_nm: [OPTIONAL] Window to remove peaks from loss measurements.
        mask_name: [OPTIONAL] Mask name (in case there are duplicates). Defaults to None.
        run_id: [OPTIONAL] Run ID (in case there are duplicates), get latest run if None. Defaults to None.
        variable: [OPTIONAL] Variable refers to cutback unit cell name. The information is extracted
            using the 'analysis_keys' specified in the manifest (e.g.,'n_elements' or 'length_um').
            Defaults to 'n_elements'.
        noise_floor_dbm: [OPTIONAL] The noise floor for measurements. Defaults to -70 dBm.
        polyfit_degree: [OPTIONAL] Polynomial fit degree for compact params. Defaults to 3.
        polyfit_window_nm: [OPTIONAL] Polynomial fit window around center wavelength.
            Defaults to 30 nm to capture herald, signal around pump center default.
        average_inputs: [OPTIONAL] Average the inputs for computing loss, if False, specify loss given each input.
            Defaults to True.
        num_samples: [OPTIONAL] Number of samples to supply for wavelengths in the loss (equal range), to go into meta.
            Defaults to 21.
        confidence_interval_percentage: [OPTIONAL] Confidence interval percentage to plot. Defaults to 95.
        loss_unit_mdb: [OPTIONAL] Loss unit in millidecibel, else decibels. Defaults to True.
        variable_length_unit: [OPTIONAL] Unit to use if variable is of the form `length_<m/cm/mm/um>`. Defaults to 'm'.
        center_wavelength_nm: [OPTIONAL] Center wavelength in nm for polyfit.
            Defaults to pump wavelength, but the definition is more flexible and can extend to other wavelengths
            if necessary (eg 775, 1310 nm).
        signal_wavelength_nm: [OPTIONAL] Signal wavelength in nm for polyfit. Defaults to signal wavelength constant.
        herald_wavelength_nm: [OPTIONAL] Herald wavelength in nm for polyfit. Defaults to herald wavelength constant.
        output_wavelengths_nm: [OPTIONAL] Wavelengths to explicitly select in output field.
            Defaults to [1520, 1540, 1560, 1580].
        plot_markers: [OPTIONAL] Markers to capture different points
            (subset of ['gc_peak', 'optimal', 'center', 'signal', 'herald']). Defaults to ['signal', 'herald'].
        nan_threshold_dbm: [OPTIONAL] Set any measurements below noise floor (typically around -200 dBm) to nan
            and interpolate those values. This is needed in scenarios where data can get "choppy" like Thor Ilots.
            Defaults to -190 dBm.

    Raises:
        ValueError: if neither or both cell names and device_group are empty.
        _RunConflictError: If there is more than one run in the cutback fit.
    Returns:
        The cutback loss for all the wavelengths if provided.

        The :code:`meta` and :code:`output` fields are specified as follows (assuming :code:`λ0` is center wavelength):

        :code:`meta`: ::

            {
                'die_xy': [int, int],             # Die XY on the wafer for the measurement.
                'polyfit_r2': float,              # R2 fit coefficient, loss cutback spectrum.
                'cutback_r2_center': float,       # R2 fit for cutback calculation @ center wavelength.
                'loss_confidence_interval': float # Loss confidence interval @ center wavelength.
                'cutback_r2_mean': float,         # R2 fit for cutback calculation.
                'device_ids': [c1...cn],          # GDS cell names in cutback sequence.
                'polyfit_degree': int             # Degree of the polyfit polynomial.
                'sampled_value': p(λ1..λn),            # Sampled values.
                'sampled_wavelength_nm': [λ1..λn],     # Sampled wavelengths given by num_samples.
                'sampled_1sigma': σ(λ1..λn),           # Loss 1 sigma (aka RMSE) uncertainty at sampled wavelengths
                'sampled_conf_interval': σ(λ1..λn)t,   # Loss conf interval at sampled wavelengths
                'sampled_r2': r2(λ1..λn),              # Sampled wavelength R2 (useful for normalized filtering)
                'measurement_ids': list[int],          # Measurement IDs for the loss cutback fit
            }

        :code:`output`: ::

            {
                'coeffs': list[float],               # polyfit coefficients for the polyfit window in loss
                'output_value': list[float],         # output loss value for the different wavelengths
                'output_wavelength_nm': list[float], # output wavelengths specified in params
                'output_1sigma': list[float],        # 1-sigma based on polynomial cutback fit at specified wavelengths
                'output_conf_interval': list[float], # confidence interval based on cutback at specified wavelengths
                'output_r2': list[float],
                'signal_value': float,          # loss @ signal photon wavelength
                'signal_wavelength_nm': float,
                'signal_1sigma': float,
                'signal_conf_interval': float,
                'signal_r2': float,
                'herald_value': float,          # loss @ herald photon wavelength
                'herald_wavelength_nm': float,
                'herald_1sigma': float,
                'herald_conf_interval': float,
                'herald_r2': float,
                'center_value': float,          # loss @ center wavelength
                'center_wavelength_nm': float,
                'center_1sigma': float,
                'center_conf_interval': float,
                'center_r2': float,
                'optimal_value': float,         # loss @ optimal wavelength
                'optimal_wavelength_nm': float,
                'optimal_1sigma': float,
                'optimal_conf_interval': float,
                'optimal_r2': float,
                'wafer_name': str,   # wafer name for the die
                'die_x': int,        # die x for the die id
                'die_y': int,        # die y for the die id
                'cutback_r2_mean': float,  # average cutback fit coeff
                'run_id': int        # run id (either in arg or pulled automatically)
                "loss_1sigma_mean":  # average loss 1-sigma across all wavelengths
                "norm_1sigma_mean":  # average (loss 1-sigma) / (mean loss) across all wavelengths
                "norm_rmse_mean":    # average rmse / mean power across all wavelengths
                "power_mean":        # power mean over all variables and wavelengths
                "loss_mean":         # average loss measured across all wavelengths (in dB / variable)
            }
    """

    dataset, die, good_measurements, good_measurement_devices = die_data_and_models(
        die_id, device_ids, device_group_id, mask_name, run_id, variable
    )

    measurement_run_ids = list(
        set([measurement.run_id for measurement in good_measurements])
    )
    if len(measurement_run_ids) > 1:
        raise _RunConflictError(
            "Got measurements from multiple runs, must specify run_id in parameters."
        )
    power, power_smooth = total_power_loss(
        dataset,
        smooth_polyfit_degree,
        smooth_rolling_window_nm,
        peak_removal_window_nm,
        noise_floor_dbm,
        average_inputs,
        nan_threshold_dbm,
        smooth_interpolate_na,
    )

    loss, loss_coeffs, loss_window, loss_polyfit, loss_title = get_loss(
        power_smooth,
        polyfit_degree,
        polyfit_window_nm,
        num_samples,
        confidence_interval_percentage,
        loss_unit_mdb,
        center_wavelength_nm,
        variable,
        variable_length_unit,
    )
    loss_no_na = loss["loss"].dropna("wavelength_nm")
    wavelengths = np.linspace(
        loss_no_na["wavelength_nm"].data[0],
        loss_no_na["wavelength_nm"].data[-1],
        num_samples,
    )

    run_id = measurement_run_ids[0]
    gc_peak_idx = power_smooth[..., 0, :].argmax("wavelength_nm")
    gc_peak_wavelength = loss["wavelength_nm"][gc_peak_idx].data.tolist()

    loss_mean_input = (
        loss["loss"].mean("input") if "input" in loss["loss"].dims else loss["loss"]
    )
    optimal_wavelength = loss.wavelength_nm[
        loss_mean_input.argmin("wavelength_nm")
    ].data.tolist()

    name_to_wavelength = {
        "optimal": optimal_wavelength,
        "signal": signal_wavelength_nm,
        "herald": herald_wavelength_nm,
        "center": center_wavelength_nm,
        "gc_peak": gc_peak_wavelength,
    }

    chosen_wavelengths = list(name_to_wavelength.values()) + output_wavelengths_nm
    wavelength_labels = list(name_to_wavelength.keys())
    wavelength_labels += [f"{w}nm" for w in output_wavelengths_nm]

    loss_1sigma = loss["coeff_sigma"].sel(degree=1)
    norm_1sigma = loss_1sigma / loss["loss"]
    norm_rmse = loss["rmse"] / np.abs(power.mean(axis=0))

    supplementary_plots = {
        "Total Power Smoothing": plot_spectrum(
            raw=power.rename("Power (dBm)"),
            processed=power_smooth,
            plot_title=die_title(
                "Total Power Smoothing (Raw vs Processed)",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
        "R2 Pearson Correlation": plot_spectrum(
            raw=loss["r2"].rename("$r^2$"),
            plot_title=die_title(
                "Pearson Correlation ($r^2$)",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
        "Total Power Intercept": plot_spectrum(
            raw=loss["intercept"].rename("Power Intercept (dBm)"),
            plot_title=die_title(
                "Total Power Intercept",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
        "loss_1sigma": plot_spectrum(
            raw=loss_1sigma.rename(f"Loss 1-Sigma (dB / {variable})"),
            plot_title=die_title(
                f"Loss 1-Sigma (dB / {variable})",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
        "norm_1sigma": plot_spectrum(
            raw=norm_1sigma.rename("Loss 1-Sigma / Loss"),
            plot_title=die_title(
                "Normalized Loss 1-Sigma (Loss 1-Sigma / Loss)",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
        "norm_rmse": plot_spectrum(
            raw=norm_rmse.rename("RMSE / Mean Power"),
            plot_title=die_title(
                "Normalized RMSE (RMSE / Mean Power)",
                die,
                good_measurement_devices,
                device_group_id,
                run_id,
            ),
        ),
    }

    if average_inputs:
        supplementary_plots["Linear Fits"] = plot_loss_spectrum_polyfit(
            raw=power_smooth.sel(wavelength_nm=chosen_wavelengths, method="nearest"),
            coeffs=loss_coeffs.sel(wavelength_nm=chosen_wavelengths, method="nearest"),
            r2=loss["r2"],
            variable=variable,
            labels=wavelength_labels,
        )

    output = _select_cutback(loss, "output", output_wavelengths_nm)
    for name, wvl in name_to_wavelength.items():
        if name != "gc_peak":
            output.update(_select_cutback(loss, name, wvl))
    possible_markers = {
        name: (w, select_wavelength(loss["loss"], w))
        for name, w in name_to_wavelength.items()
    }

    return AnalysisFunctionOutput(
        output={
            **output,
            **die_meta(die),
            "cutback_r2_mean": loss["r2"].mean().data.tolist(),
            "loss_1sigma_mean": loss_1sigma.mean().data.tolist(),
            "norm_1sigma_mean": norm_1sigma.mean().data.tolist(),
            "norm_rmse_mean": norm_rmse.mean().data.tolist(),
            "power_mean": np.abs(power.mean()).data.tolist(),
            "loss_mean": loss["loss"].mean().data.tolist(),
            "coeffs": loss_polyfit["coeffs"].data.tolist(),
            "run_id": run_id,
            "input": dataset.input.data.tolist(),
            "output": dataset.output.data.tolist(),
        },
        meta={
            "polyfit_degree": polyfit_degree,
            "polyfit_r2": loss_polyfit["r2"].data.tolist(),
            "polyfit_conf_interval_mean": loss_polyfit["conf_interval"]
            .mean()
            .data.tolist(),
            "cell_name_to_device_xy": {
                device.cell.name: (device.x, device.y)
                for device in good_measurement_devices
            },
            "measurement_ids": [measurement.id for measurement in good_measurements],
            **_select_cutback(loss, "sampled", wavelengths.tolist()),
        },
        summary_plot=matplotlib_fig_to_png(
            plot_spectrum(
                raw=loss["loss"].rename(loss_title),
                processed=xr.polyval(
                    loss_window["wavelength_nm"] - center_wavelength_nm,
                    loss_polyfit["coeffs"],
                ).rename(loss["loss"].name),
                plot_title=die_title(
                    "Loss (Cutback)",
                    die,
                    good_measurement_devices,
                    device_group_id,
                    run_id,
                ),
                confidence_interval=(
                    loss["loss"] + loss["conf_interval"][0],
                    loss["loss"] - loss["conf_interval"][0],
                ),
                conf_percentage=confidence_interval_percentage,
                markers={
                    k: v for k, v in possible_markers.items() if k in plot_markers
                },
                titles=("loss", "polyfit"),
            )
        ),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(supplementary_plots),
        die_id=die.id,
    )


class _RunConflictError(Exception):
    pass


def total_power_loss(
    dataset: xr.Dataset,
    smooth_polyfit_degree: int = 0,
    smooth_rolling_window_nm: float = 20,
    peak_removal_window: float | bool = False,
    noise_floor_dbm: float = -70.0,
    average_inputs: bool = True,
    nan_threshold_dbm: float = -190,
    smooth_interpolate_na: bool = False,
):
    dataarray = dataset["optical_power_dBm"]
    dataarray = dataarray.where(dataarray > nan_threshold_dbm)
    dataarray = dataarray.interpolate_na("wavelength_nm")

    _total_power = total_power(
        dataarray,
        noise_floor_dbm,
        input_port=None if average_inputs else dataarray.input,
    )
    return _total_power, smoothen(
        _total_power,
        smooth_rolling_window_nm,
        smooth_polyfit_degree,
        interpolate_na=smooth_interpolate_na,
        peak_removal_window=peak_removal_window,
    )


def get_loss(
    power: xr.Dataset,
    polyfit_degree: int = 3,
    polyfit_window_nm: float = 30,
    num_samples: int = 21,
    confidence_interval_percentage: float = 90.0,
    loss_unit_mdb: bool = True,
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    variable: str = "n_elements",
    variable_length_unit: str = "m",
):
    factor = 1000 if loss_unit_mdb else 1
    loss_unit = "mdB" if loss_unit_mdb else "dB"
    if variable and "length_" in variable:
        ureg = pint.UnitRegistry()
        factor /= (
            (1 * ureg.parse_units(variable.split("length_")[1]))
            .to(variable_length_unit)
            .magnitude
        )
        power = power.rename({variable: variable_length_unit})

    loss = polyfit(
        power * factor,
        degree=1,
        confidence_interval=confidence_interval_percentage / 100,
    )

    loss_cutback = xr.Dataset(
        {
            "loss": -loss["coeffs"].sel(degree=1),
            "intercept": loss["coeffs"].sel(degree=0) / factor,
            "coeff_sigma": loss["coeff_sigma"],
            "conf_interval": loss["coeff_conf_interval"],
            "r2": loss["r2"],
            "rmse": loss["rmse"],
        }
    )

    loss_window = (
        loss_cutback["loss"]
        .sel(
            wavelength_nm=slice(
                center_wavelength_nm - polyfit_window_nm / 2,
                center_wavelength_nm + polyfit_window_nm / 2,
            )
        )
        .dropna("wavelength_nm")
    )
    wavelengths = loss_cutback["wavelength_nm"]
    wavelengths = np.linspace(wavelengths.data[0], wavelengths.data[-1], num_samples)
    loss_polyfit = polyfit(
        loss_window,
        dim="wavelength_nm",
        degree=polyfit_degree,
        center=center_wavelength_nm,
    )
    loss_title = f"Loss ({loss_unit} / {power.dims[-2]})"
    return loss_cutback, loss["coeffs"] / factor, loss_window, loss_polyfit, loss_title


def _select_cutback(loss_cutback: xr.Dataset, name: str, wavelength: float):
    return {
        f"{name}_value": select_wavelength(loss_cutback["loss"], wavelength),
        f"{name}_wavelength_nm": wavelength,
        f"{name}_1sigma": select_wavelength(loss_cutback["coeff_sigma"], wavelength)[0],
        f"{name}_conf_interval": select_wavelength(
            loss_cutback["conf_interval"], wavelength
        )[0],
        f"{name}_r2": select_wavelength(loss_cutback["r2"], wavelength),
    }
