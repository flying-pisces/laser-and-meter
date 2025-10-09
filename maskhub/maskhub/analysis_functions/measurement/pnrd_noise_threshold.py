from typing import Iterable

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import EngFormatter

from maskhub import models
from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.measurement.utils import (
    extract_common_metadata,
    measurement_to_dataframe,
    metadata_header_str,
)
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png


def _generate_fig(df, trigger_name, trig_levels):
    fig, ax = plt.subplots(figsize=(6.4, 4.8), constrained_layout=True)
    ax.set_yscale("log")
    ax.set_xlabel("Trigger level")
    ax.set_ylabel("False counts (CPS)")
    ax.xaxis.set_major_formatter(EngFormatter("V"))
    ax.fill_between(df[trigger_name], df.count_rate_measured_cps)
    for level in trig_levels:
        ax.axvline(level, color="r", linestyle="--")
    min_trig_with_cps = df[df.count_rate_measured_cps > 0][trigger_name].min()
    max_trig_with_cps = df[df.count_rate_measured_cps > 0][trigger_name].max()
    ax.set_xlim(
        left=min_trig_with_cps,
        right=max([max_trig_with_cps] + trig_levels) + np.diff(df[trigger_name].values)[-1],
    )
    plt.close(fig)
    return fig


def pnrd_noise_threshold(
    measurement_id: int, target_false_count_rates: Iterable[float] = [0.1]
) -> AnalysisFunctionOutput:
    """
    Pick trigger thresholds from count rate measurements on PNRDs.

    Measurement should measure count rate as a function of trigger level at zero bias and with the laser turned off.
    To pick a trigger threshold, only thresholds higher than that which gives the maximum count rate are considered.
    This removes errors from weird effects where thresholds near 0 give fewer counts.  Thresholds returned are the first
    threshold for which the count rate decreases to a rate below the target count rates.

    Args:
        measurement_id:
        target_false_count_rates (List[float]): Highest count rates allowed.

    Returns:
        The Analysis output given the measurement id.

        The :code:`output` fields is specified as follows:

        :code:`output`: ::

            {
                "trigger_levels_V": List[float],     # thresholds needed to beat the false count rates
            }

    Owner:
        Chris Wilen (cwilen@psiquantum.com)
    """
    measurement = models.db.session.get(models.Measurement, measurement_id)
    df = measurement_to_dataframe(measurement)
    metadata = extract_common_metadata(measurement)

    trigger_name = next(name for name in ["counter_voltage_threshold",
                                          "counter_voltage_threshold_V",
                                          "scope_trigger_level_V"] if name in df.columns)
    df_ = df.groupby(["attenuation_dB", "voltage_source_V"]).get_group(
        (9999, 0)).sort_values(trigger_name) if 'attenuation_dB' in df.columns else df.copy()

    trig_max = df_[trigger_name].values[df_.count_rate_measured_cps.argmax()]
    df_right_of_max = df_[df_[trigger_name] >= trig_max]
    trig_levels = []
    right_of_max_cps = df_right_of_max.count_rate_measured_cps.values
    for fcr in target_false_count_rates:
        if np.all(right_of_max_cps > fcr):
            trig_level = np.nan
        else:
            idx_cps_below_allowed_rate = np.argmax(right_of_max_cps <= fcr)
            trig_level = df_right_of_max[trigger_name].values[idx_cps_below_allowed_rate]
        trig_levels.append(trig_level)

    mainfig = _generate_fig(df_, trigger_name, trig_levels)
    mdata_str = metadata_header_str(metadata, measurement_id)
    title = mainfig.suptitle(mdata_str, fontfamily="monospace")
    title.set_fontsize(
        title.get_fontsize() * min(1, mainfig.get_window_extent().width / title.get_window_extent().width)
    )

    return AnalysisFunctionOutput(
        output={"trigger_levels_V": trig_levels},
        summary_plot=matplotlib_fig_to_png(mainfig, layout_engine=None),
        measurement_id=measurement_id,
        meta=metadata,
    )
