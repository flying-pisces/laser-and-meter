from maskhub.analysis_functions.utils.analysis_keys import get_analysis_keys
from maskhub.analysis_functions.utils.constants import SIGNAL_WAVELENGTH_NM, HERALD_WAVELENGTH_NM, PUMP_WAVELENGTH_NM, C_MPS
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from scipy.interpolate import interp1d
from scipy import stats
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_dict_to_png_dict, matplotlib_fig_to_png
from scipy.stats import t


def _get_measurement_analysis_results_for_run_die_device_group(
    die_id: int, run_id: int, device_group_id: str, analysis_function_name: str
) -> models.Analysis:
    query = (
        models.Analysis.query.join(models.Measurement, models.Analysis.measurement_id == models.Measurement.id)
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Device, models.Measurement.device_id == models.Device.id)
        .join(models.Cell)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .join(models.Run, models.Measurement.run_id == models.Run.id)
        .filter(models.Die.id == die_id)
        .filter(models.Run.id == run_id)
        .filter(models.DeviceGroup.name == device_group_id)
        .filter(models.Analysis.function_name == analysis_function_name)
        .filter(models.Analysis.is_bad.is_(False))
        .filter(models.Analysis.is_latest.is_(True))
        .with_entities(
            models.Cell.name,
            models.Device.x,
            models.Device.y,
            models.Analysis.output,
            models.Analysis.meta,
            models.Analysis.id,
            models.Device.id,
            models.Analysis.measurement_id,
        )
    )
    return query.all()


def _create_cutback_loss_dataframe(
    data: dict,
    output_wavelengths_nm: list[float],
    polyfit_order: int,
    n_std_filter: int,
    r2_ring_bs: int = None,
    n_mad_filter: int = None,
    rtl_std_ring_bs: int = None,
) -> pd.DataFrame:
    extracted_data = []

    for entry in data:
        fit_transmission = np.zeros(len(output_wavelengths_nm))
        interps_r2 = np.zeros(len(output_wavelengths_nm))
        interps_std_rt = np.zeros(len(output_wavelengths_nm))

        name = entry[0]
        w0_THz = entry[4]["w0_THz"]
        roundtrip_loss = entry[4]["roundtrip_loss"]
        R2 = entry[4]["r2"]
        if "roundtrip_loss_std" in entry[4]:
            std_rt = entry[4]["roundtrip_loss_std"]
        else:
            std_rt = [0.01] * len(w0_THz)

        # Filter based on the provided thresholds
        if r2_ring_bs is not None and rtl_std_ring_bs is not None:
            filtered_w0_THz = [
                value1 for value1, value2, value3 in zip(w0_THz, R2, std_rt) if value2 > r2_ring_bs and value3 < rtl_std_ring_bs
            ]
            filtered_roundtrip_loss = [
                value1 for value1, value2, value3 in zip(roundtrip_loss, R2, std_rt) if value2 > r2_ring_bs and value3 < rtl_std_ring_bs
            ]
            filtered_r2 = [value1 for value1, value2, value3 in zip(R2, R2, std_rt) if value2 > r2_ring_bs and value3 < rtl_std_ring_bs]
            filtered_std_rt = [
                value1 for value1, value2, value3 in zip(std_rt, R2, std_rt) if value2 > r2_ring_bs and value3 < rtl_std_ring_bs
            ]

        elif r2_ring_bs is not None:  # Only r2_ring_bs is provided
            filtered_w0_THz = [value1 for value1, value2 in zip(w0_THz, R2) if value2 > r2_ring_bs]
            filtered_roundtrip_loss = [value1 for value1, value2 in zip(roundtrip_loss, R2) if value2 > r2_ring_bs]
            filtered_r2 = [value1 for value1, value2 in zip(R2, R2) if value2 > r2_ring_bs]
            filtered_std_rt = [value1 for value1, value2 in zip(std_rt, R2) if value2 > r2_ring_bs]
        elif rtl_std_ring_bs is not None:  # Only rtl_std_ring_bs is provided
            filtered_w0_THz = [value1 for value1, value3 in zip(w0_THz, std_rt) if value3 < rtl_std_ring_bs]
            filtered_roundtrip_loss = [value1 for value1, value3 in zip(roundtrip_loss, std_rt) if value3 < rtl_std_ring_bs]
            filtered_r2 = [value1 for value1, value3 in zip(R2, std_rt) if value3 < rtl_std_ring_bs]
            filtered_std_rt = [value1 for value1, value3 in zip(std_rt, std_rt) if value3 < rtl_std_ring_bs]
        else:  # Neither threshold is provided, return the original list
            filtered_w0_THz = w0_THz
            filtered_roundtrip_loss = roundtrip_loss
            filtered_r2 = R2
            filtered_std_rt = std_rt

        # filter for 0.001<RTL<1
        filtered_w0_THz_rtl = [value1 for value1, value2 in zip(filtered_w0_THz, filtered_roundtrip_loss) if 0.001 < value2 < 1]
        filtered_roundtrip_loss_rtl = [
            value1 for value1, value2 in zip(filtered_roundtrip_loss, filtered_roundtrip_loss) if 0.001 < value2 < 1
        ]
        filtered_r2_rtl = [value1 for value1, value2 in zip(filtered_r2, filtered_roundtrip_loss) if 0.001 < value2 < 1]
        filtered_std_rt_rtl = [value1 for value1, value2 in zip(filtered_std_rt, filtered_roundtrip_loss) if 0.001 < value2 < 1]

        # filter based on standard deviation
        rtl_mean = np.mean(filtered_roundtrip_loss_rtl)
        rtl_std = np.std(filtered_roundtrip_loss_rtl)
        if n_std_filter is not None:
            w0_THz_final = [
                value1
                for value1, value2 in zip(filtered_w0_THz_rtl, filtered_roundtrip_loss_rtl)
                if rtl_mean - n_std_filter * rtl_std < value2 < rtl_mean + n_std_filter * rtl_std
            ]
            rtl_final = [
                value1
                for value1, value2 in zip(filtered_roundtrip_loss_rtl, filtered_roundtrip_loss_rtl)
                if rtl_mean - n_std_filter * rtl_std < value2 < rtl_mean + n_std_filter * rtl_std
            ]
            r2_final = [
                value1
                for value1, value2 in zip(filtered_r2_rtl, filtered_roundtrip_loss_rtl)
                if rtl_mean - n_std_filter * rtl_std < value2 < rtl_mean + n_std_filter * rtl_std
            ]
            std_rt_final = [
                value1
                for value1, value2 in zip(filtered_std_rt_rtl, filtered_roundtrip_loss_rtl)
                if rtl_mean - n_std_filter * rtl_std < value2 < rtl_mean + n_std_filter * rtl_std
            ]
        else:
            w0_THz_final = filtered_w0_THz_rtl
            rtl_final = filtered_roundtrip_loss_rtl
            r2_final = filtered_r2_rtl
            std_rt_final = filtered_std_rt_rtl

        if n_mad_filter is not None:
            rtl_median = np.median(rtl_final)
            mad = np.median(np.abs(rtl_final - rtl_median)) * 1.4826  # Factor for normal distributions

            w0_THz_final2 = [value1 for value1, value2 in zip(w0_THz_final, rtl_final) if (value2 - rtl_median) / mad < n_mad_filter]
            rtl_final2 = [value1 for value1, value2 in zip(rtl_final, rtl_final) if (value2 - rtl_median) / mad < n_mad_filter]
            r2_final2 = [value1 for value1, value2 in zip(r2_final, rtl_final) if (value2 - rtl_median) / mad < n_mad_filter]
            std_rt_final2 = [value1 for value1, value2 in zip(std_rt_final, rtl_final) if (value2 - rtl_median) / mad < n_mad_filter]
        else:
            w0_THz_final2 = w0_THz_final
            rtl_final2 = rtl_final
            r2_final2 = r2_final
            std_rt_final2 = std_rt_final
        if len(rtl_final2):  # Edge case encountered by Koen
            wl = (C_MPS * 10**-3 / np.array(w0_THz_final2)).tolist()

            # Perform a nth-order polynomial fit
            transmission = [1 - x for x in rtl_final2]
            coefficients = np.polyfit(wl, np.log(transmission), polyfit_order)
            poly_fit = np.poly1d(coefficients)
            # Generate a range of values for plotting the polynomial fit
            wl_fit = np.linspace(min(wl), max(wl), 200)
            ln_transmission_fit = poly_fit(wl_fit)

            # interp_func_rt_loss = interp1d(wl, filtered_roundtrip_loss, kind='linear', fill_value='extrapolate')
            interp_func_r2 = interp1d(wl, r2_final2, kind="linear", fill_value="extrapolate")
            interp_func_std_rt = interp1d(wl, std_rt_final2, kind="linear", fill_value="extrapolate")

            for ind_wls in range(len(output_wavelengths_nm)):
                fit_transmission[ind_wls] = poly_fit(output_wavelengths_nm[ind_wls])
                interps_r2[ind_wls] = interp_func_r2(output_wavelengths_nm[ind_wls])
                interps_std_rt[ind_wls] = interp_func_std_rt(output_wavelengths_nm[ind_wls])
            interps_r2_f = [float(min(x, 1)) for x in interps_r2]
            extracted_data.append(
                (
                    name,
                    wl,
                    rtl_final2,
                    transmission,
                    polyfit_order,
                    n_std_filter,
                    n_mad_filter,
                    r2_ring_bs,
                    rtl_std_ring_bs,
                    coefficients.tolist(),
                    wl_fit.tolist(),
                    ln_transmission_fit.tolist(),
                    output_wavelengths_nm,
                    fit_transmission.tolist(),
                    interps_r2_f,
                    interps_std_rt.tolist(),
                )
            )
    df = pd.DataFrame(
        extracted_data,
        columns=[
            "names",
            "wavelengths",
            "rtl",
            "transmission",
            "polyfit_order",
            "n_std_filter",
            "n_mad_filter",
            "r2_ring_bs",
            "rtl_std_ring_bs",
            "coefficients_fit",
            "wl_fit",
            "ln_transmission_fit",
            "output_wavelengths_nm",
            "ln_transmission_output",
            "R2_output",
            "roundtrip_loss_std",
        ],
    )
    return df


def _plot_racetrack_data(
    racetrack_data: pd.DataFrame,
    order: list[str],
    signal_wavelength_nm: float = 1560.606236335242,
    herald_wavelength_nm: float = 1547.715322663913,
    alpha_sin_correction_dB_m: float | None = None,
    loaded_lengths_um: np.ndarray = None,
):
    fig = plt.figure(figsize=(13, 4.8))
    colors = plt.cm.viridis(np.linspace(0, 1, len(order)))
    for ind, label in enumerate(order):
        data = racetrack_data[racetrack_data["names"].str.contains(label)]
        wavelengths = np.array(data["wavelengths"])[0]
        transmission = np.array(data["transmission"])[0]
        wavelengths_fit = np.array(data["wl_fit"])[0]
        ln_transmission_fit = np.array(data["ln_transmission_fit"])[0]
        x = wavelengths
        x_fit = wavelengths_fit
        y0 = np.log(transmission)
        y0_fit = ln_transmission_fit
        if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
            loaded_lengths_m = np.array(loaded_lengths_um) * 1e-6
            alpha_sin_1_m = alpha_sin_correction_dB_m / (10 * np.log10(np.exp(1)))
            y = y0 + alpha_sin_1_m * loaded_lengths_m[ind]
            y_fit = y0_fit + alpha_sin_1_m * loaded_lengths_m[ind]
        else:
            y = y0
            y_fit = y0_fit
        plt.plot(x, y, ".", color=colors[ind], label=label)
        plt.plot(x_fit, y_fit, "-", color=colors[ind])

    plt.vlines(
        herald_wavelength_nm,
        min([np.log(x) for x in racetrack_data["transmission"].explode()]),
        max([np.log(x) for x in racetrack_data["transmission"].explode()]),
        linestyles="dotted",
        label="Herald",
        color="blue",
    )
    plt.vlines(
        signal_wavelength_nm,
        min([np.log(x) for x in racetrack_data["transmission"].explode()]),
        max([np.log(x) for x in racetrack_data["transmission"].explode()]),
        linestyles="dashed",
        label="Signal",
        color="black",
    )

    # Adding labels and title
    plt.xlabel("Wavelength")
    plt.ylabel("ln(1-Roundtrip Loss)")
    plt.legend(bbox_to_anchor=(1.0, 1.0), loc="upper left")
    plt.title(
        f"polyfit_order={racetrack_data['polyfit_order'][0]},"
        f" n_std={racetrack_data['n_std_filter'][0]}, n_mad={racetrack_data['n_mad_filter'][0]}"
        f", R2_ring_bs={racetrack_data['r2_ring_bs'][0]},"
        f" rtl_std_ring_bs={racetrack_data['rtl_std_ring_bs'][0]},"
    )
    if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
        plt.title(
            f"polyfit_order={racetrack_data['polyfit_order'][0]},"
            f" n_std={racetrack_data['n_std_filter'][0]}, n_mad={racetrack_data['n_mad_filter'][0]}"
            f", R2_ring_bs={racetrack_data['r2_ring_bs'][0]},"
            f" rtl_std_ring_bs={racetrack_data['rtl_std_ring_bs'][0]},"
            f" alpha_sin_correction_dB_m: {alpha_sin_correction_dB_m} dB/m"
        )
    plt.tight_layout()
    plt.grid()
    plt.close()
    # plt.savefig('fig1')  # for debug only
    # fig.savefig('_plot_racetrack_data_result')
    return fig


def _fit_cutback(variable: list[int], ln_T_values: list[float], analysis_type: str):
    coefficients = np.polyfit(variable, ln_T_values, 1)
    slope = coefficients[0]
    if analysis_type == "n_elements":
        crossing_loss = -slope * 10 / np.log(10) * 1000
    elif analysis_type == "length_um":
        crossing_loss = -slope * 10 / np.log(10) * 1e6  # because length is um
    poly_fit = np.poly1d(coefficients)
    x_fit = np.linspace(min(variable), max(variable), 20)
    y_fit = poly_fit(x_fit)
    slope, intercept, r_value, p_value, std_err = stats.linregress(variable, ln_T_values)

    return crossing_loss, x_fit, y_fit, -r_value, std_err * 1000


def _extract_ordered_outputs(df: pd.DataFrame, order: list[str], variable: list[int]):
    existing_names = df["names"].tolist()
    filtered_order = [name for name in order if name in existing_names]
    removed_indices = [i for i, name in enumerate(order) if name not in existing_names]
    filtered_variable = [val for i, val in enumerate(variable) if i not in removed_indices]
    # Get unique output wavelengths
    output_wavelengths_nm = df["output_wavelengths_nm"].iloc[0]
    # Initialize dictionary to store results
    result_dict = {wl: [] for wl in output_wavelengths_nm}
    # Iterate over each wavelength
    for wl_index, wl in enumerate(output_wavelengths_nm):
        # For each row in the DataFrame
        for name in filtered_order:
            # Find the corresponding row
            row = df[df["names"].str.contains(name)].iloc[0]
            # Append the output loss value to the respective wavelength list in result_dict
            result_dict[wl].append(float(row["ln_transmission_output"][wl_index]))
    result_dict["polyfit_order"] = df["polyfit_order"][0]
    result_dict["n_std_filter"] = df["n_std_filter"][0]
    result_dict["n_mad_filter"] = df["n_mad_filter"][0]
    result_dict["r2_ring_bs"] = df["r2_ring_bs"][0]
    result_dict["rtl_std_ring_bs"] = df["rtl_std_ring_bs"][0]
    result_dict["filtered_order"] = filtered_order
    result_dict["filtered_variable"] = filtered_variable
    return result_dict


def _plot_all_fits(
    ordered_outputs: dict, analysis_type: str, alpha_sin_correction_dB_m: float | None = None, loaded_lengths_um: np.ndarray = None
):
    filtered_variable = ordered_outputs["filtered_variable"]
    fig = plt.figure(figsize=(12, 8))
    ordered_outputs_simplified = {key: value for key, value in ordered_outputs.items() if isinstance(key, int)}
    for wl, ln_T_values in ordered_outputs_simplified.items():
        if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
            loaded_lengths_m = np.array(loaded_lengths_um) * 1e-6
            alpha_sin_1_m = alpha_sin_correction_dB_m / (10 * np.log10(np.exp(1)))
            ln_T_values = ln_T_values + alpha_sin_1_m * loaded_lengths_m

        crossing_loss, x_fit, y_fit, r2, std_err = _fit_cutback(filtered_variable, ln_T_values, analysis_type)
        plt.scatter(filtered_variable, ln_T_values)
        if analysis_type == "n_elements":
            plot_label = f"{wl:.2f}: Loss={crossing_loss:.2f}[mdB/element]"
            # plot_xlabel = 'Crossing Number'
        elif analysis_type == "length_um":
            plot_label = f"{wl:.2f}: Loss={crossing_loss:.2f}[dB/m]"
            # plot_xlabel = 'Length [um]'

        plt.plot(x_fit, y_fit, label=plot_label)

    # Adding labels and title
    plt.xlabel(analysis_type)
    plt.ylabel("ln(1-Roundtrip Loss)")
    plt.title(
        f"ln(Transmission) vs {analysis_type} with Linear Fit\n polyfit_order={ordered_outputs['polyfit_order']},"
        f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']},"
        f" R2_ring_bs={ordered_outputs['r2_ring_bs']},"
        f" rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
    )
    if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
        plt.title(
            f"ln(Transmission) vs {analysis_type} with Linear Fit\n polyfit_order={ordered_outputs['polyfit_order']},"
            f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']},"
            f" R2_ring_bs={ordered_outputs['r2_ring_bs']},"
            f" rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
            f" alpha_sin_correction_dB_m: {alpha_sin_correction_dB_m} dB/m"
        )
    plt.legend()
    plt.tight_layout()
    plt.grid()
    plt.close()
    # fig.savefig('_plot_all_fits result')
    return fig


def _common_wavelength(df: pd.DataFrame):
    common_min = max(min(row) for row in df["wavelengths"])
    common_max = min(max(row) for row in df["wavelengths"])

    min_wls = min(df["wavelengths"].explode())
    max_wls = max(df["wavelengths"].explode())
    wls = np.linspace(min_wls, max_wls, 200)

    # Final common range
    if common_min <= common_max:
        # common_range = (common_min, common_max)
        wls_common = np.linspace(common_min, common_max, 200)
    else:
        # common_range = None  # No common range found
        wls_common = None
    return wls, wls_common


def _plot_loss_vs_wavelength(
    variable: list[int],
    df: pd.DataFrame,
    analysis_type: str,
    order: list[str],
    alpha_sin_correction_dB_m: float | None = None,
    loaded_lengths_um: np.ndarray = None,
):
    wls, wls_common = _common_wavelength(df)
    df_to_order = pd.DataFrame(
        {
            "names": df["names"],
            "output_wavelengths_nm": [wls] * len(df),
            "ln_transmission_output": [None] * len(df),  # Initialize with None or empty lists
        }
    )
    # Compute ln_transmission_output
    for ind in range(len(df_to_order["names"])):
        poly_fit = np.poly1d(df["coefficients_fit"][ind])
        ln_transmission_output = poly_fit(wls)
        df_to_order.at[ind, "ln_transmission_output"] = ln_transmission_output.tolist()
    df_to_order["polyfit_order"] = df["polyfit_order"]
    df_to_order["n_std_filter"] = df["n_std_filter"]
    df_to_order["n_mad_filter"] = df["n_mad_filter"]
    df_to_order["r2_ring_bs"] = df["r2_ring_bs"]
    df_to_order["rtl_std_ring_bs"] = df["rtl_std_ring_bs"]
    ordered_outputs = _extract_ordered_outputs(df_to_order, order, variable)
    ordered_outputs_df = pd.DataFrame(ordered_outputs)
    fig = plt.figure(figsize=(12, 8))

    # Drop the rows where 'parameter' is 'polyfit_order' or 'n_std_filter'
    ordered_outputs_simplified = ordered_outputs_df.drop(
        columns=["polyfit_order", "n_std_filter", "n_mad_filter", "r2_ring_bs", "rtl_std_ring_bs", "filtered_order", "filtered_variable"]
    )
    data = []
    for wl, ln_T_values in ordered_outputs_simplified.items():
        if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
            loaded_lengths_m = np.array(loaded_lengths_um) * 1e-6
            alpha_sin_1_m = alpha_sin_correction_dB_m / (10 * np.log10(np.exp(1)))
            ln_T_values = ln_T_values + alpha_sin_1_m * loaded_lengths_m
        crossing_loss, x_fit, y_fit, r2, std_err = _fit_cutback(variable, ln_T_values, analysis_type)
        data.append({"wavelength": wl, "crossing_loss": crossing_loss})

    # Convert list of dictionaries to DataFrame
    df_results = pd.DataFrame(data)
    plt.scatter(
        df_results["wavelength"],
        df_results["crossing_loss"],
        label="Crossing Loss (Note: Values outside red line might not be reliable)",
        color="blue",
    )
    line_x = wls_common
    line_y = np.interp(line_x, df_results["wavelength"], df_results["crossing_loss"])

    plt.plot(line_x, line_y, color="red", label="Loss in the Common Range")

    plt.xlabel("Wavelength [nm]")
    if analysis_type == "n_elements":
        plt.ylabel("Loss [mdB/element]")
        plt.title(
            f"Loss [mdB/element] vs wavelength\n polyfit_order={ordered_outputs['polyfit_order']},"
            f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']}"
            f", R2_ring_bs={ordered_outputs['r2_ring_bs']}, rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
        )
        if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
            plt.title(
                f"Loss [mdB/element] vs wavelength\n polyfit_order={ordered_outputs['polyfit_order']},"
                f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']}"
                f", R2_ring_bs={ordered_outputs['r2_ring_bs']}, rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
                f" alpha_sin_correction_dB_m: {alpha_sin_correction_dB_m} dB/m"
            )

    else:
        plt.ylabel("Loss [dB/m]")
        plt.title(
            f"Loss [dB/m] vs wavelength\n polyfit_order={ordered_outputs['polyfit_order']},"
            f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']}"
            f", R2_ring_bs={ordered_outputs['r2_ring_bs']}, rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
        )
        if alpha_sin_correction_dB_m is not None and loaded_lengths_um is not None:
            plt.title(
                f"Loss [dB/m] vs wavelength\n polyfit_order={ordered_outputs['polyfit_order']},"
                f" n_std={ordered_outputs['n_std_filter']}, n_mad={ordered_outputs['n_mad_filter']}"
                f", R2_ring_bs={ordered_outputs['r2_ring_bs']}, rtl_std_ring_bs={ordered_outputs['rtl_std_ring_bs']},"
                f" alpha_sin_correction_dB_m: {alpha_sin_correction_dB_m} dB/m"
            )

    plt.legend()
    plt.tight_layout()
    plt.grid()
    plt.close()
    # plt.savefig('fig3')# for debug only
    # fig.savefig('_plot_loss_vs_wavelength_result')
    return fig


def ring_loss_cutback(
    die_id: int,
    run_id: int = None,
    device_group_id: str = "",
    polyfit_order: int = 3,
    n_std_filter: int = None,
    n_mad_filter: int = None,
    analysis_type: str = "n_elements",
    r2_ring_bs=None,
    rtl_std_ring_bs=None,
    alpha_sin_correction_dB_m: float | None = None,
    output_wavelengths_nm: list[float] = [1520, 1540, 1560, 1580],
    center_wavelength_nm: float = PUMP_WAVELENGTH_NM,
    signal_wavelength_nm: float = SIGNAL_WAVELENGTH_NM,
    herald_wavelength_nm: float = HERALD_WAVELENGTH_NM,
    confidence_level: float = 0.90,
) -> AnalysisFunctionOutput:
    """
    The main routine. Takes the loss value of the racetracks as a function of wavelength from the meta of the ring_bs
    function. Then, fits the data to extract the loss/element. This is part of maaf and it will run on a specific
    wafer, die and run.

    Args:
        die_id (int): die ID for die screening.
        run_id (int): run IDs corresponding to the wafer.
        device_group_id (str): the name of the device group.
        polyfit_order (int): the polyfit order on ln(1-roundtrip_loss) from the meta results of the ring_bs function
        n_std_filter (int): the standard deviation number of std(roundtrip_loss) to filter the outliers
        n_mad_filter (int): the median absolute deviation number of roundtrip_loss to filter the outliers
        analysis_type (str):  type of the analysis with two options, “n_elements” if it is the number of elements or
         "length_um” if um. (it is the length of the devices in device_group_id)
        r2_ring_bs (float) – filters the points where the r2 of the lorentzian fit is below this value before fitting
         them.
        rtl_std_ring_bs (float) – filters the points where the std of the roundtrip_loss is higher than this value
         before fitting them.
        alpha_sin_correction_dB_m (float | None) - if ! None, corrects the ln(transmission) values for wg1100 loss
         in fixed FSR ring DOEs
        output_wavelengths_nm (list[float]): the wavelength where we want the results for
        center_wavelength_nm: float,          # center wavelength in nm
        signal_wavelength_nm: float,          # signal wavelength in nm
        herald_wavelength_nm: float,          # herald wavelength in nm

    Returns:
        The loss cutback result for specific device_group on the die.
        The :code:`output` fields is specified as follows:
        :code:`output`: ::
            {
                "output_wavelength_nm": list[float],      # wavelengths where the cutback loss is calculated
                "device_names_in_manifest": list[str],    # device names within device_group_id in manifest
                "device_names_with_good_data": list[str], # device names within device_group_id that have good data
                "loss": list[float],                      # cutback loss values for the output wavelengths
                "r2": list[float],                        # goodness of fit for the output wavelengths
                "r2_ring_bs": list[list[float]],          # R2 of Lorentzian fit from the ring_bs function for the
                 devices in the device_group_id and output wavelengths
                "rtl_std_ring_bs": list[list[float]],     # roundtrip loss standard deviation from the ring_bs function
                 for the devices in the device_group_id and output wavelengths
                "herald_wavelength_nm": float,            # herald wavelength in nm
                "herald_loss": float,                     # cutback loss @ herald photon wavelength
                "herald_r2": float,                       # goodness of fit @ herald photon wavelengths
                "herald_loss_std_err": float,            # standard error of the cutback loss @ herald photon wavelength
                "herald_loss_ci": list[float],           # confidence interval of the cutback loss @ herald photon wavelength
                "herald_r2_ring_bs": list[float],         # R2 of Lorentzian fit from the ring_bs function @ herald
                 photon wavelengths and devices in the device_group_id
                "herald_rtl_std_ring_bs": list[float],    # roundtrip loss standard deviation from the ring_bs function
                 @ herald photon wavelengths and devices in the device_group_id
                "center_wavelength_nm": float,            # center wavelength in nm
                "center_loss": float,                     # cutback loss @ center photon wavelength
                "center_r2": float,                       # goodness of fit @ center photon wavelengths
                "center_loss_std_err": float,            # standard error of the cutback loss @ center photon wavelength
                "center_loss_ci": list[float],           # confidence interval of the cutback loss @ center photon wavelength
                "center_r2_ring_bs": list[float],         # R2 of Lorentzian fit from the ring_bs function @ center
                 photon wavelengths and devices in the device_group_id
                "center_rtl_std_ring_bs": list[float],    # roundtrip loss standard deviation from the ring_bs function
                 @ center photon wavelengths and devices in the device_group_id
                "signal_wavelength_nm": float,            # signal wavelength in nm
                "signal_loss": float,                     # cutback loss @ signal photon wavelength,
                "signal_r2": float,                       # goodness of fit @ signal photon wavelengths
                "signal_loss_std_err": float,            # standard error of the cutback loss @ signal photon wavelength
                "signal_loss_ci": list[float],           # confidence interval of the cutback loss @ signal photon wavelength
                "signal_r2_ring_bs": list[float],         # R2 of Lorentzian fit from the ring_bs function @ signal
                 photon wavelengths and devices in the device_group_id
                "signal_rtl_std_ring_bs": list[float],    # roundtrip loss standard deviation from the ring_bs function
                 @ signal photon wavelengths and devices in the device_group_id
                "minimum_wavelength_nm": float,           # minimum wavelength of all the devices in the device_group
                "maximum_wavelength_nm': float,           # maximum wavelength of all the devices in the device_group
                "minimum_common_wavelength_nm": float,    # minimum common wavelength where loss values are reliable
                 for all the devices in the device_group
                "maximum_common_wavelength_nm": float,    # maximum common wavelength where loss values are reliable
                 for all the devices in the device_group
            }

        :code:`meta`: ::

            {
                'measurement_data': pandas.dataframe,    # ring_bs analysis data of all devices in device_group
            }

    Owner:
        Behzad Khanaliloo (bkhanaliloo@psiquantum.com)
    """

    query_results = _get_measurement_analysis_results_for_run_die_device_group(
        die_id=die_id, run_id=run_id, device_group_id=device_group_id, analysis_function_name="ring_bs"
    )
    # analysis_ids = [query_results[i][0] for i in range(len(query_results))]
    cell_names = [m[0] for m in query_results]
    device_ids = [m[6] for m in query_results]
    measurement_ids = [m[7] for m in query_results]
    t_val = t.ppf(0.5 + confidence_level / 2, len(measurement_ids) - 2)

    # n_elements = [get_analysis_keys(device_id)['n_elements'] for device_id in device_ids]
    variable = [get_analysis_keys(device_id)[analysis_type] for device_id in device_ids]
    # Combine the lists using zip, sort them, and extract the sorted strings
    order = [cell_names for _, cell_names in sorted(zip(variable, cell_names))]
    variable = sorted(variable)

    # Get the wg1100 'filler' lengths from analysis keys
    if alpha_sin_correction_dB_m is not None:
        variable_1 = [get_analysis_keys(device_id)["loaded_elements"] for device_id in device_ids]
        # Need shortest DUT with longest load length, this works because variable = sorted(variable)
        loaded_lengths_um = sorted([d["waveguide_wg_W1100_length_um"] for d in variable_1], reverse=True)
    else:
        loaded_lengths_um = None
    # For herald, center and signal
    hcs_wavelengths_nm = [herald_wavelength_nm, center_wavelength_nm, signal_wavelength_nm]
    query_data_hcs = _create_cutback_loss_dataframe(
        query_results, hcs_wavelengths_nm, polyfit_order, n_std_filter, r2_ring_bs, n_mad_filter, rtl_std_ring_bs
    )
    ordered_outputs_hcs = _extract_ordered_outputs(query_data_hcs, order, variable)
    linear_fit_dict_hcs = {"wl": [], "loss": [], "r2": [], "loss_std_err": [], "loss_ci": [], "r2_ring_bs": [], "rtl_std_ring_bs": []}
    # For herald, center and signal
    for index, wl in enumerate(hcs_wavelengths_nm):
        x = ordered_outputs_hcs["filtered_variable"]
        y0 = ordered_outputs_hcs[wl]
        if alpha_sin_correction_dB_m:
            loaded_lengths_m = np.array(loaded_lengths_um) * 1e-6
            alpha_sin_1_m = alpha_sin_correction_dB_m / (10 * np.log10(np.exp(1)))
            y = y0 + alpha_sin_1_m * loaded_lengths_m
        else:
            y = y0
        crossing_loss, x_fit, y_fit, r2, std_err = _fit_cutback(x, y, analysis_type)
        linear_fit_dict_hcs["wl"].append(wl)
        linear_fit_dict_hcs["loss"].append(float(crossing_loss))
        linear_fit_dict_hcs["r2"].append(float(r2))
        linear_fit_dict_hcs["loss_std_err"].append(float(std_err))
        linear_fit_dict_hcs["loss_ci"].append(float(std_err * t_val))
        r2_temp = []
        rtl_std_temp = []
        for j in range(len(query_data_hcs)):
            r2_temp.append(query_data_hcs.iloc[j]["R2_output"][index])
            rtl_std_temp.append(query_data_hcs.iloc[j]["roundtrip_loss_std"][index])
        linear_fit_dict_hcs["r2_ring_bs"].append(r2_temp)
        linear_fit_dict_hcs["rtl_std_ring_bs"].append(rtl_std_temp)
    # For output wavelengths
    query_data = _create_cutback_loss_dataframe(
        query_results, output_wavelengths_nm, polyfit_order, n_std_filter, r2_ring_bs, n_mad_filter, rtl_std_ring_bs
    )
    ordered_outputs = _extract_ordered_outputs(query_data, order, variable)
    linear_fit_dict = {"wl": [], "loss": [], "r2": [], "r2_ring_bs": [], "rtl_std_ring_bs": []}
    # Iterate over each wavelength
    for index, wl in enumerate(output_wavelengths_nm):
        x = ordered_outputs["filtered_variable"]
        y0 = ordered_outputs[wl]
        if alpha_sin_correction_dB_m:
            loaded_lengths_m = np.array(loaded_lengths_um) * 1e-6
            alpha_sin_1_m = alpha_sin_correction_dB_m / (10 * np.log10(np.exp(1)))
            y = y0 + alpha_sin_1_m * loaded_lengths_m
        else:
            y = y0

        crossing_loss, x_fit, y_fit, r2, std_err = _fit_cutback(x, y, analysis_type)
        linear_fit_dict["wl"].append(wl)
        linear_fit_dict["loss"].append(float(crossing_loss))
        linear_fit_dict["r2"].append(float(r2))
    wls_for_output, wls_common_for_output = _common_wavelength(query_data)
    for j in range(len(query_data)):
        r2_temp = []
        rtl_std_temp = []
        for index, wl in enumerate(output_wavelengths_nm):
            r2_temp.append(query_data.iloc[j]["R2_output"][index])
            rtl_std_temp.append(query_data.iloc[j]["roundtrip_loss_std"][index])
        linear_fit_dict["r2_ring_bs"].append(r2_temp)
        linear_fit_dict["rtl_std_ring_bs"].append(rtl_std_temp)
    output = {
        "output_wavelength_nm": linear_fit_dict["wl"],
        "device_names_in_manifest": order,
        "device_names_with_good_data": ordered_outputs["filtered_order"],
        "loss": linear_fit_dict["loss"],
        "r2": linear_fit_dict["r2"],
        "r2_ring_bs": linear_fit_dict["r2_ring_bs"],
        "rtl_std_ring_bs": linear_fit_dict["rtl_std_ring_bs"],
        "herald_wavelength_nm": herald_wavelength_nm,
        "herald_loss": linear_fit_dict_hcs["loss"][0],
        "herald_r2": linear_fit_dict_hcs["r2"][0],
        "herald_loss_std_err": linear_fit_dict_hcs["loss_std_err"][0],
        "herald_loss_ci": linear_fit_dict_hcs["loss_ci"][0],
        "herald_r2_ring_bs": linear_fit_dict_hcs["r2_ring_bs"][0],
        "herald_rtl_std_ring_bs": linear_fit_dict_hcs["rtl_std_ring_bs"][0],
        "center_wavelength_nm": center_wavelength_nm,
        "center_loss": linear_fit_dict_hcs["loss"][1],
        "center_r2": linear_fit_dict_hcs["r2"][1],
        "center_loss_std_err": linear_fit_dict_hcs["loss_std_err"][1],
        "center_loss_ci": linear_fit_dict_hcs["loss_ci"][1],
        "center_r2_ring_bs": linear_fit_dict_hcs["r2_ring_bs"][1],
        "center_rtl_std_ring_bs": linear_fit_dict_hcs["rtl_std_ring_bs"][1],
        "signal_wavelength_nm": signal_wavelength_nm,
        "signal_loss": linear_fit_dict_hcs["loss"][2],
        "signal_r2": linear_fit_dict_hcs["r2"][2],
        "signal_loss_std_err": linear_fit_dict_hcs["loss_std_err"][2],
        "signal_loss_ci": linear_fit_dict_hcs["loss_ci"][2],
        "signal_r2_ring_bs": linear_fit_dict_hcs["r2_ring_bs"][2],
        "signal_rtl_std_ring_bs": linear_fit_dict_hcs["rtl_std_ring_bs"][2],
        "minimum_wavelength_nm": float(min(wls_for_output)),
        "maximum_wavelength_nm": float(max(wls_for_output)),
        "minimum_common_wavelength_nm": float(min(wls_common_for_output)),
        "maximum_common_wavelength_nm": float(max(wls_common_for_output)),
    }

    fit_all_wls = _plot_all_fits(
        ordered_outputs, analysis_type, alpha_sin_correction_dB_m=alpha_sin_correction_dB_m, loaded_lengths_um=loaded_lengths_um
    )
    ring_loss_data = _plot_racetrack_data(
        query_data,
        ordered_outputs["filtered_order"],
        signal_wavelength_nm,
        herald_wavelength_nm,
        alpha_sin_correction_dB_m,
        loaded_lengths_um,
    )
    loss_vs_wls = _plot_loss_vs_wavelength(
        ordered_outputs["filtered_variable"],
        query_data,
        analysis_type,
        ordered_outputs["filtered_order"],
        alpha_sin_correction_dB_m=alpha_sin_correction_dB_m,
        loaded_lengths_um=loaded_lengths_um,
    )
    return AnalysisFunctionOutput(
        die_id=die_id,
        output=output,
        summary_plot=matplotlib_fig_to_png(loss_vs_wls),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(
            {"ring_bs output for the cutback devices": ring_loss_data, "fit at output wavelengths": fit_all_wls}
        ),
        meta={"query_data": query_data.to_dict("list"), "measurement_ids": measurement_ids,
              "confidence_level": confidence_level},
    )


if __name__ == "__main__":
    from maskhub import create_app
    import os

    username = "readonly"
    password = "porygon"

    os.environ["MASKHUB_DB"] = f"postgresql://{username}:{password}@read.maskhub.psiquantum.com/tmdb"
    os.environ["MASKHUB_STORAGE"] = "s3://psi-tmdb"

    app = create_app()
    with app.app_context():
        for alpha_corr in [None, 25]:
            result = ring_loss_cutback(
                die_id=109193,
                run_id=39712,
                device_group_id="RACETRACK_CROSSING_STAR_PATCHED_LOSS",
                analysis_type="n_elements",
                r2_ring_bs=0.9,
                rtl_std_ring_bs=None,
                polyfit_order=3,
                n_std_filter=1,
                n_mad_filter=1,
                alpha_sin_correction_dB_m=alpha_corr,
                output_wavelengths_nm=[1520, 1540, 1560, 1580],
            )
            for ii, (k, v) in enumerate(result[0].items()):
                if ii == 0:
                    print(f"sin loss correction: {alpha_corr}")
                if k == "loss" or k == "signal_loss":
                    print(f"{k} = {v}")

        # for alpha_corr in [None, 25]:
        #     result = ring_loss_cutback(
        #         die_id=134958, run_id=63221, device_group_id="LOSS_RINGS_1100",
        #         analysis_type='length_um',
        #         r2_ring_bs=0.9, rtl_std_ring_bs=None, polyfit_order=1, n_std_filter=1, n_mad_filter=1,
        #         alpha_sin_correction_dB_m = alpha_corr,
        #         output_wavelengths_nm=[1520, 1540, 1560, 1580]
        #     )
        # for ii, (k, v) in enumerate(result[0].items()):
        #     if ii == 0:
        #         print(f'sin loss correction: {alpha_corr}')
        #     if k == 'loss' or k == "signal_loss":
        #         print(f'{k} = {v}')
