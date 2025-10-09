import io
import csv
from datetime import datetime
from flask import render_template, request, send_file, flash, redirect
from sqlalchemy import alias, func
from datetime import timezone
from sqlalchemy.sql import case
from sqlalchemy import case as scase

from maskhub import models
from maskhub.entities.subassembly_test_request.forms import PlanningViewFilterForm
from maskhub.entities.subassembly_test_request.enums import Statuses


PLANNING_VIEW_COLUMN_LIST_AND_ORDER = [
    "id",
    "creator",
    "need_by_date",
    "priority",
    "rejected_reason",
    "status",
    "test_objective",
    "requested_date",
    "subsystem_contact",
    "subassembly_count",
    "subassembly_definition",
    "subassembly_definition_id",
    "time_for_review",
    "time_to_completion",
]


def get_planning_view():
    priority = request.args.getlist("priority")
    status = request.args.getlist("status")
    subassembly_definition = request.args.getlist("subassembly_definition")
    subsystem_contact = request.args.getlist("subsystem_contact")

    form = PlanningViewFilterForm(
        get_table_data(
            column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
            filters=False,
        )[0],
        priority=priority,
        status=status,
        subassembly_definition=subassembly_definition,
        subsystem_contact=subsystem_contact,
    )
    table_data, aggregated_values = get_table_data(column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER, filters=True)

    return render_template(
        "subassembly_test_request/planning_board/planning_view.html",
        table_data=table_data,
        aggregated_values=aggregated_values,
        form=form,
    )


def download_aggregated_view_report():
    column_list_and_order = PLANNING_VIEW_COLUMN_LIST_AND_ORDER

    table_data = get_table_data(
        column_list_and_order=column_list_and_order,
        filters=True,
    )[0]

    if table_data:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=table_data[0].keys())
        writer.writeheader()
        writer.writerows(table_data)
        output.seek(0)
        byte_data = io.BytesIO(output.getvalue().encode("utf-8"))

        return send_file(
            byte_data,
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"planning_view_data_{datetime.today().strftime('%Y-%m-%d')}.csv",
        )
    else:
        flash("Nothing to download.", category="warning")
        return redirect(request.referrer, code=200)


def get_table_data(column_list_and_order: list, filters: bool):
    mh_data = _get_aggregated_view_data_maskhub(filters)
    data_list = _convert_list_to_dict_and_merge(mh_data)
    mes_filtered_data = _apply_mes_based_filter(data_list, filters=filters)
    aggregated_values = _aggregate_fields(mes_filtered_data)
    reordered_table_data = _reorder_table_data(mes_filtered_data, column_list_and_order)

    return reordered_table_data, aggregated_values


def _get_aggregated_view_data_maskhub(filters: bool):
    priority = []
    status = []
    subassembly_definition = []
    subsystem_contact = []

    if filters:
        if request.args.get("update"):
            if request.args.get("priority"):
                priority = request.args.getlist("priority")
            if request.args.get("status"):
                status = request.args.getlist("status")
            if request.args.get("subassembly_definition"):
                subassembly_definition = request.args.getlist("subassembly_definition")
            if request.args.get("subsystem_contact"):
                subsystem_contact = request.args.getlist("subsystem_contact")

    subsystem_contact_user = alias(models.MaskhubUser, "subsystem_contact_user")

    status_time_subquery = (
        models.SubassemblyTestRequestStatusChange.query.filter(
            models.SubassemblyTestRequestStatusChange.status.in_([Statuses.in_progress.value, Statuses.completed.value])
        )
        .with_entities(
            models.SubassemblyTestRequestStatusChange.subassembly_test_request_id.label("subassembly_test_request_id"),
            func.min(
                case(
                    (
                        models.SubassemblyTestRequestStatusChange.status == Statuses.in_progress.value,
                        models.SubassemblyTestRequestStatusChange.timestamp,
                    )
                )
            ).label("in_progress_timestamp"),
            func.min(
                case(
                    (
                        models.SubassemblyTestRequestStatusChange.status == Statuses.completed.value,
                        models.SubassemblyTestRequestStatusChange.timestamp,
                    )
                )
            ).label("completed_timestamp"),
        )
        .group_by(models.SubassemblyTestRequestStatusChange.subassembly_test_request_id)
        .subquery()
    )

    data_query = (
        models.SubassemblyTestRequest.query.outerjoin(
            models.MaskhubUser, models.MaskhubUser.id == models.SubassemblyTestRequest.maskhub_user_id
        )
        .outerjoin(subsystem_contact_user, subsystem_contact_user.c.id == models.SubassemblyTestRequest.subsystem_contact_id)
        .outerjoin(
            models.subassembly_subassembly_test_request_association,
            models.SubassemblyTestRequest.id == models.subassembly_subassembly_test_request_association.c.subassembly_test_request_id,
        )
        .outerjoin(models.Subassembly, models.subassembly_subassembly_test_request_association.c.subassembly_id == models.Subassembly.id)
        .outerjoin(models.SubassemblyRequest, models.Subassembly.subassembly_request_id == models.SubassemblyRequest.id)
        .outerjoin(models.SubassemblyDefinition, models.SubassemblyRequest.subassembly_definition_id == models.SubassemblyDefinition.id)
        .outerjoin(status_time_subquery, models.SubassemblyTestRequest.id == status_time_subquery.c.subassembly_test_request_id)
    )

    if priority:
        data_query = data_query.filter(models.SubassemblyTestRequest.priority.in_(priority))

    if status:
        data_query = data_query.filter(models.SubassemblyTestRequest.status.in_(status))

    if subassembly_definition:
        data_query = data_query.filter(models.SubassemblyDefinition.name.in_(subassembly_definition))

    if subsystem_contact:
        data_query = data_query.filter(subsystem_contact_user.c.name.in_(subsystem_contact))

    data_query = data_query.with_entities(
        models.SubassemblyTestRequest.id,
        models.MaskhubUser.name,
        models.SubassemblyTestRequest.need_by_date,
        models.SubassemblyTestRequest.priority,
        models.SubassemblyTestRequest.rejected_reason,
        models.SubassemblyTestRequest.status,
        models.SubassemblyTestRequest.test_objective,
        models.SubassemblyTestRequest.created_date,
        subsystem_contact_user.c.name,
        func.count(models.subassembly_subassembly_test_request_association.c.subassembly_id).label("subassembly_count"),
        models.SubassemblyDefinition.name,
        models.SubassemblyDefinition.id,
        status_time_subquery.c.in_progress_timestamp,
        status_time_subquery.c.completed_timestamp,
    ).group_by(
        models.SubassemblyTestRequest.id,
        models.MaskhubUser.name,
        subsystem_contact_user.c.name,
        models.SubassemblyDefinition.id,
        status_time_subquery.c.in_progress_timestamp,
        status_time_subquery.c.completed_timestamp,
    )

    custom_order = scase(
        (models.SubassemblyTestRequest.status == Statuses.to_review.value, 1),
        (models.SubassemblyTestRequest.status == Statuses.in_progress.value, 2),
        (models.SubassemblyTestRequest.status == Statuses.completed.value, 3),
        (models.SubassemblyTestRequest.status == Statuses.rejected.value, 4),
        else_=5,
    )
    data_query = data_query.order_by(custom_order)

    data = data_query.all()

    return data


def _convert_list_to_dict_and_merge(mh_data):
    data_dict = [
        {
            "id": item[0],
            "creator": item[1],
            "need_by_date": item[2].date() if item[2] else None,
            "priority": item[3],
            "rejected_reason": item[4],
            "status": item[5],
            "test_objective": item[6],
            "requested_date": item[7].date() if item[7] else None,
            "subsystem_contact": item[8],
            "subassembly_count": item[9],
            "subassembly_definition": item[10],
            "subassembly_definition_id": item[11],
            "time_for_review": (
                round(
                    (item[12].replace(tzinfo=timezone.utc) - item[7].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
            )
            if item[12]
            else None,
            "time_to_completion": (
                round(
                    (item[13].replace(tzinfo=timezone.utc) - item[7].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
            )
            if item[13]
            else None,
        }
        for item in mh_data
    ]

    return data_dict


def _apply_mes_based_filter(table_data, filters):
    status = []
    if filters:
        status = request.args.getlist("status")
    if status:
        return [row for row in table_data if row["status"] in status]
    return table_data


def _aggregate_fields(mh_data):
    totals = {"id": 0, "subassembly_count": 0, "time_for_review": 0, "time_to_completion": 0}
    counts = {"time_for_review": 0, "time_to_completion": 0}

    for d in mh_data:
        totals["id"] += 1
        totals["subassembly_count"] += d.get("subassembly_count", 0)

        if "time_for_review" in d and d["time_for_review"] is not None:
            totals["time_for_review"] += d["time_for_review"]
            counts["time_for_review"] += 1

        if "time_to_completion" in d and d["time_to_completion"] is not None:
            totals["time_to_completion"] += d["time_to_completion"]
            counts["time_to_completion"] += 1

    avg_time_for_review = totals["time_for_review"] / counts["time_for_review"] if counts["time_for_review"] else 0
    avg_time_to_completion = totals["time_to_completion"] / counts["time_to_completion"] if counts["time_to_completion"] else 0

    return [totals["id"], totals["subassembly_count"], round(avg_time_for_review, 2), round(avg_time_to_completion, 2)]


def _reorder_table_data(table_data, column_list_and_order):
    ordered_data = [_reorder_dict(d, column_list_and_order) for d in table_data]

    return ordered_data


def _reorder_dict(d, key_order):
    return {key: d[key] for key in key_order if key in d}
