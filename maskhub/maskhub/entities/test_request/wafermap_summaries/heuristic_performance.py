import pandas as pd
from maskhub import models
from maskhub.entities.test_request.wafermap_summaries.utils import (
    augment_table_with_testsite_coords,
    get_wafermap_and_error_message_if_exists,
)
import plotly.graph_objects as go
from typing import Optional


HEURISTICS_NOT_COMPUTED = "Heuristics not computed."
HEURISTICS_SUCCEEDED = "Heuristics succeeded."
HEURISTICS_FAILED = "Heuristics failed."


def get_heuristic_wafermap_summary_plot(test_request_id: int) -> dict:
    testsite_coords, message = get_wafermap_and_error_message_if_exists(test_request_id)
    plot_data = []
    wafer_aggregated_summary = []

    test_request_heuristic_base_table = _get_heuristic_base_table_for_test_request(test_request_id)
    if test_request_heuristic_base_table.empty:
        message = "No measurements found for the test request."
    else:
        run_wafer_device_die_df = _get_run_wafer_device_die_aggregated_df(test_request_heuristic_base_table)
        wafer_die_heuristic_performance_df = _get_across_run_per_wafer_die_aggregated_df(run_wafer_device_die_df)
        wafer_die_heuristic_performance_df["measured"] = True
        augmentd_final_heuristic_table_with_testsite_coords = augment_table_with_testsite_coords(
            testsite_coords, wafer_die_heuristic_performance_df
        )
        plot_data, wafer_aggregated_summary = _get_heuristic_performance_wafermap_summary_plot_data(
            test_request_id, augmentd_final_heuristic_table_with_testsite_coords
        )
    return dict(plot_data=plot_data, message=message, wafer_aggregated_summary=wafer_aggregated_summary)


def _get_heuristic_base_table_for_test_request(test_request_id: int) -> pd.DataFrame:
    base_table = (
        models.TestRequest.query.join(models.Run)
        .join(models.Measurement)
        .join(models.Device)
        .join(models.Cell)
        .join(models.Die)
        .join(models.Wafer)
        .outerjoin(models.HeuristicResult)
        .outerjoin(models.Heuristic)
        .filter(models.TestRequest.id == test_request_id)
        .with_entities(
            models.Run.id.label("run_id"),
            models.Cell.name.label("device_name"),
            models.Wafer.name.label("wafer"),
            models.Die.x,
            models.Die.y,
            models.Measurement.id.label("measurement_id"),
            models.Heuristic.name.label("heuristic_name"),
            models.HeuristicResult.id.label("heuristic_result_id"),
            models.HeuristicResult.success.label("heuristic_success"),
            models.HeuristicResult.exception.label("heuristic_exception"),
        )
        .distinct()
        .all()
    )

    return pd.DataFrame(base_table)


def _get_run_wafer_device_die_aggregated_df(base_heuristics_table: pd.DataFrame) -> pd.DataFrame:
    grouped_run_wafer_device_die_df = base_heuristics_table.groupby(["run_id", "wafer", "device_name", "x", "y"])
    aggregated_df = grouped_run_wafer_device_die_df.agg({"heuristic_success": list}).reset_index()
    aggregated_df["device_heuristic_result"] = aggregated_df.apply(lambda x: _get_heuristic_base_status(x.heuristic_success), axis=1)
    return aggregated_df.drop(columns="heuristic_success").drop_duplicates()


def _get_across_run_per_wafer_die_aggregated_df(run_wafer_device_die_table: pd.DataFrame) -> pd.DataFrame:
    grouped_wafer_device_die_df = run_wafer_device_die_table.groupby(["wafer", "x", "y", "device_name"])
    aggregated_df = grouped_wafer_device_die_df.agg({"device_heuristic_result": list}).reset_index()
    aggregated_df["final_result"] = aggregated_df.apply(
        lambda x: _get_heuristic_all_runs_aggregated_status(x.device_heuristic_result), axis=1
    )
    result_counts = (
        aggregated_df.groupby(["wafer", "x", "y"])
        .agg(
            plot_count=("final_result", lambda x: (x == HEURISTICS_SUCCEEDED).sum()),
            count_devices_heuristic_failed=("final_result", lambda x: (x == HEURISTICS_FAILED).sum()),
            count_devices_heuristic_non_computed=("final_result", lambda x: (x == HEURISTICS_NOT_COMPUTED).sum()),
        )
        .reset_index()
    )

    return result_counts


def _get_heuristic_base_status(results: list[Optional[bool]]) -> str:
    if None in results:
        return HEURISTICS_NOT_COMPUTED
    else:
        total = sum(results)
        if total == len(results):
            return HEURISTICS_SUCCEEDED
        return HEURISTICS_FAILED


def _get_heuristic_all_runs_aggregated_status(results: list[Optional[bool]]) -> str:
    if HEURISTICS_SUCCEEDED in results:
        return HEURISTICS_SUCCEEDED
    elif HEURISTICS_FAILED in results:
        return HEURISTICS_FAILED
    return HEURISTICS_NOT_COMPUTED


def _get_heuristic_performance_wafermap_summary_plot_data(
    test_request_id: int, augmented_wafer_die_heuristic_performance_table: pd.DataFrame
) -> list[dict]:
    wafer_summary_plots = []
    wafer_aggregated_summary = []
    grouped_data = augmented_wafer_die_heuristic_performance_table.groupby("wafer")

    for wafer, data in grouped_data:
        measured_data = data[data.measured == True]  # noqa
        measured_x_coords = measured_data["x"]
        measured_y_coords = measured_data["y"]
        device_succeeded_count = measured_data["plot_count"].astype(int)
        device_failed_count = measured_data["count_devices_heuristic_failed"].astype(int)
        device_non_computed_count = measured_data["count_devices_heuristic_non_computed"].astype(int)

        labels = [
            (
                f"Succeeded: {int(row['plot_count'])}<br>"
                f"Failed: {int(row['count_devices_heuristic_failed'])}<br>"
                f"Non-computed: {int(row['count_devices_heuristic_non_computed'])}</a>"
            )
            for _, row in measured_data.iterrows()
        ]

        not_measured = data[~(data.measured == False)]  # noqa
        x_coords_not_measured = not_measured["x"]
        y_coords_not_measured = not_measured["y"]

        fig = go.Figure()
        cmin = 0
        cmax = device_succeeded_count.max() if device_succeeded_count.max() else 1

        fig.add_trace(
            go.Scatter(
                x=x_coords_not_measured.values.tolist(),
                y=y_coords_not_measured.values.tolist(),
                mode="markers",
                marker=dict(size=28, color="black", symbol="square"),
                text="Not Measured",
                name="Not Measured",
            )
        )

        fig.add_trace(
            go.Scatter(
                x=measured_x_coords.values.tolist(),
                y=measured_y_coords.values.tolist(),
                mode="markers",
                marker=dict(
                    size=28,
                    color=device_succeeded_count.values.tolist(),
                    colorscale="rainbow_r",
                    showscale=True,
                    colorbar=dict(title="Count"),
                    symbol="square",
                    cmin=cmin,
                    cmax=cmax,
                ),
                name="Measured",
                text=labels,
                showlegend=False,
            )
        )

        for i, count in enumerate(device_succeeded_count.values.tolist()):
            fig.add_annotation(
                x=measured_x_coords.iloc[i],
                y=measured_y_coords.iloc[i],
                text=count,
                showarrow=False,
                font=dict(size=12, color="white", weight="bold"),
                align="center",
            )

        succeeded_device_count = device_succeeded_count.sum()
        total_device_count = device_failed_count.sum() + device_non_computed_count.sum() + succeeded_device_count
        percent_succeeded = round(succeeded_device_count / total_device_count, 4) * 100

        fig.update_layout(
            title=f"Wafer: {wafer} | {percent_succeeded}% succeeded on all dies ({succeeded_device_count} / {total_device_count})",  # noqa
            xaxis=dict(title="X Coordinate", zeroline=True, showgrid=True),
            yaxis=dict(title="Y Coordinate", zeroline=True, showgrid=True),
            plot_bgcolor="white",
            legend=dict(xanchor="auto", yanchor="auto", bordercolor="black", borderwidth=1),
        )

        wafer_summary_plots.append(fig.to_json())
        wafer_aggregated_summary.append(
            {
                "wafer": wafer,
                "percent_succeeded": percent_succeeded,
                "succeded_device_count": succeeded_device_count,
                "total_device_count": total_device_count,
            }
        )

    return wafer_summary_plots, wafer_aggregated_summary
