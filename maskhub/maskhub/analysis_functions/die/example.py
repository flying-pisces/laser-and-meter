import matplotlib
import pandas as pd
from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.die.utils import (
    get_die_run_device_group_good_measurements,
)
from maskhub.analysis_functions.measurement.utils import measurement_to_dataframe
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from matplotlib import pyplot as plt
from matplotlib.figure import Figure

matplotlib.use("agg")


def get_die_optical_power_by_io_counts(
    die_id: int,
    run_id: int = None,
    device_group_id: str = None,
    dataset_id: int = None,
    bool_kwarg: bool = False,
):
    """
    Plots the total power value count by unique optical io.

    Args:
        die_id (int): Die ID.
        run_id (int, optional): Run ID to run analysis on. Automatically added when a run is finished.
        device_group_id (str, optional): Device group name to run analysis on. Automatically added when run is finished.
        dataset_id (int, optional): Dataset ID to run analysis on.
        bool_kwarg (bool, optional): Boolean keyword argument that shows up in plot.

    Returns:
        The Analysis output given the measurement id.

        The :code:`meta` and :code:`output` fields are specified as follows:

        :code:`meta`: ::

            {
              'measurement_ids': list[int], # The measurement IDs the analysis was ran on
            }

        :code:`output`: ::

            {
              'optical_in': list[int], # list of optical in values
              'optical_out': list[int], # list of corresponding optical out values
              'optical_power_dBm': list[int], # list of total `optical_power_dBm` values for corresponding optical io
            }
    """
    if run_id and device_group_id:
        measurements = get_die_run_device_group_good_measurements(die_id, run_id, device_group_id)
    elif dataset_id:
        measurements = (
            models.Measurement.query.join(
                models.measurement_dataset_association, models.Measurement.id == models.measurement_dataset_association.c.measurement_id
            )
            .join(models.DataSet, models.measurement_dataset_association.c.data_set_id == models.DataSet.id)
            .filter(models.DataSet.id == dataset_id)
            .filter(models.Measurement.die_id == die_id)
            .all()
        )
    else:
        raise AttributeError("Example die function has no run and device group or dataset specified")

    dfs = pd.concat([measurement_to_dataframe(m) for m in measurements])
    grouped_data = dfs.groupby(["optical_in", "optical_out"]).agg({"optical_power_dBm": "count"}).reset_index()

    summary_plot = matplotlib_fig_to_png(_plot_counts_by_io(grouped_data, bool_kwarg))

    return AnalysisFunctionOutput(
        summary_plot=summary_plot,
        output=grouped_data.to_dict("list"),
        meta={"measurement_ids": [m.id for m in measurements]},
        die_id=die_id,
    )


def _plot_counts_by_io(grouped_df: pd.DataFrame, bool_kwarg: bool) -> Figure:
    fig, ax = plt.subplots()
    ax.bar(range(len(grouped_df)), grouped_df["optical_power_dBm"])

    ax.set_xticks(range(len(grouped_df)))
    ax.set_xticklabels([f"{row['optical_in']},{row['optical_out']}" for _, row in grouped_df.iterrows()])

    ax.set_title(f"Counts by IO - bool_kwargs: {bool_kwarg}")
    ax.set_ylabel("Count")
    plt.close()

    return fig
