from typing import List, Optional, Tuple
import numpy as np
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput

from matplotlib import pyplot as plt

from itertools import product

import lmfit

from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.utils.queries import device_query
from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys


PSN_MEASUREMENT_TYPES = ["Optical Power and Count Rate"]


def _psn_maskhub_query(
    die_id: int,
    run_id: Optional[int] = None,
    cell_names: List[str] = [],
):
    query = (
        models.Measurement.query.join(
            models.Die, models.Die.id == models.Measurement.die_id
        )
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
        .filter(models.Measurement.is_bad.is_(False))
        .filter(models.Measurement.type.in_(PSN_MEASUREMENT_TYPES))
        .filter(models.Die.id == die_id)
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
            models.Device.id.label("device_id"),
            models.Device.x.label("device_x"),
            models.Device.y.label("device_y"),
            models.Measurement.id.label("measurement_id"),
            models.Measurement.test_meta["test_station_metadata"][
                "optical_power_align_dBm"
            ].label("optical_power_align_dBm"),
            models.Measurement.test_meta["test_conditions"]["DiConMXR"]["opt_io"].label(
                "opt_io"
            ),
            models.Measurement.test_meta["test_station_metadata"]["Channels"].label(
                "channels"
            ),
        )
    )

    query = query.filter(models.Cell.name.in_(cell_names))

    # Limit to a specific run
    query = query.filter(models.Run.id == run_id) if run_id else query

    df = pd.DataFrame(query.distinct().all())
    return df


def photostimulated_noise(
    die_id: int,
    device_group_id: Optional[str] = None,
    run_id: Optional[int] = None,
    deembed_devices: Optional[List[str]] = None,
    spectrum_deembed_device: Optional[str] = None,
    spectrum_deembed_io: Optional[Tuple[int, int]] = None,
    fixed_detector_efficiency: Optional[List[float]] = None,
    extra_l0_length: Optional[float] = None,
    mask_name: Optional[str] = None,
):
    """
    Calculate photostimulated noise (such as Raman noise) from a cutback device group.
    This function is associated with an analysis view (analysis_photostimulated_noise).

    Args:
        die_id (int): Die id.
        run_id (int, optional): Run id to restrict results to. Defaults to None.
        device_group_id (str, optional): Device group id to restrict results to. Defaults to None.
        deembed_devices (List[str], optional): List of extra deembed devices to include with device
            group. Defaults to None.
        spectrum_deembed_device (str, optional): Device name to deembed for spectrum.
            Defaults to `None`. If not `None`, look for the most recent spectrum
            for that device on the same die and use it to correct for transmission
            differences between the reference (pump) power and the noise transmission at the detector
            wavelength. If the measurement lookup fails, use any `envelope_gc` analysis
            associated with the device group, and use the polynomial fit as deembed.
        spectrum_deembed_io (Tuple[int, int], optional): Input and output to
            deembed for spectrum. Defaults to `None`. If specified IO combination is not present,
            use the first IO combo associated with the deembed_device.
        fixed_detector_efficiency (List[float], optional): Fixed detector
            efficiency for each channel. Defaults to None.
        extra_l0_length (float, optional): Extra length to add to the L0 length (cm).
            Defaults to None.
        mask_name (str, optional): Mask name to restrict results to. Defaults to None.

    Returns:
        The Analysis output.

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
                'collection': list[str]  # FWD or BWD
                'channel': list[str]  # (as defined by the measurement) commonly `sig` or `hrl`
                'direction': list[int]  # FAU input port
                'g': list[float]  # g value in units of cps/cm/mW/GHz
                'g_sigma': list[float]  # g value sigma
                'bg_noise': list[float]  # background noise
                'bg_noise_sigma': list[float]  # background noise sigma
                'bg_crosstalk': list[float]  # background crosstalk
                'bg_crosstalk_sigma': list[float]  # background crosstalk sigma
                'darkcounts': list[float]  # dark count rate
                'darkcounts_sigma': list[float]  # dark count rate sigma
                'detector_efficiency': list[float]  # detector efficiency
                'detector_efficiency_sigma': list[float]  # detector efficiency sigma
                'sig_g': float,  # average g value for signal wavelength
                'sig_g_sigma': float,  # sigma of average g value for signal wavelength
                'hrl_g': float,  # average g value for herald wavelength
                'hrl_g_sigma': float,  # sigma of average g value for herald wavelength
                'x_data': list[list[list[float, float, float]]] # Aggregated x data used for fit, for each g
                'y_data': list[list[float, float]]   # Aggregated y data used for fit, for each g
                'spectrum_correction': list[float]  # correction extracted form grating envelope
                'reduced_chi': list[float]  # reduced chi from fit for each set
            }

        The :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                'measurement_ids': list(int),   # All measurement ids associated with the FOMs
            }

    Owner:
        Bob Peterson (rpeterson@psiquantum.com)
    """

    output2 = {
        "collection": [],
        "channel": [],
        "direction": [],
        "g": [],
        "g_sigma": [],
        "bg_noise": [],
        "bg_noise_sigma": [],
        "bg_crosstalk": [],
        "bg_crosstalk_sigma": [],
        "darkcounts": [],
        "darkcounts_sigma": [],
        "detector_efficiency": [],
        "reduced_chi": [],
        "power_out": [],
        "length": [],
        "power_in": [],
        "y_data": [],
        "spectrum_correction": [],
    }
    plots = {}

    df = _get_psn_data(die_id, device_group_id, run_id, deembed_devices, mask_name)

    # Data collection and prep complete

    if deembed_devices is not None:
        deembed_df = df[df.device_name.isin(deembed_devices)]

    df = df.query("die_id == @die_id & device_group_name == @device_group_id")
    # create independent variables arrays
    extra_l0_length = extra_l0_length or 0
    length = df["length_cm"].to_numpy() + extra_l0_length
    power_in = 10 - df["total_attenuation_dB"].to_numpy()
    power_out = np.log10(df["optical_power_W"]).to_numpy() * 10 + 30
    pump_wavelength = df["wavelength_m"].iloc[0]

    # Extract wavelength dependent loss from spectrum
    spectrum_deembed = _get_latest_spectrum(
        spectrum_deembed_device=spectrum_deembed_device,
        device_group_id=device_group_id,
        die_id=die_id,
        mask_name=mask_name,
        io=spectrum_deembed_io,
    )

    df["detector_efficiency"] = df.apply(
        lambda x: _calculate_detector_label(
            x, fixed_detector_efficiency, spectrum_deembed, pump_wavelength
        )[0],
        axis=1,
    )
    df["spectrum_correction"] = df.apply(
        lambda x: _calculate_detector_label(
            x, fixed_detector_efficiency, spectrum_deembed, pump_wavelength
        )[1],
        axis=1,
    )

    fig, axes = plt.subplots()
    axes.plot(spectrum_deembed[0], 10 ** (spectrum_deembed[1] / 10) * 0.001)
    for v in df.channels.iloc[0].values():
        axes.axvline(v["wavelength"] * 1e-9)
    axes.axvline(pump_wavelength, c="r")
    axes.grid(True)

    axes.set_title("Dembedding spectrum")
    plots["spectrum_deembed"] = matplotlib_fig_to_png(fig)

    # extract all available combinations.
    COLLECTION = ["FWD", "BWD"]
    CHANNELS = ["sig", "hrl"]

    directions = df.optical_input.unique()

    for collection, channel, io in product(COLLECTION, CHANNELS, directions):
        cps_label = f"{collection}_{channel}_Hz"  # Label of measurement data column
        if cps_label not in df.columns:
            continue

        condition_label = (
            f"{collection}_{channel}_{io}"  # Unique label for the measurement.
        )
        # conditions[(collection, channel, io)] = condition_label

        output2["collection"].append(collection)
        output2["channel"].append(channel)
        output2["direction"].append(int(io))

        selection = df.optical_input == io
        cps = df[cps_label][selection].to_numpy()
        x_data = dict(
            power_out=power_out[selection],
            length=length[selection],
            power_in=power_in[selection],
        )

        params = _model_noise().make_params()
        if collection == "FWD":
            params["bg_crosstalk"].set(value=0, vary=False, min=0)
            params["bg_noise"].set(vary=True, min=0)
        elif collection == "BWD":
            params["bg_crosstalk"].set(vary=True, min=0)
            params["bg_noise"].set(value=0, vary=False, min=0)

        # extract efficiency from measurement info
        params["detector_efficiency"].vary = False
        params["detector_efficiency"].set(
            value=(df[selection]["detector_efficiency"].iloc[0])[cps_label]
        )

        params["spectrum_correction"].vary = False
        params["spectrum_correction"].set(
            value=(df[selection]["spectrum_correction"].iloc[0])[cps_label]
        )

        params["darkcounts"].set(value=50, min=0)
        params["g"].set(0, min=0)

        # Fit over deembed devices
        if do_deembed := (deembed_devices is not None) and len(deembed_devices) != 0:
            # If only one length is provided, it will just use it to estimate bg noise and dark counts.
            if len(np.unique(deembed_df["length_cm"])) == 1:
                params["g"].vary = False

            deembed_fit_result = _model_noise().fit(
                data=deembed_df[cps_label],
                power_out=np.log10(deembed_df["optical_power_W"]).to_numpy() * 10 + 30,
                length=deembed_df["length_cm"].to_numpy(),
                power_in=10 - deembed_df["total_attenuation_dB"].to_numpy(),
                params=params,
            )

            bg_crosstalk_sigma = deembed_fit_result.params["bg_crosstalk"].stderr
            bg_noise_sigma = deembed_fit_result.params["bg_noise"].stderr
            darkcounts_sigma = deembed_fit_result.params["darkcounts"].stderr

            params = deembed_fit_result.params

            params["bg_crosstalk"].set(vary=False, min=0)
            params["bg_noise"].set(vary=False, min=0)
            params["darkcounts"].set(vary=False)

        params["g"].vary = True
        fit_results = _model_noise().fit(data=cps, **x_data, params=params)
        results = {}
        for p_name, p in fit_results.params.items():
            results[p_name] = p.value
            results[f"{p_name}_sigma"] = p.stderr or 0
        del results["detector_efficiency_sigma"]
        del results["spectrum_correction_sigma"]
        results["reduced_chi"] = fit_results.redchi
        if do_deembed:
            results["bg_crosstalk_sigma"] = bg_crosstalk_sigma or 0
            results["bg_noise_sigma"] = bg_noise_sigma or 0
            results["darkcounts_sigma"] = darkcounts_sigma or 0

        [output2[k].append(float(v)) for k, v in results.items()]

        # Plot the data
        fig = _plot_raman_fit(x_data, fit_results)
        fig.get_axes()[0].set_title(
            f"Photostimulated noise\n{device_group_id} - {condition_label}\nDie {die_id} - deembed {do_deembed})"
        )
        plots[f"{collection}_{channel}_{io}"] = matplotlib_fig_to_png(fig)

        # ADD aggregated data to output to facilitate additional analysis
        output2["power_out"].append(x_data["power_out"].tolist())
        output2["length"].append(x_data["length"].tolist())
        output2["power_in"].append(x_data["power_in"].tolist())
        output2["y_data"].append(fit_results.data.tolist())

    # merge outputs to single number
    fig, axes = plt.subplots()

    for channel in CHANNELS:
        output2[f"{channel}_g"] = float(
            np.average(
                [
                    g
                    for i, g in enumerate(output2["g"])
                    if output2["channel"][i] == channel
                ]
            )
        )
        output2[f"{channel}_g_sigma"] = float(
            np.sqrt(
                np.average(
                    np.power(
                        [
                            gsigma
                            for i, gsigma in enumerate(output2["g_sigma"])
                            if output2["channel"][i] == channel
                        ],
                        2,
                    )
                )
            )
        )

        x = [
            f"{ch}_{d}_{io}"
            for d, io, ch in zip(
                output2["direction"], output2["collection"], output2["channel"]
            )
            if ch == channel
        ]
        gs = [g for g, ch in zip(output2["g"], output2["channel"]) if ch == channel]
        gsigmas = [
            gsigma
            for gsigma, ch in zip(output2["g_sigma"], output2["channel"])
            if ch == channel
        ]
        axes.errorbar(x, gs, fmt="o", yerr=gsigmas, markersize=12)

    plt.xticks(rotation=45, ha="right")
    axes.set_ylim(bottom=0)
    axes.grid()

    output_plot = matplotlib_fig_to_png(fig)

    loss_fig, loss_axes = plt.subplots()
    for io in directions:
        selection = df.optical_input == io
        x_data = dict(
            power_out=power_out[selection],
            length=length[selection],
            power_in=power_in[selection],
        )
        _plot_loss_fit(x_data, io, loss_fig)

    loss_axes.set_title(f"Optical transmission\n{device_group_id}\nDie {die_id})")
    plots["loss"] = matplotlib_fig_to_png(loss_fig)

    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output2,
        meta={
            "measurement_ids": df.measurement_id.unique().tolist(),
        },
        summary_plot=output_plot,
        supplementary_plots=plots,
    )


def _get_psn_data(
    die_id,
    device_group_id=None,
    run_id=None,
    deembed_devices=None,
    mask_name=None,
):
    core_devices = device_query(
        device_group_name=device_group_id, mask_name=mask_name
    ).all()
    cell_names = [device.cell.name for device in core_devices] + (deembed_devices or [])

    df = _psn_maskhub_query(die_id, run_id, cell_names)

    df["raw_data"] = df.apply(
        lambda x: measurement_to_dataframe(x.measurement_id), axis=1
    )

    df["length_cm"] = df.apply(
        lambda x: get_analysis_keys(x.device_id)["length_cm"], axis=1
    )

    df = _expand_raw_data(df)
    return df


def _calculate_detector_label(
    row, fixed_detector_efficiency, spectrum_deembed, pump_wavelength
):
    detector_efficiency = {}
    spectrum_correction = {}
    for detector, info in row.channels.items():
        collection = "FWD" if info["FAU_channel"] == row.optical_output else "BWD"
        if fixed_detector_efficiency is not None:
            det_eff = fixed_detector_efficiency[
                int(detector.split("_")[-1]) - 1
            ]  # 1-indexed
        else:
            det_eff = info["eff_cal"]

        spectrum_correction[f"{collection}_{info['photon_type']}_Hz"] = (
            _extract_correction_from_spectrum(
                wavelengths=spectrum_deembed[0],
                power_dB=spectrum_deembed[1],
                pump_wl=pump_wavelength,
                target_wl=info["wavelength"] * 1e-9,
                target_bandwith=info.get("bandwidth", 0.8) * 1e-9,
            )
        )

        detector_efficiency[f"{collection}_{info['photon_type']}_Hz"] = det_eff
    return detector_efficiency, spectrum_correction


def _get_latest_spectrum(
    spectrum_deembed_device, device_group_id, die_id, mask_name, io, N=3000
):
    wavelengths = np.linspace(1540e-9, 1570e-9, N)
    # First see if there is a spectrum associated with the same die-device.
    if spectrum_deembed_device:
        query = (
            models.Measurement.query.join(
                models.Die, models.Die.id == models.Measurement.die_id
            )
            .join(models.Device, models.Device.id == models.Measurement.device_id)
            .join(models.Cell, models.Cell.id == models.Device.cell_id)
            .join(models.Mask, models.Mask.id == models.Cell.mask_id)
            .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
            .filter(models.Measurement.is_bad.is_(False))
            .filter(models.Die.id == die_id)
            .filter(models.Cell.name == spectrum_deembed_device)
            .filter(models.Measurement.type == "Spectrum")
        )
        query = query.filter(models.Mask.name == mask_name) if mask_name else query
        measurements = (
            query.distinct()
            .order_by(models.Measurement.timestamp.desc())
            .limit(1)
            .all()
        )

        # Work with the most recent spectrum
        if len(measurements) > 0:
            spectra = measurement_to_dataframe(measurements[0]).groupby(
                ["optical_in", "optical_out"]
            )
            if io not in spectra.groups:
                io = list(spectra.groups)[0]  # Get the first one
            spectrum_data = spectra.get_group(io)
            return spectrum_data["wavelength_m"].to_numpy(), spectrum_data[
                "optical_power_dBm"
            ].to_numpy()

        # If there's not a spectrum, find an envelope_gc analysis
        query = (
            models.Analysis.query.join(
                models.Measurement,
                models.Measurement.id == models.Analysis.measurement_id,
            )
            .join(models.Die, models.Die.id == models.Measurement.die_id)
            .join(models.Device, models.Device.id == models.Measurement.device_id)
            .join(models.Cell, models.Cell.id == models.Device.cell_id)
            .join(models.Mask, models.Mask.id == models.Cell.mask_id)
            .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
            .join(
                models.device_device_group_association,
                models.device_device_group_association.c.device_id == models.Device.id,
            )
            .join(
                models.DeviceGroup,
                models.device_device_group_association.c.device_group_id
                == models.DeviceGroup.id,
            )
            .filter(models.Die.id == die_id)
            .filter(models.DeviceGroup.name == device_group_id)
            .filter(models.Analysis.function_name == "envelope_gc")
        )
        query = query.filter(models.Mask.name == mask_name) if mask_name else query
        analyses = (
            query.distinct().order_by(models.Analysis.timestamp.desc()).limit(1).all()
        )

        if len(analyses) > 0:
            spectrum = np.poly1d(analyses[0].output["poly_coeffs"][0])(wavelengths)
            return wavelengths, spectrum

        # Neither a spectrum nor a envelope_gc analysis was found
        raise ValueError("No spectrum or envelope_gc found for deembed device")

    # Otherwise return flat spectrum
    else:
        return wavelengths, np.zeros(N)


def _model_loss():
    return lmfit.Model(_function_loss, independent_vars=["length", "power_in"])


def _model_noise():
    return lmfit.Model(
        _function_noise_f, independent_vars=["length", "power_in", "power_out"]
    )


def _expand_raw_data(df):
    expanded = []
    for _, row in df.iterrows():
        inner = row["raw_data"]
        for col in set(df.columns) - {"raw_data"}:
            if isinstance(row[col], dict):
                inner[col] = [row[col]]
            else:
                inner[col] = row[col]
        expanded.append(inner)
    return pd.concat(expanded, ignore_index=True)


def _function_loss(length, power_in, fix_loss=37, loss=0.377, p0=0):
    power_out = np.log10(10 ** ((power_in - loss * length - fix_loss) / 10) + p0) * 10
    return power_out


def _function_noise_f(
    length,
    power_in,
    power_out,
    g=10,
    bg_noise=650,
    bg_crosstalk=0,
    darkcounts=50,
    detector_efficiency=0.2,
    spectrum_correction=1,
):
    bw = 100  # GHz
    cps = (
        (
            bg_crosstalk * 10 ** (power_in / 10)
            + (bg_noise + g * length) * 10 ** (power_out / 10)
        )
        * bw
    ) * detector_efficiency * spectrum_correction + darkcounts
    return cps


def _extract_correction_from_spectrum(
    wavelengths, power_dB, pump_wl, target_wl, target_bandwith=0.8e-9
) -> float:
    reference_bandwidth = 0.030e-9  # Just to avoid pointlike selection
    pump_power = np.average(
        10 ** (power_dB / 10)[np.abs(wavelengths - pump_wl) < reference_bandwidth]
    )
    target_power = np.average(
        10 ** (power_dB / 10)[np.abs(wavelengths - target_wl) < target_bandwith]
    )
    return np.sqrt(
        target_power / pump_power
    )  # Include only the output coupler, not the input.


def _plot_raman_fit(x, fit_result):
    y = fit_result.data

    fig, axes = plt.subplots()

    fit_result.data[0]
    axes.plot(
        x["length"], y, "o", ms=3, label="CPS"
    )  # , mode = "markers", marker_color = x["power_in"])
    axes.plot(
        x["length"] + 1,
        fit_result.eval(
            length=x["length"] + 0.1,
            power_in=x["power_in"],
            power_out=x["power_out"],
        ),
        "k*",
        label="Expected CPS (for measured losses)",
    )

    losses = _model_loss().fit(
        data=x["power_out"], length=x["length"], power_in=x["power_in"]
    )

    x_length_fit = np.linspace(0, max(x["length"]) * 1.2)
    for p_in in np.unique(x["power_in"]):
        x_power_out_fit = losses.eval(length=x_length_fit, power_in=p_in)
        y_fit = fit_result.eval(
            length=x_length_fit, power_in=p_in, power_out=x_power_out_fit
        )
        axes.plot(
            x_length_fit,
            y_fit,
            "--",
            label=f"Power In {p_in} dB for ({100*losses.params['loss']:.1f} db/m)",
        )  # , mode = "lines", marker_color = p_in)

    axes.grid()
    axes.set_xlabel("Physical length (cm)")
    axes.set_ylabel("Detected Countrates")
    axes.legend()
    try:
        axes.annotate(
            "\n".join(
                [
                    f"g              = {fit_result.params['g'].value:.2f} +/- {fit_result.params['g'].stderr:.2f}",  # noqa: E501
                    f"noise       = {fit_result.params['bg_noise'].value:.2f} +/- {fit_result.params['bg_noise'].stderr:.2f}",  # noqa: E501
                    f"crosstalk = {fit_result.params['bg_crosstalk'].value:.2f} +/- {fit_result.params['bg_crosstalk'].stderr:.2f}",  # noqa: E501
                    f"d.e. (over 100GHz) = {fit_result.params['detector_efficiency'].value:.2f}",
                ]
            ),
            xy=[0.4, 0.3],
            xycoords="axes fraction",
            bbox={"color": "white", "ls": "-", "ec": "black"},
        )
    except TypeError:
        # skip if fit results return NaN
        pass
    axes.semilogy()
    return fig


def _plot_loss_fit(x, io, fig=None):
    losses = _model_loss().fit(
        data=x["power_out"], length=x["length"], power_in=x["power_in"]
    )
    x_length_fit = np.linspace(0, max(x["length"]) * 1.2)

    if fig is None:
        fig, axes = plt.subplots()
    else:
        axes = fig.get_axes()[0]

    for p_in in sorted(np.unique(x["power_in"]))[-1:]:
        x = pd.DataFrame(x)
        selection = x.query(f"power_in == {p_in}")
        axes.plot(
            selection["length"], selection["power_out"], "o"
        )  # mode = "markers", marker_color = x["power_in"])

        x_power_out_fit = losses.eval(length=x_length_fit, power_in=p_in)

        axes.plot(
            x_length_fit,
            x_power_out_fit,
            label=f"Power In IO-{io} - {100*losses.params['loss'].value:.2f} db/m",
        )  # , mode = "lines", marker_color = p_in)
    #     #axes.set_ylim(min(x_power_out_fit)-3, max(x_power_out_fit)+3)

    axes.grid(True)
    axes.set_xlabel("Physical length (cm)")
    axes.set_ylabel("Power Out (pump monitor)")
    axes.legend()
    return fig
