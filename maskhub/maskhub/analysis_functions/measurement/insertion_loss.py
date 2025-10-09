import math
import matplotlib.pyplot as plt
import pandas as pd
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import get_dataframe_from_measurement
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_to_png,
)


def insertion_loss(
    measurement_id: int,
) -> AnalysisFunctionOutput:
    """
    Calculates insertion loss using the transmission optical spectrum and calibration factor

    Args:
        measurement_id (int): Maskhub Measurement ID

    Returns:
        The Analysis output given the Measurement ID.

        The required :code:`meta` fields are specified as follows:

        :code:`meta`: ::

            {
                ['state']['osm_insertion_loss_dB']:float,        # calibration OSM insertion loss(dBm)
                'laser_power_W:float,                            # laser power (w)
            }

        The output filed is the calculated insertion loss at 1560nm.

        :code:`output`: ::

            {
                'Insertion_loss_1560': float,            # calculated insertion_loss(dBm) at 1560
            }
    """
    measurement_data, metadata = get_dataframe_from_measurement(measurement_id, True)
    filtered_meta_data = _create_and_populate_metadata(metadata)
    insertion_loss_1560 = 0
    if filtered_meta_data is not None:
        final_df = _calculateinsertion_loss(measurement_data, metadata)
        closest_idx = final_df['wavelength_m'].sub(0.000001560).abs().idxmin()

        # Extract the corresponding insertion loss at 1560nm
        closest_loss = final_df.loc[closest_idx, 'insertion_loss']
        results = final_df
        insertion_loss_1560 = closest_loss
        is_bad = False
        if results.isnull().values.any():
            is_bad = True
            results.dropna(inplace=True)
        mainfig = _generate_main_figure(
            results=results,
            metadata=metadata,
        )
        return AnalysisFunctionOutput(
            output={"Insertion_loss_1560": round(float(insertion_loss_1560), 2)},
            summary_plot=matplotlib_fig_to_png(mainfig),
            meta=filtered_meta_data,
            measurement_id=measurement_id,
            is_bad=is_bad,
        )
    else:
        return None


def _calculateinsertion_loss(data: pd.DataFrame, meta_data: float) -> pd.DataFrame:
    # calculates true inerstion loss using the station insertion loss and spectrum sweep
    osm_calibrated_value = meta_data["state"]["osm_insertion_loss_dB"]
    laser_pwr = meta_data["settings"]["laser_power_W"]
    laser_pwr_dbm = 10 * math.log10(laser_pwr * 1000)
    data["insertion_loss"] = (
        data["optical_power_dBm"] + osm_calibrated_value - laser_pwr_dbm
    )
    return data


def _generate_supp_fig(results, metadata) -> dict:
    subfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("wavelength_m")
    ax.set_ylabel("insertion loss (dB)")
    ax.set_title("insertion_loss Spectrum")

    ax.scatter(results["wavelength_m"], results["insertion_loss"])

    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    plt.close()
    return subfig


def _create_and_populate_metadata(metadata):
    filtered_Meta_Data = {
        "state": {"osm_insertion_loss_dB": metadata["state"]["osm_insertion_loss_dB"]},
        "settings": {"laser_power_W": metadata["settings"]["laser_power_W"]},
    }
    return filtered_Meta_Data


def _generate_main_figure(results: pd.DataFrame, metadata: dict):
    mainfig, ax = plt.subplots(figsize=(6.4, 4.8))
    ax.set_xlabel("wavelength_m")
    ax.set_ylabel("insertion loss (dB)")
    ax.set_title("insertion_loss Spectrum")

    ax.plot(results["wavelength_m"], results["insertion_loss"])

    ax.grid(which="minor", axis="y", linestyle="--")
    ax.grid(which="major", axis="both", linestyle="-")
    return mainfig
