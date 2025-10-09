from datetime import timedelta
from maskhub.mes.queries import execute_mes_query
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import pytz


PDT_TIMEZONE = pytz.timezone("America/Los_Angeles")
CURRENT_TIME = (pd.Timestamp.now(PDT_TIMEZONE)).replace(microsecond=0).tz_localize(None)
A_WEEK_AGO = CURRENT_TIME - timedelta(days=7)
STATUS_COLOR_MAPPING = {"Productive": "green", "Standby": "yellow", "SchDown": "pink", "UnschDown": "red", "Engineering": "cornflowerblue"}
RT_PROBERS = ["CM3001", "CM3002", "CM3003", "CM3004", "CM3005", "CM3006"]
CRYO_TOOLS = ["MEL04", "MPH04", "HPD01", "HPD02", "IQP01", "IQP02", "IQP03", "MXP01", "MXP02"]


def get_plots_and_summaries_by_tools(start_date: str, end_date: str) -> dict:
    mes_transactions_by_resource_summary_table = _get_mes_transactions_by_resource_summary_table(start_date, end_date)

    if not mes_transactions_by_resource_summary_table.empty:
        rt_probers = mes_transactions_by_resource_summary_table[
            mes_transactions_by_resource_summary_table["resource_name"].isin(RT_PROBERS)
        ]
        cryo_tools = mes_transactions_by_resource_summary_table[
            mes_transactions_by_resource_summary_table["resource_name"].isin(CRYO_TOOLS)
        ]
        other_tools = mes_transactions_by_resource_summary_table[
            ~mes_transactions_by_resource_summary_table["resource_name"].isin(RT_PROBERS + CRYO_TOOLS)
        ]

        rt_plot, rt_summary, rt_summary_pct = _generate_transaction_plot_and_summary(rt_probers)
        cryo_plot, cryo_summary, cryo_summary_pct = _generate_transaction_plot_and_summary(cryo_tools)
        other_plot, other_summary, other_summary_pct = _generate_transaction_plot_and_summary(other_tools)

        return {
            "RT Probers": {"plot": rt_plot, "summary": rt_summary, "proportions": rt_summary_pct},
            "Cryo Tools": {"plot": cryo_plot, "summary": cryo_summary, "proportions": cryo_summary_pct},
            "Other Tools": {"plot": other_plot, "summary": other_summary, "proportions": other_summary_pct},
        }

    return {}


def _get_mes_transactions_by_resource_summary_table(start_date: str, end_date: str) -> pd.DataFrame:
    raw_mes_transactions = pd.DataFrame(_get_raw_mes_transactions_in_the_last_year())
    if not raw_mes_transactions.empty:
        raw_mes_transactions["old_last_status_change_date"] = pd.to_datetime(raw_mes_transactions["old_last_status_change_date"])
        raw_mes_transactions["last_status_change_date"] = pd.to_datetime(raw_mes_transactions["last_status_change_date"])
        raw_mes_transactions["duration_seconds"] = (
            raw_mes_transactions["last_status_change_date"] - raw_mes_transactions["old_last_status_change_date"]
        ).dt.total_seconds()

        records = []
        for _, group in raw_mes_transactions.groupby("resource_name"):
            records.extend(_split_resource_status_durations_by_day(group))

        daily_transaction_records = pd.DataFrame(records)
        aggregated_times = daily_transaction_records.groupby(["resource_name", "date", "status_code"])["seconds"].sum().reset_index()
        aggregated_times["hours"] = aggregated_times["seconds"].astype(object).apply(lambda x: round(x / 3600, 2))
        aggregated_times["date"] = pd.to_datetime(aggregated_times["date"])
        return aggregated_times[(aggregated_times.date >= start_date) & (aggregated_times.date <= end_date)]
    return pd.DataFrame(None)


def _generate_transaction_plot_and_summary(filtered_df: pd.DataFrame) -> tuple[dict | None, float | None]:
    if filtered_df.empty:
        return None, None

    aggregated_times_per_status = filtered_df.groupby("status_code").agg({"hours": "sum"})
    total_times_per_status_code = aggregated_times_per_status["hours"].to_dict()
    total_times_per_status_code = {k: round(v, 2) for k, v in total_times_per_status_code.items()}
    grand_total_hours = aggregated_times_per_status["hours"].sum()
    if grand_total_hours > 0:
        total_times_per_status_pct = ((aggregated_times_per_status["hours"] / grand_total_hours) * 100).round(2).to_dict()
    else:
        # avoid div-by-zero; make everything 0%
        total_times_per_status_pct = {status: 0.0 for status in aggregated_times_per_status.index}
    summary = filtered_df.groupby(["resource_name", "status_code"])["hours"].sum().unstack(fill_value=0)
    summary = summary.round(2)
    summary_pct = summary.div(summary.sum(axis=1).replace(0, np.nan), axis=0) * 100
    summary_pct = summary_pct.round(2)
    fig = go.Figure()

    for status, color in STATUS_COLOR_MAPPING.items():
        if status in summary:
            fig.add_trace(
                go.Bar(
                    name=status,
                    x=filtered_df.resource_name.unique().tolist(),
                    y=summary_pct[status].values.tolist(),
                    customdata=summary[status].values.tolist(),
                    marker_color=color,
                    text=np.round(summary_pct[status], 2).tolist(),
                    textposition="auto",
                    texttemplate="%{text:.0f}% (%{customdata:.0f} hrs)",
                    textfont=dict(size=14),
                    hovertemplate="(%{x}, %{y:.2f}%, %{customdata:,.2f} hrs)<extra></extra>",
                )
            )

            fig.update_layout(
                barmode="stack",
                xaxis_title="Station",
                yaxis_title="Percent of Total Hours",
                legend_title="Status Code",
                legend=dict(x=1.1, y=1.05, font=dict(size=14)),
                margin={"r": 150, "t": 50, "b": 50, "l": 50},
                plot_bgcolor="white",
            )

    return fig.to_json(), total_times_per_status_code, total_times_per_status_pct


def _get_raw_mes_transactions_in_the_last_year() -> list[dict]:
    query = """
            Select
                rd.ResourceName as resource_name
                , rd.Description as resource_description
                , rsh.LastStatusChangeDate as last_status_change_date
                , rsh.OldLastStatusChangeDate as old_last_status_change_date
                , ORS.ResourceStatusCodeName as from_status_code
                , CRS.ResourceStatusCodeName as to_status_code
                , rd.ResourceId
                , hml.HistoryMainlineId
            FROM
                [cammes].[ResourceStatusHistory] as rsh
                Join [cammes].[ResourceDef] as rd
                    on rsh.HistoryId = rd.ResourceId
                Join [cammes].[HistoryMainline] as hml
                    on rsh.HistoryMainlineId = hml.HistoryMainlineId
                left join cammes.ResourceStatusCode CRS on CRS.ResourceStatusCodeId=rsh.ResourceStatusCodeId
                LEFT JOIN [CAMMES].ResourceStatusCode ORS on ors.ResourceStatusCodeId=rsh.OldResourceStatusCodeId
            WHERE rsh.LastStatusChangeDate >= GETDATE() - 365
              AND rd.ResourceName NOT LIKE '%X-%'
            """
    return execute_mes_query(query)


def _split_resource_status_durations_by_day(resource_df: pd.DataFrame) -> dict:
    resource_df = resource_df.sort_values(by="last_status_change_date").reset_index(drop=True)
    daily_records = []

    for i, row in resource_df.iterrows():
        start_time = row["old_last_status_change_date"]
        duration = row["duration_seconds"]

        while duration > 0:
            end_of_day = start_time.replace(hour=23, minute=59, second=59, microsecond=0)
            remaining_seconds_in_day = (end_of_day - start_time).total_seconds()

            if duration <= remaining_seconds_in_day:
                daily_records.append(
                    {
                        "resource_name": row["resource_name"],
                        "status_code": row["from_status_code"],
                        "date": start_time.date(),
                        "seconds": duration,
                    }
                )
                remaining_duration = duration
                duration = 0
            else:
                daily_records.append(
                    {
                        "resource_name": row["resource_name"],
                        "status_code": row["from_status_code"],
                        "date": start_time.date(),
                        "seconds": remaining_seconds_in_day,
                    }
                )
                duration -= remaining_seconds_in_day
                start_time = end_of_day + timedelta(seconds=1)

        if duration == 0 and i == len(resource_df) - 1:
            remaining_time_on_day = remaining_seconds_in_day - remaining_duration
            start_of_day = CURRENT_TIME.replace(hour=0, minute=0, second=0, microsecond=0)
            seconds_passed_today = (CURRENT_TIME - start_of_day).total_seconds()

            if start_time.date() <= CURRENT_TIME.date():
                if start_time.date() < CURRENT_TIME.date():
                    daily_records.append(
                        {
                            "resource_name": row["resource_name"],
                            "status_code": row["to_status_code"],
                            "date": start_time.date(),
                            "seconds": remaining_time_on_day,
                        }
                    )
                else:
                    daily_records.append(
                        {
                            "resource_name": row["resource_name"],
                            "status_code": row["to_status_code"],
                            "date": start_time.date(),
                            "seconds": (CURRENT_TIME - row["last_status_change_date"]).total_seconds(),
                        }
                    )
                start_time = start_time + timedelta(days=1)

                while start_time.date() < CURRENT_TIME.date():
                    daily_records.append(
                        {
                            "resource_name": row["resource_name"],
                            "status_code": row["to_status_code"],
                            "date": start_time.date(),
                            "seconds": 86400,
                        }
                    )
                    start_time = start_time + timedelta(days=1)

                if start_time.date() <= CURRENT_TIME.date():
                    daily_records.append(
                        {
                            "resource_name": row["resource_name"],
                            "status_code": row["to_status_code"],
                            "date": CURRENT_TIME.date(),
                            "seconds": seconds_passed_today,
                        }
                    )
                    start_time = start_time + timedelta(days=1)

    return daily_records
