from datetime import timedelta
from maskhub.mes.queries import execute_mes_query
import pandas as pd
import plotly.graph_objects as go
import pytz


PDT_TIMEZONE = pytz.timezone("America/Los_Angeles")
CURRENT_TIME = (pd.Timestamp.now(PDT_TIMEZONE)).replace(microsecond=0).tz_localize(None)
A_WEEK_AGO = CURRENT_TIME - timedelta(days=7)
STATUS_COLOR_MAPPING = {
    'Productive': 'green',
    'Standby': 'yellow',
    'UnschDown': 'red',
    'SchDown': 'pink',
    'Engineering': 'cornflowerblue'
}


def plot_mes_transactions_by_resource_summary(filter_date: str) -> tuple[dict, float]:
    filter_date = filter_date or A_WEEK_AGO
    mes_transactions_by_resource_summary_table = get_mes_transactions_by_resource_summary_table(filter_date)
    if not mes_transactions_by_resource_summary_table.empty:
        aggregated_times_per_status = (
            mes_transactions_by_resource_summary_table.groupby("status_code").agg({"hours": "sum"})
        )
        total_times_per_status_code = aggregated_times_per_status['hours'].to_dict()
        summary = (
            mes_transactions_by_resource_summary_table
            .groupby(["resource_name", "status_code"])["hours"]
            .sum()
            .unstack(fill_value=0)
        )
        fig = go.Figure()

        for status, color in STATUS_COLOR_MAPPING.items():
            if status in summary:
                fig.add_trace(
                    go.Bar(
                        name=status,
                        x=mes_transactions_by_resource_summary_table.resource_name.unique().tolist(),
                        y=summary[status],
                        marker_color=color,
                        text=round(summary[status], 2),
                        textposition='auto',
                        texttemplate='%{y:.2f}',
                        textfont=dict(size=14),
                    )
                )
                total_times = "<br>".join([f"{k}: {round(v, 2)}" for k, v in total_times_per_status_code.items()])
                fig.add_annotation(
                    text=f"<b>Total Hours</b><br>{total_times}",
                    xref="paper", yref="paper",
                    x=1.15,
                    y=0.3,
                    showarrow=False,
                    bordercolor="black",
                    borderwidth=1,
                    bgcolor="white",
                    font=dict(size=18)
                )

                fig.update_layout(
                    barmode="stack",
                    xaxis_title="Station",
                    yaxis_title="Total Hours",
                    legend_title="Status Code",
                    legend=dict(x=1.1, y=1.05, font=dict(size=14)),
                    margin={"r": 150, "t": 50, "b": 50, "l": 50},
                    plot_bgcolor="white"
                )
        return fig.to_json(), total_times_per_status_code.get("Productive")
    else:
        return None, None


def get_mes_transactions_by_resource_summary_table(filter_date: str) -> pd.DataFrame:
    raw_mes_transactions = pd.DataFrame(_get_raw_mes_transactions_in_the_last_year())
    if not raw_mes_transactions.empty:
        raw_mes_transactions["old_last_status_change_date"] = pd.to_datetime(
            raw_mes_transactions["old_last_status_change_date"]
        )
        raw_mes_transactions["last_status_change_date"] = pd.to_datetime(
            raw_mes_transactions["last_status_change_date"]
        )
        raw_mes_transactions["duration_seconds"] = (
            raw_mes_transactions["last_status_change_date"]
            - raw_mes_transactions["old_last_status_change_date"]
        ).dt.total_seconds()

        records = []
        for _, group in raw_mes_transactions.groupby("resource_name"):
            records.extend(_split_resource_status_durations_by_day(group))

        daily_transaction_records = pd.DataFrame(records)
        aggregated_times = (
            daily_transaction_records.groupby(["resource_name", "date", "status_code"])[
                "seconds"
            ]
            .sum()
            .reset_index()
        )
        aggregated_times["hours"] = (
            aggregated_times["seconds"]
            .astype(object)
            .apply(lambda x: round(x / 3600, 2))
        )
        aggregated_times["date"] = pd.to_datetime(aggregated_times["date"])
        return aggregated_times[aggregated_times.date >= filter_date]
    return pd.DataFrame(None)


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
              AND rd.ResourceName LIKE '%CM300%'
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
