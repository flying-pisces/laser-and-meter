"""TBC"""

import pandas as pd
import numpy as np

from maskhub.analysis_functions.format import AnalysisFunctionOutput
from maskhub.analysis_functions.utils.plotting import (
    matplotlib_fig_dict_to_png_dict,
    matplotlib_fig_to_png
)
from maskhub.analysis_functions.wafer.screening.plotting import (
    plot_wafer_map, plot_dataframe,
    plot_device_keys
)
from maskhub.analysis_functions.wafer.screening.format_dataframes import (
    format_dataframes,
    get_screening_report_contents
)
from maskhub.analysis_functions.wafer.screening.failures import (
    identify_failures
)
from maskhub.analysis_functions.wafer.screening.binning import apply_binning
from maskhub.analysis_functions.wafer.screening.overall_ranking import (
    apply_overall_ranking
)
from maskhub.analysis_functions.wafer.screening.device_ranking import (
    apply_device_ranking
)
from maskhub.analysis_functions.wafer.screening.post_process import (
    post_process
)


def circuit_screening(
    wafer_id: int,
    run_ids: list[int] = [40351, 40836, 40830, 41937, 40418],
    subdie_name: str = "HSPS",
    overall_fom: str | None = None,
    device_infos: list[dict[str, any]] = None,
) -> AnalysisFunctionOutput:

    if device_infos is None:
        raise Exception("TODO")

    (
        dfs_multidevices,
        dfs_has_data,
        df_processed,
        df_combined
    ) = format_dataframes(wafer_id, device_infos, run_ids)

    (
        mask_filters,
        mask_filters_A,
        mask_filters_B,
        mask_filters_dict,
        filters_str
    ) = post_process(device_infos, df_processed, dfs_multidevices)

    df_rank, device_ranking_mask = apply_binning(
        mask_filters,
        mask_filters_A,
        mask_filters_B,
        df_processed
    )
    df_rank = df_rank.copy()

    apply_device_ranking(
        device_infos,
        df_processed,
        df_rank,
        device_ranking_mask
    )

    fom_name, df_rank = apply_overall_ranking(
        overall_fom,
        df_processed,
        df_rank,
        device_infos
    )

    failed_keys, supp_info, device_map = identify_failures(
        df_processed,
        mask_filters_dict
    )

    supp_info = failed_keys if any(failed_keys) else None

    # Plotting ################################################################
    # Plot wafer maps
    wafer_plots = {}

    # Plot overall ranking wafer map
    fig_ranking_overall = plot_wafer_map(
        df_rank,
        key="ranking_overall",
        supp_info=supp_info,
        filename="ranking_overall",
        title=f"Wafer: {wafer_id}, Subdie: {subdie_name}",
        show_statistics=False,
        annotate_map=device_map,
        wafer_id=wafer_id,
    )
    wafer_plots["ranking_overall"] = fig_ranking_overall

    if fom_name:
        fig_overall_fom = plot_wafer_map(
            df_rank,
            key=fom_name,
            supp_info=supp_info,
            filename=fom_name,
            title=f"wafer:{wafer_id}, subdie:{subdie_name}",
            show_statistics=False,
            annotate_map=device_map,
            wafer_id=wafer_id,
        )
        wafer_plots[fom_name] = fig_overall_fom

    # Plot data frame
    fig_dataframe = plot_dataframe(
        df_rank, filters=mask_filters_dict, wafer_id=wafer_id)
    wafer_plots["summary"] = fig_dataframe

    plot_device_keys(
        device_infos,
        mask_filters_dict,
        filters_str,
        df_rank,
        wafer_id,
        dfs_has_data,
        wafer_plots
    )

    # Return Analysis Output ##################################################
    # add all results in multi-device group
    for device_group, df in dfs_multidevices.items():
        df.reset_index(inplace=True)
        df_rank = pd.merge(df_rank, df, on=["die_x", "die_y"], how="outer")

    return AnalysisFunctionOutput(
        output={
            "df": df_rank.replace(np.nan, None).to_dict(orient="list"),
            "subdie_name": subdie_name
        },
        meta={
            "df_combined": (
                df_combined.replace(np.nan, None).to_dict(orient="list")
            )
        },
        summary_plot=matplotlib_fig_to_png(fig_ranking_overall),
        supplementary_plots=matplotlib_fig_dict_to_png_dict(wafer_plots),
        wafer_id=wafer_id,
        report_contents=get_screening_report_contents(
            df_rank,
            mask_filters_dict
        ),
    )
