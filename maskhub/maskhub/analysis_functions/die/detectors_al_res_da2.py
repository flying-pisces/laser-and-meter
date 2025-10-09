import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from scipy.stats import linregress
from maskhub import models
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.analysis_functions.format import AnalysisFunctionOutput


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


def _get_parameters(device_metadata: dict):
    """
    get the relevant params from the metadata

    Args:
        device_metadata:

    Returns:
        width_detector_um, nwLength_sq
    """

    length_Sq = device_metadata["length_Sq"]
    return length_Sq


def _get_analysis_dataframe(analysis):
    df = pd.DataFrame(analysis.output)
    measurement = models.Measurement.query.get(analysis.measurement_id)
    device_id = measurement.device.cell.name
    mask_id = measurement.device.cell.mask_id
    dm = _get_cell_metadata(device_id, mask_id)
    length_Sq = _get_parameters(dm)
    df["mask_id"] = mask_id
    df["measurement_id"] = measurement.id
    df["measurement_type_name"] = measurement.type
    df["device_id"] = device_id
    df["device_group_id"] = dm["device_group_id"]
    df["length_Sq"] = length_Sq
    return df


def _get_da1_data(analyses):
    df_list = []
    for analysis in analyses:
        df_list.append(_get_analysis_dataframe(analysis))
    return pd.concat(df_list, axis=0)


def _get_da1_analyses(dataset_id, die_x, die_y, wafer_name):
    analyses = (
        models.Analysis.query.join(
            models.Measurement, models.Analysis.measurement_id == models.Measurement.id
        )
        .join(models.Device)
        .join(
            models.device_device_group_association,
            models.Device.id == models.device_device_group_association.c.device_id,
        )
        .join(
            models.DeviceGroup,
            models.DeviceGroup.id
            == models.device_device_group_association.c.device_group_id,
        )
        .join(
            models.measurement_dataset_association,
            models.Measurement.id
            == models.measurement_dataset_association.c.measurement_id,
        )
        .join(models.Die, models.Measurement.die_id == models.Die.id)
        .join(models.Wafer, models.Die.wafer_id == models.Wafer.id)
        .filter(models.Analysis.is_bad == False)
        .filter(models.Analysis.is_latest == True)
        .filter(models.Wafer.name == wafer_name)
        .filter(models.Die.x == die_x)
        .filter(models.Die.y == die_y)
        .filter(models.measurement_dataset_association.c.data_set_id == dataset_id)
        .all()
    )
    return analyses


def _plot_and_fit(df, wafer_name, die_x, die_y):
    # Perform linear regression
    slope, intercept, _, _, _ = linregress(df["length_Sq"], df["resistance"])
    mask_id = df["mask_id"].unique()[0]
    # Create the plot
    fig, ax = plt.subplots()
    ax.scatter(df["length_Sq"], df["resistance"], label="Data points")
    ax.plot(
        df["length_Sq"],
        slope * df["length_Sq"] + intercept,
        color="red",
        label=f"R_sq: {slope:.4f}, R0: {intercept:.2f}",
    )
    ax.set_xlabel("Length in Squares")
    ax.set_ylabel("Resistance")
    ax.set_title(f"Mask: {mask_id},  Wafer : {wafer_name}, Die: {(die_x, die_y)}")
    ax.legend()
    return fig, slope, intercept


def _get_df_da2_foms(df_da1, wafer_name, die_x, die_y):
    _, slope, intercept = _plot_and_fit(df_da1, wafer_name, die_x, die_y)
    # Create a new DataFrame with slope and intercept
    results_df = pd.DataFrame({"R_sq": [slope], "R0": [intercept]})
    return results_df


def al_res_da2(
    die_id,
    die_x: int = None,
    die_y: int = None,
    dataset_id: int = None,
    wafer_name: str = "",
):
    """
    Note:
        This function does the following:
            - the input is da1 analysis of IV data augmented with device metadata. (df_da1)
            - the above data is at room temp.
            - computes resistance per square of Al (R_sq) and resistance of 0 squares (R0)

    Args:
        die_id: die id for the analysis
        dataset_id:
        die_x:
        die_y:
        die_id:
        wafer_name:

    Returns:

        The :code:`output` fields are specified as follows:

        :code:`output`: ::

            {
            'R_sq': float # resistance per square of Aluminium
            'R0': float # resistance of zero squares for Aluminium
            }
    """
    analyses = _get_da1_analyses(dataset_id, die_x, die_y, wafer_name)

    df_da1 = _get_da1_data(analyses)
    # return df_da1
    df_da2_al_res_foms = _get_df_da2_foms(df_da1, wafer_name, die_x, die_y)
    df_da2_al_res_foms["wafer_id"] = wafer_name
    df_da2_al_res_foms["die_x"] = die_x
    df_da2_al_res_foms["die_y"] = die_y
    df_da2_al_res_foms["die"] = list(
        zip(df_da2_al_res_foms["die_x"], df_da2_al_res_foms["die_y"])
    )

    fig = _plot_and_fit(df_da1, wafer_name, die_x, die_y)[0]
    output = df_da2_al_res_foms.replace(np.nan, None).to_dict("records")[0]

    return AnalysisFunctionOutput(
        output=output,
        meta={
            "analysis_ids": [analysis.id for analysis in analyses],
            "measurement_ids": [analysis.measurement_id for analysis in analyses],
        },
        summary_plot=matplotlib_fig_to_png(fig),
        supplementary_plots=None,
        die_id=die_id,
    )
