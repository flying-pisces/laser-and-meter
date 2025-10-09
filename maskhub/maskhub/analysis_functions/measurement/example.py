import io
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png,
)
from matplotlib import pyplot as plt
from matplotlib.figure import Figure


def device_group_column_mean(
    measurement_id: int,
    col_name: str = "",
    device_group_names: list[str] = [],
):
    """
    Gets the average of a specified column for a measurement if the measurement
    matches one of the device group names specified.

    Args:
        measurement_id: Measurement ID.
        col_name: Column to average.
        device_group_names: Device group names to run the analysis. Defaults to [].

    Returns:
        The Analysis output given the measurement id.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
                'device_id': int, # Device ID for the measurement
            }

        :code:`output`: ::

            {
                'mean': float, # Average column value
            }
    """
    if not _matches_device_group_names(measurement_id, device_group_names):
        raise LookupError(
            "Measurement is not measured on any of the specified device group names."
        )

    measurement = models.Measurement.query.get(measurement_id)
    measurement_data = measurement_to_dataframe(measurement)

    mean_value = measurement_data[col_name].mean().astype(float)
    summary_plot = matplotlib_fig_to_png(
        _plot_column_values(measurement_data[col_name])
    )
    supplementary_plots = matplotlib_fig_dict_to_png_dict(
        {"Column Histogram": _plot_column_hist(measurement_data[col_name])}
    )

    return AnalysisFunctionOutput(
        output={"mean": mean_value},
        meta={"device_id": measurement.device.id},
        summary_plot=summary_plot,
        supplementary_plots=supplementary_plots,
        measurement_id=measurement_id,
        report_contents=io.BytesIO(b"excel_contents")
    )


def _matches_device_group_names(
    measurement_id: int, device_group_names: list[str]
) -> bool:
    measurement_query = (
        models.Measurement.query.join(models.Device)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Measurement.id == measurement_id)
    )

    if device_group_names:
        measurement_query = measurement_query.filter(
            models.DeviceGroup.name.in_(device_group_names)
        )

    return True if measurement_query.one_or_none() else False


def _plot_column_values(column_data: pd.Series) -> Figure:
    fig = plt.figure(figsize=(6.4, 4.8))
    plt.plot(column_data)
    plt.title("Column Line Plot")
    plt.close()

    return fig


def _plot_column_hist(column_data: pd.Series) -> Figure:
    fig = plt.figure(figsize=(6.4, 4.8))
    plt.hist(column_data)
    plt.close()

    return fig
