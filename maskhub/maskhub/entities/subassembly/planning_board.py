import io
import csv
from datetime import datetime
from flask import render_template, request, send_file, flash, redirect

from collections import defaultdict
from maskhub import models
from maskhub.entities.subassembly.forms import PlanningViewFilterForm
from maskhub.entities.subassembly.mes_queries import get_current_subassembly_wip, get_historical_subassembly_transactions
from sqlalchemy import or_


PLANNING_VIEW_COLUMN_LIST_AND_ORDER = [
    "name",
    "subassembly_request",
    "subassembly_definition",
    "priority",
    "subassembly_definition_purpose",
    "subassembly_request_purpose",
    "workflow_group",
    "workflow_name",
    "workflow_step",
    "location",
    "build_status",
    "passed_specs",
    "released_time",
    "move_in_time",
    "move_out_time",
    "duration_at_step_secs",
    "completed_time",
    "id",
    "subassembly_definition_id",
    "subassembly_request_id",
    "is_archived",
]


def get_planning_view():
    subassembly_definition = request.args.getlist("subassembly_definition")
    subassembly_request = request.args.getlist("subassembly_request")
    subassembly_definition_purpose = request.args.getlist("subassembly_definition_purpose")
    subassembly_request_purpose = request.args.getlist("subassembly_request_purpose")
    build_status = request.args.getlist("build_status") or ["in-progress"]
    workflow_group = request.args.getlist("workflow_group")
    workflow_name = request.args.getlist("workflow_name")
    workflow_step = request.args.getlist("workflow_step")
    is_archived = request.args.getlist("is_archived") or ["False"]
    include_history = request.args.getlist("include_history") or ["False"]
    passed_specs = request.args.getlist("passed_specs")
    moved_in_start_date = request.args.get("moved_in_start_date")
    moved_in_end_date = request.args.get("moved_in_end_date")
    moved_out_start_date = request.args.get("moved_out_start_date")
    moved_out_end_date = request.args.get("moved_out_end_date")
    completion_start_date = request.args.get("completion_start_date")
    completion_end_date = request.args.get("completion_end_date")
    form = PlanningViewFilterForm(
        get_table_data(
            column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
            filters=True,
        )[0],
        subassembly_definition=subassembly_definition,
        subassembly_request=subassembly_request,
        subassembly_definition_purpose=subassembly_definition_purpose,
        subassembly_request_purpose=subassembly_request_purpose,
        build_status=build_status,
        workflow_group=workflow_group,
        workflow_name=workflow_name,
        workflow_step=workflow_step,
        is_archived=is_archived,
        include_history=include_history,
        passed_specs=passed_specs,
        moved_in_start_date=moved_in_start_date,
        moved_in_end_date=moved_in_end_date,
        moved_out_start_date=moved_out_start_date,
        moved_out_end_date=moved_out_end_date,
        completion_start_date=completion_start_date,
        completion_end_date=completion_end_date,
    )
    table_data, aggregated_values = get_table_data(column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER, filters=True)

    return render_template(
        "subassembly/planning_board/planning_view.html",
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
            download_name=f"subassembly_planning_view_data_{datetime.today().strftime('%Y-%m-%d')}.csv",
        )
    else:
        flash("Nothing to download.", category="warning")
        return redirect(request.referrer, code=200)


def get_table_data(column_list_and_order: list, filters: bool):
    mh_data = _get_aggregated_view_data_maskhub(filters)
    if request.args.getlist("include_history") == ["True"]:
        mes_data = get_historical_subassembly_transactions([row[1] for row in mh_data])
    else:
        mes_data = get_current_subassembly_wip([row[1] for row in mh_data])
    data_list = _convert_list_to_dict_and_merge(mh_data, mes_data)
    mes_filtered_data = _apply_mes_based_filter(data_list, filters=filters)
    aggregated_values = _aggregate_fields(mes_filtered_data)
    reordered_table_data = _reorder_table_data(mes_filtered_data, column_list_and_order)

    return reordered_table_data, aggregated_values


def _get_aggregated_view_data_maskhub(filters: bool):
    subassembly_request = []
    subassembly_definition = []
    passed_specs = []
    subassembly_definition_purpose = []
    subassembly_request_purpose = []
    is_archived = request.args.getlist("is_archived") or ["False"]

    if filters:
        if request.args.get("update"):
            if request.args.get("subassembly_definition"):
                subassembly_definition = request.args.getlist("subassembly_definition")
            if request.args.get("subassembly_request"):
                subassembly_request = request.args.getlist("subassembly_request")
            if request.args.get("passed_specs"):
                passed_specs = request.args.getlist("passed_specs")
            if request.args.get("subassembly_definition_purpose"):
                subassembly_definition_purpose = request.args.getlist("subassembly_definition_purpose")
            if request.args.get("subassembly_request_purpose"):
                subassembly_request_purpose = request.args.getlist("subassembly_request_purpose")

    data_query = models.Subassembly.query.outerjoin(
        models.SubassemblyRequest, models.Subassembly.subassembly_request_id == models.SubassemblyRequest.id
    ).outerjoin(models.SubassemblyDefinition, models.SubassemblyRequest.subassembly_definition_id == models.SubassemblyDefinition.id)

    if subassembly_definition:
        data_query = data_query.filter(models.SubassemblyDefinition.name.in_(subassembly_definition))

    if subassembly_request:
        subassembly_request_ints = [int(x.strip("SAR-")) for x in subassembly_request]
        data_query = data_query.filter(models.SubassemblyRequest.id.in_(subassembly_request_ints))

    if passed_specs == ["Passed"]:
        data_query = data_query.filter(models.Subassembly.passed_specs_status.is_(True))
    elif passed_specs == ["Failed"]:
        data_query = data_query.filter(models.Subassembly.passed_specs_status.is_(False))
    elif passed_specs == ["None"]:
        data_query = data_query.filter(models.Subassembly.passed_specs_status.is_(None))
    if subassembly_definition_purpose:
        data_query = data_query.filter(models.SubassemblyDefinition.purpose.in_(subassembly_definition_purpose))
    if subassembly_request_purpose:
        data_query = data_query.filter(models.SubassemblyRequest.system.in_(subassembly_request_purpose))

    if is_archived:
        if is_archived == ["True"]:
            is_archived = True
        elif is_archived == ["False"]:
            is_archived = False
        if isinstance(is_archived, bool):
            data_query = data_query.filter(models.SubassemblyRequest.is_archived.is_(is_archived))
        else:
            data_query = data_query.filter(
                or_(models.SubassemblyRequest.is_archived.is_(True), models.SubassemblyRequest.is_archived.is_(False))
            )

    data_query = (
        data_query.with_entities(
            models.Subassembly.id,
            models.Subassembly.name,
            models.SubassemblyRequest.name,
            models.SubassemblyDefinition.name,
            models.SubassemblyRequest.priority,
            models.Subassembly.passed_specs_status,
            models.SubassemblyDefinition.purpose,
            models.SubassemblyRequest.id,
            models.SubassemblyRequest.system.label("subassembly_request_purpose"),
            models.Subassembly.mes_last_changed_date,
            models.SubassemblyDefinition.id,
            models.SubassemblyRequest.is_archived,
        )
        .group_by(
            models.Subassembly.id,
            models.SubassemblyRequest.name,
            models.SubassemblyDefinition.name,
            models.SubassemblyDefinition.purpose,
            models.SubassemblyRequest.id,
            models.SubassemblyDefinition.id,
            models.SubassemblyRequest.is_archived,
        )
        .order_by(models.SubassemblyRequest.priority.asc(), models.Subassembly.mes_last_changed_date.desc())
    )

    data = data_query.all()

    return data


def _convert_list_to_dict_and_merge(mh_data, mes_data):
    mes_subassembly_mapping = defaultdict(list)
    if mes_data:
        for row in mes_data:
            mes_subassembly_mapping[row["Container"]].append(
                (
                    row["Workflow_Group"],
                    row["Workflow_Name"],
                    row["Workflow_Step"],
                    row["Current_Location"],
                    row["StartTime"],
                    row["Move_In_Time"],
                    row["Move_Out_Time"],
                    row["Completed_Date"],
                )
            )

    data_list = []
    for item in mh_data:
        mes_entries = mes_subassembly_mapping.get(item[1], [])
        for mes_entry in mes_entries:
            data_list.append(
                {
                    "id": item[0],
                    "name": item[1],
                    "subassembly_request": item[2],
                    "subassembly_definition": item[3],
                    "priority": item[4],
                    "passed_specs": "Passed" if item[5] is True else "Failed" if item[5] is False else "None",
                    "workflow_group": mes_entry[0],
                    "workflow_name": mes_entry[1],
                    "workflow_step": mes_entry[2],
                    "subassembly_request_id": item[7],
                    "subassembly_definition_purpose": item[6] if item[6] and item[6].strip() else "None",
                    "subassembly_request_purpose": item[8] if item[8] and item[8].strip() else "None",
                    "location": mes_entry[3],
                    "build_status": _get_build_status(mes_entry),
                    "released_time": mes_entry[4].strftime("%Y-%m-%d %H:%M:%S") if mes_entry[4] else None,
                    "move_in_time": mes_entry[5].strftime("%Y-%m-%d %H:%M:%S") if mes_entry[5] else None,
                    "move_out_time": mes_entry[6].strftime("%Y-%m-%d %H:%M:%S")
                    if mes_entry[5] and mes_entry[6] and mes_entry[6] >= mes_entry[5]
                    else None,  # noqa
                    "duration_at_step_secs": _calculate_duration(mes_entry[5], mes_entry[6]),
                    "completed_time": mes_entry[7],
                    "is_archived": item[11],
                    "subassembly_definition_id": item[10],
                }
            )
    return data_list


def _get_build_status(mapping: dict) -> str:
    if not mapping:
        return None
    elif mapping[7]:
        return "completed"
    elif mapping[4]:
        return "in-progress"
    else:
        return "not-started"


def _calculate_duration(move_in_time: datetime, move_out_time):
    if not move_in_time or not move_out_time or (move_out_time < move_in_time):
        return None

    return (move_out_time - move_in_time).total_seconds()


def _apply_mes_based_filter(table_data, filters):
    workflow_group = []
    workflow_name = []
    workflow_step = []
    build_status = []
    moved_in_start_date = None
    moved_in_end_date = None
    moved_out_start_date = None
    moved_out_end_date = None
    completion_start_date = None
    completion_end_date = None
    if filters:
        workflow_group = request.args.getlist("workflow_group")
        workflow_name = request.args.getlist("workflow_name")
        workflow_step = request.args.getlist("workflow_step")
        build_status = request.args.getlist("build_status") or ["in-progress"]
        moved_in_start_date = request.args.get("moved_in_start_date")
        moved_in_end_date = request.args.get("moved_in_end_date")
        moved_out_start_date = request.args.get("moved_out_start_date")
        moved_out_end_date = request.args.get("moved_out_end_date")
        completion_start_date = request.args.get("completion_start_date")
        completion_end_date = request.args.get("completion_end_date")

    if workflow_group:
        table_data = [row for row in table_data if row["workflow_group"] in workflow_group]
    if workflow_name:
        table_data = [row for row in table_data if row["workflow_name"] in workflow_name]
    if workflow_step:
        table_data = [row for row in table_data if row["workflow_step"] in workflow_step]
    if build_status:
        table_data = [row for row in table_data if row["build_status"] in build_status]

    if moved_in_start_date and moved_in_end_date:
        table_data = [
            row for row in table_data if (row.get("move_in_time") and moved_in_start_date <= row["move_in_time"] <= moved_in_end_date)
        ]
    elif moved_in_start_date and not moved_in_end_date:
        table_data = [row for row in table_data if (row.get("move_in_time") and moved_in_start_date <= row["move_in_time"])]
    elif moved_in_end_date and not moved_in_start_date:
        table_data = [row for row in table_data if (row.get("move_in_time") and row["move_in_time"] <= moved_in_end_date)]

    if moved_out_start_date and moved_out_end_date:
        table_data = [
            row for row in table_data if (row.get("move_out_time") and moved_out_start_date <= row["move_out_time"] <= moved_out_end_date)
        ]
    elif moved_out_start_date and not moved_out_end_date:
        table_data = [row for row in table_data if (row.get("move_out_time") and moved_out_start_date <= row["move_out_time"])]
    elif moved_out_end_date and not moved_out_start_date:
        table_data = [row for row in table_data if (row.get("move_out_time") and row["move_out_time"] <= moved_out_end_date)]

    if completion_start_date and completion_end_date:
        table_data = [
            row
            for row in table_data
            if (row.get("completed_time") and completion_start_date <= row["completed_time"] <= completion_end_date)
            or not (row.get("completed_time"))
        ]
    elif completion_start_date and not completion_end_date:
        table_data = [
            row
            for row in table_data
            if (row.get("completed_time") and completion_start_date <= row["completed_time"]) or not (row.get("completed_time"))
        ]
    elif completion_end_date and not completion_start_date:
        table_data = [
            row
            for row in table_data
            if (row.get("completed_time") and row["completed_time"] <= completion_end_date) or not (row.get("completed_time"))
        ]

    table_data = sorted(table_data, key=lambda r: r.get("build_status") == "completed")
    return table_data


def _aggregate_fields(mh_data):
    unique_ids = {row["id"] for row in mh_data}
    durations = [row["duration_at_step_secs"] for row in mh_data if row["duration_at_step_secs"] is not None]
    avg_duration_hours = round(sum(durations) / len(durations) / 3600, 2) if durations else None

    return [len(unique_ids), avg_duration_hours]


def _reorder_table_data(table_data, column_list_and_order):
    ordered_data = [_reorder_dict(d, column_list_and_order) for d in table_data]

    return ordered_data


def _reorder_dict(d, key_order):
    return {key: d[key] for key in key_order if key in d}
