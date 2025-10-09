import pandas as pd
import ast
import numpy as np
from scipy.interpolate import interp1d
from matplotlib import pyplot as plt
from maskhub import models
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def _get_cell_metadata(device_id: str, mask_id: int):
    """
    device dimension metadata

    Args:
        device_id:
        mask_id:

    Returns:
        cell metadata
    """
    cell = (
        models.Cell.query.join(models.Mask)
        .filter(models.Mask.id == mask_id)
        .filter(models.Cell.name == device_id)
        .one()
    )
    return cell.meta


def _get_abs(df):
    # Subset GC: optical_in is 0 and optical_out is 3, transmission thru only GC
    subset_GC = df[(df["optical_in"] == 0) & (df["optical_out"] == 3)]

    # Subset B: optical_in is 1 and optical_out is 2, , transmission thru GC + Wire
    subset_GCW = df[(df["optical_in"] == 1) & (df["optical_out"] == 2)]

    # Merging subsets on 'wavelength_m'
    merged_df = pd.merge(
        subset_GC, subset_GCW, on="wavelength_m", suffixes=("_GC", "_GCW")
    )

    # Subtracting 'optical_power_dBm' of B from A
    merged_df["power_difference_dBm"] = (
        merged_df["optical_power_dBm_GCW"] - merged_df["optical_power_dBm_GC"]
    )

    merged_df["trans_wire"] = 10 ** ((merged_df["power_difference_dBm"]) / 10)

    merged_df["abs_wire"] = 1 - merged_df["trans_wire"]

    # Resultant DataFrame
    result_df = merged_df[
        [
            "wavelength_m",
            "optical_power_dBm_GCW",
            "optical_power_dBm_GC",
            "power_difference_dBm",
            "trans_wire",
            "abs_wire",
        ]
    ]
    result_df["wavelength_nm"] = result_df["wavelength_m"] / 1e-9

    return result_df


def _interpolate_abs_at_wavelength(df, col_name, wavelength_nm):
    # Prepare the data
    x = df["wavelength_nm"]
    y = df[col_name]

    # Create an interpolation function
    interp_func = interp1d(x, y, kind="linear", fill_value="extrapolate")

    # Use the function to find the interpolated value at the specific wavelength
    interpolated_quantity = interp_func(wavelength_nm)

    # Convert the interpolated result to a single number if it is a single-element array
    # Check if the result is a single-element array
    if isinstance(interpolated_quantity, np.ndarray):
        if interpolated_quantity.size == 1:
            return interpolated_quantity.item()
        else:
            raise ValueError(
                "Interpolation resulted in multiple values, expected a single value."
            )
    else:
        return interpolated_quantity


def _get_figure(df, cell_meta):
    fig, ax = plt.subplots(1, 1)
    fig.set_size_inches(16, 8, forward=True)

    ax.plot(df["wavelength_nm"], df["abs_wire"] * 100)

    # Adding labels and title for clarity
    ax.set(xlabel="Wavelength (nm)", ylabel="Absorption (Wire)%")
    ax.set_title("Absorption vs. Wavelength")

    # Show the plot
    # plt.show()
    analysis_group_by = cell_meta["analysis_group_by"]

    if isinstance(analysis_group_by, str):
        try:
            analysis_group_by = ast.literal_eval(analysis_group_by)
        except (ValueError, SyntaxError):
            print("Error: 'analysis_group_by' is not a valid Python literal.")
            return fig
    analysis_group_by_str = "\n".join(
        f"{key}: {value}" for key, value in analysis_group_by.items()
    )
    legend_info = f"Split Params:\n{analysis_group_by_str}"
    ax.legend(title=legend_info)

    return fig


def analyze_absorption(measurement_id: int):
    measurement = models.Measurement.query.get(measurement_id)
    df_raw = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement)
    mdata_str = metadata_header_str(metadata, measurement_id)

    df_da1 = _get_abs(df_raw)
    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    cell_meta = _get_cell_metadata(device_id, mask_id)

    column_names = [
        "optical_power_dBm_GCW",
        "optical_power_dBm_GC",
        "power_difference_dBm",
        "trans_wire",
        "abs_wire",
    ]

    # Dictionary to hold the results
    interpolation_results = {}
    wavelength = 1550
    # Perform interpolation for each column
    for col in column_names:
        interpolation_results[col] = _interpolate_abs_at_wavelength(
            df_da1, col_name=col, wavelength_nm=wavelength
        )
        interpolation_results["wavelength_nm"] = wavelength

    mainfig = _get_figure(df_da1, cell_meta)
    for fig in [mainfig]:
        fig.suptitle(mdata_str, fontfamily="monospace")
    supplementary_plots = {}

    return AnalysisFunctionOutput(
        output=interpolation_results,
        summary_plot=matplotlib_fig_to_png(mainfig),
        measurement_id=measurement_id,
        supplementary_plots=supplementary_plots,
    )
