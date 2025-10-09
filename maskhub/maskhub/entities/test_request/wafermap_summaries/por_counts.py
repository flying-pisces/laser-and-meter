"""
Summarizes information from all runs within a test request at a glance through wafermap plots.
"""

import pandas as pd
import plotly.graph_objects as go
from flask import url_for
from maskhub import models
from maskhub.entities.test_request.wafermap_summaries.utils import (
    augment_table_with_testsite_coords,
    get_wafermap_and_error_message_if_exists
)


def get_por_wafermap_summary_plot(test_request_id: int) -> dict:
    testsite_coords, message = get_wafermap_and_error_message_if_exists(test_request_id)
    plot_data = []

    por_measurement_count_df = _get_por_measurement_count_per_die_coord_df(test_request_id)
    if por_measurement_count_df.empty:
        message = "No measurements found for the test request."
    else:
        augmented_por_df = augment_table_with_testsite_coords(testsite_coords, por_measurement_count_df)
        plot_data = _get_por_wafermap_summary_plot_data(test_request_id, augmented_por_df)
    return dict(plot_data=plot_data, message=message)


def _get_por_measurement_count_per_die_coord_df(test_request_id: int) -> pd.DataFrame:
    measurements = (
        models.Measurement.query
        .join(models.Die)
        .join(models.Wafer)
        .join(models.Run)
        .join(models.TestRequest)
        .filter(models.TestRequest.id == test_request_id)
        .with_entities(models.Measurement.id, models.Measurement.is_por, models.Die.x, models.Die.y, models.Wafer.name)
        .all()
    )
    if measurements:
        flat_measurements_df = pd.DataFrame(measurements, columns=['id', 'is_por', 'x', 'y', 'wafer'])
        aggregated_df = (
            flat_measurements_df.groupby(['x', 'y', 'wafer'])
            .agg(plot_count=('is_por', lambda x: x.sum()))
            .reset_index()
        )
        aggregated_df["measured"] = True

        return aggregated_df

    return pd.DataFrame(columns=['x', 'y', 'wafer', 'plot_count', 'measured'])


def _get_por_wafermap_summary_plot_data(
    test_request_id: int,
    augmented_por_measurement_count_df: pd.DataFrame
) -> list[dict]:
    wafer_summary_plots = []
    grouped_data = augmented_por_measurement_count_df.groupby('wafer')

    for wafer, data in grouped_data:
        por_data = data[data.measured == True] # noqa
        por_x_coords = por_data["x"]
        por_y_coords = por_data["y"]
        por_counts = por_data["plot_count"].astype(int)

        not_measured = data[~(data.measured == False)] # noqa
        x_coords_not_measured = not_measured["x"]
        y_coords_not_measured = not_measured["y"]

        labels = [
            f'<a href="{url_for("frontend.measurement_search", search=_get_search_string(row, test_request_id))}">'
            f'<b style="color: white;">Count: {int(row["plot_count"])}</b></a>'
            for _, row in por_data.iterrows()
        ]

        fig = go.Figure()
        cmin = 0
        cmax = por_counts.max() if por_counts.max() else 1

        fig.add_trace(
            go.Scatter(
                x=x_coords_not_measured.values.tolist(),
                y=y_coords_not_measured.values.tolist(),
                mode="markers",
                marker=dict(
                    size=28,
                    color="black",
                    symbol="square"
                ),
                text="Not Measured",
                name="Not Measured"
            )
        )

        fig.add_trace(
            go.Scatter(
                x=por_x_coords.values.tolist(),
                y=por_y_coords.values.tolist(),
                mode="markers",
                marker=dict(
                    size=28,
                    color=por_counts.values.tolist(),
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

        for i, count in enumerate(por_counts.values.tolist()):
            fig.add_annotation(
                x=por_x_coords.iloc[i],
                y=por_y_coords.iloc[i],
                text=count,
                showarrow=False,
                font=dict(size=12, color="white", weight="bold"),
                align="center"
            )

        fig.update_layout(
            title=f'Wafer: {wafer} | Total POR Measurements on all dies: {por_counts.sum()}',
            xaxis=dict(title="X Coordinate", zeroline=True, showgrid=True),
            yaxis=dict(title="Y Coordinate", zeroline=True, showgrid=True),
            plot_bgcolor="white",
            legend=dict(
                xanchor="auto",
                yanchor="auto",
                bordercolor="black",
                borderwidth=1
            ),
        )

        wafer_summary_plots.append(fig.to_json())
    return wafer_summary_plots


def _get_search_string(row: pd.Series, test_request_id: int) -> str:
    return f'testrequest:{test_request_id} wafer.name:"{row.wafer}" die.x:{int(row.x)} die.y:{int(row.y)} is_por:true'
