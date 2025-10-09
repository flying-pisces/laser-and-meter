"""
Plotting Toolkit for measurement data.
Provides a concise set of classes for easy plotting of measurement data.
These classes can be inherited by measurement objects to gain access to
standardized tabulate and plotting methods.
"""
import io
import pandas as pd
import plotly.express as px
from dataclasses import dataclass, field
from matplotlib import cm, colors
from typing import Optional

FONT_FAMILY = "'IBM Plex Sans', 'sans-serif'"
CMAP = [colors.rgb2hex(color) for color in cm.tab10.colors]


@dataclass
class MeasurementPlot(object):
    x_col: Optional[str] = None
    y_col: Optional[str] = None
    x_name: Optional[str] = None
    y_name: Optional[str] = None
    x_units: str = ""
    y_units: str = ""
    fallback_x_col: Optional[str] = None
    fallback_y_col: Optional[str] = None
    fallback_x_name: Optional[str] = None
    fallback_y_name: Optional[str] = None
    fallback_x_units: str = ""
    fallback_y_units: str = ""
    grouping: dict[str, int] = field(default_factory=dict)
    sort_by: dict[str, bool] = field(default_factory=dict)
    filter_by: Optional[str] = None
    x_factor: float = 1
    y_factor: float = 1
    x_log_axis: bool = False
    y_log_axis: bool = False
    x_limits: Optional[tuple] = None
    y_limits: Optional[tuple] = None
    scatter: bool = False
    continuous_colorbar_column: Optional[str] = None
    continuous_colorbar_title: Optional[str] = None
    marker_column: Optional[str] = None
    marker_sequence: Optional[list[str]] = None
    axes_dict: dict = field(
        default_factory=lambda: {
            "linewidth": 1,
            "linecolor": "gray",
            "showgrid": True,
            "gridwidth": 0.1,
            "gridcolor": "#eeeeee",
            "zeroline": True,
            "zerolinewidth": 0.5,
            "zerolinecolor": "#cccccc",
            "mirror": True,
        }
    )

    def update_x_variables(self, data: pd.DataFrame):
        if self.x_col in data.columns:
            return self.x_col, self.x_name, self.x_units
        elif self.fallback_x_col in data.columns:
            return self.fallback_x_col, self.fallback_x_name, self.fallback_x_units

        raise ValueError(
            f"Could not find {self.x_col} or {self.fallback_x_col} in the data."
        )

    def update_y_variables(self, data: pd.DataFrame):
        if self.y_col in data.columns:
            return self.y_col, self.y_name, self.y_units
        elif self.fallback_y_col in data.columns:
            return self.fallback_y_col, self.fallback_y_name, self.fallback_y_units

        raise ValueError(
            f"Could not find {self.y_col} or {self.fallback_y_col} in the data."
        )

    def tabulate(self, data: pd.DataFrame) -> pd.DataFrame:
        filtered_data = data.query(self.filter_by) if self.filter_by else data
        selected_cols = set(
            [self.x_col, self.y_col, self.fallback_x_col, self.fallback_y_col]
            + list(self.sort_by)
            + list(self.grouping)
        )
        if self.continuous_colorbar_column:
            selected_cols.add(self.continuous_colorbar_column)
        if self.marker_column:
            selected_cols.add(self.marker_column)

        filtered_data = filtered_data[list(c for c in selected_cols if c in filtered_data.columns)]
        return filtered_data

    def sort(self, data: pd.DataFrame):
        relevant_sort_by = {k: v for k, v in self.sort_by.items() if k in data.columns}
        if not relevant_sort_by:
            return data

        sort_columns, asc_vals = zip(*relevant_sort_by.items())
        return data.sort_values(
            list(sort_columns), ascending=list(asc_vals), inplace=False
        )

    def group(self, data: pd.DataFrame):
        relevant_grouped_cols = {
            c: d for c, d in self.grouping.items() if c in data.columns
        }
        if not relevant_grouped_cols:
            return data, None

        for column, decimal_places in relevant_grouped_cols.items():
            if decimal_places >= 0:
                try:
                    data.loc[:, column] = data[column].round(decimal_places)
                except TypeError:
                    data.loc[:, column] = (
                        data[column].astype(float).round(decimal_places)
                    )

        grouping_col_name = ", ".join(relevant_grouped_cols)
        grouped_data = data.copy()
        grouped_data.loc[:, grouping_col_name] = grouped_data[
            list(relevant_grouped_cols)
        ].apply(lambda row: ", ".join(row.values.astype(str)), axis=1)

        return grouped_data, grouping_col_name

    def plot(self, data: pd.DataFrame):
        try:
            x_col, x_name, x_units = self.update_x_variables(data)
            y_col, y_name, y_units = self.update_y_variables(data)
        except ValueError:
            return None

        try:
            data[x_col] = data.eval(x_col) * self.x_factor
            data[y_col] = data.eval(y_col) * self.y_factor
        except pd.errors.UndefinedVariableError:
            data[x_col] = data[x_col] * self.x_factor
            data[y_col] = data[y_col] * self.y_factor
        except ValueError:
            pass
        except SyntaxError:
            pass

        x_axes_type = "log" if self.x_log_axis else None
        y_axes_type = "log" if self.y_log_axis else None
        x_units = f"({x_units})" if x_units else ""
        y_units = f"({y_units})" if y_units else ""

        filtered_data = self.tabulate(data)

        sorted_data = self.sort(filtered_data) if self.sort_by else filtered_data

        if self.grouping:
            grouped_data, color = self.group(sorted_data)
        elif self.continuous_colorbar_column:
            grouped_data, color = sorted_data, self.continuous_colorbar_column
        else:
            grouped_data, color = sorted_data, None

        if self.scatter:
            fig = px.scatter(
                grouped_data,
                x=x_col,
                y=y_col,
                color=color,
                range_x=self.x_limits,
                range_y=self.y_limits,
                color_discrete_sequence=CMAP
                if not self.continuous_colorbar_column
                else None,
                symbol=self.marker_column,
                symbol_sequence=self.marker_sequence,
            )
        else:
            fig = px.line(
                grouped_data,
                x=x_col,
                y=y_col,
                color=color,
                range_x=self.x_limits,
                range_y=self.y_limits,
                color_discrete_sequence=CMAP,
            )
        fig.update_layout(
            autosize=True,
            font=dict(size=13, family=FONT_FAMILY),
            margin=dict(pad=0, l=0, r=0, t=0, b=0),
            plot_bgcolor="#ffffff",
            height=400,
            xaxis_title=(x_name or x_col).strip() + f" {x_units}",
            yaxis_title=(y_name or y_col).strip() + f" {y_units}",
            hoverlabel=dict(bgcolor="white", font_size=12, font_family=FONT_FAMILY),
            hovermode="closest",
            coloraxis_colorbar_title_text=self.continuous_colorbar_title
            if self.continuous_colorbar_column
            else None,
        )
        if self.continuous_colorbar_column and self.marker_column:
            fig.update_layout(showlegend=False)
        fig.update_xaxes(**self.axes_dict, type=x_axes_type)
        fig.update_yaxes(**self.axes_dict, type=y_axes_type)
        fig.update_traces(line=dict(width=1))

        return fig

    def thumbnail(self, fig):
        fig.update_layout(
            font=dict(
                size=18,
                family=FONT_FAMILY,
            ),
            showlegend=False,
        )
        fig.update_traces(line=dict(width=2))
        fig.update_xaxes(gridwidth=1, gridcolor="#cccccc", linewidth=2)
        fig.update_yaxes(gridwidth=1, gridcolor="#cccccc", linewidth=2)
        return fig

    def bufferize(self, data: pd.DataFrame) -> io.BytesIO:
        return io.BytesIO(
            self.thumbnail(self.plot(data)).to_image(
                format="png", scale=1
            )
        )

    def jsonify(self, data: pd.DataFrame) -> str:
        fig = self.plot(data)
        if fig:
            return fig.to_json()
