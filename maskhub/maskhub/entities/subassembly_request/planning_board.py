import io
import csv
import pytz
from datetime import datetime, timedelta, timezone
from flask import current_app, render_template, request, send_file, flash, redirect
from sqlalchemy import alias, func, or_
from itertools import chain
from maskhub import models
from maskhub.entities.subassembly.mes_queries import get_current_workflow_steps
from maskhub.entities.subassembly_request.forms import PlanningViewFilterForm, PST_NOW


PST_TZ = pytz.timezone("America/Los_Angeles")
PLANNING_VIEW_COLUMN_LIST_AND_ORDER = [
    "id",
    "name",
    "definition_name",
    "priority",
    "validation_lot_name",
    "requested_date",
    "requested_by",
    "status",
    "quantity",
    "num_subassemblies",
    "subassemblies_to_build",
    "subassemblies_in_progress",
    "subassemblies_completed",
    "assigned_die_selector",
    "process",
    "system",
    "approved_date",
    "completed_date",
    "days_to_approval",
    "days_approval_to_completion",
    "days_requested_to_completion",
    "is_archived",
    "on_hold",
]


def get_planning_view():
    subassembly_definition_name = request.args.getlist("subassembly_definition_name")
    validation_lot_name = request.args.getlist("validation_lot_name")
    status = request.args.getlist("status")
    subassembly_process = request.args.getlist("subassembly_process")
    is_approved = request.args.getlist("is_approved")
    system = request.args.getlist("system")
    is_archived = request.args.getlist("is_archived") or ["False"]
    on_hold = request.args.getlist("on_hold")
    completed_on_or_after_date = request.args.get("completed_on_or_after_date")
    completed_on_or_before_date = request.args.get("completed_on_or_before_date")
    form = PlanningViewFilterForm(
        get_table_data(
            column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
            filters=False,
        )[0],
        subassembly_definition_name=subassembly_definition_name,
        validation_lot_name=validation_lot_name,
        status=status,
        subassembly_process=subassembly_process,
        is_approved=is_approved,
        system=system,
        is_archived=is_archived,
        on_hold=on_hold,
        completed_on_or_after_date=completed_on_or_after_date,
        completed_on_or_before_date=completed_on_or_before_date,
    )
    table_data, aggregated_values = get_table_data(column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER, filters=True)

    return render_template(
        "subassembly_request/planning_board/planning_view.html",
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


def save_priority():
    form = request.form

    ids = form.getlist("ids")
    priority = [item if item.strip() else None for item in form.getlist("priority")]

    requests = models.SubassemblyRequest.query.filter(models.SubassemblyRequest.id.in_(ids))
    mapping = {str(tr.id): tr for tr in requests}
    request_records_to_update = []

    if priority and ids:
        request_priority_order = list(zip(ids, priority))

        for (
            id,
            priority,
        ) in request_priority_order:
            sar_request = mapping[id]
            sar_request.priority = priority
            request_records_to_update.append(sar_request)

    models.db.session.add_all(request_records_to_update)
    models.db.session.commit()
    flash("Updated subassembly request priorities.")

    return redirect(request.referrer)


def get_table_data(column_list_and_order: list, filters: bool):
    mh_data = _get_aggregated_view_data_maskhub(filters)
    data_list = _convert_list_to_dict_and_merge(mh_data)
    mes_filtered_data = _apply_mes_based_filter(data_list, filters=filters)
    aggregated_values = _aggregate_fields(mes_filtered_data)
    reordered_table_data = _reorder_table_data(mes_filtered_data, column_list_and_order)

    return reordered_table_data, aggregated_values


def _get_aggregated_view_data_maskhub(filters: bool):
    subassembly_definition_name = []
    validation_lot_name = []
    is_approved = request.args.getlist("is_approved")
    subassembly_process = []
    system = []
    priority = []
    is_archived = request.args.getlist("is_archived") or ["False"]

    if filters:
        if request.args.get("update"):
            if request.args.get("subassembly_definition_name"):
                subassembly_definition_name = request.args.getlist("subassembly_definition_name")
            if request.args.get("validation_lot_name"):
                validation_lot_name = request.args.getlist("validation_lot_name")
            if request.args.get("subassembly_process"):
                subassembly_process = request.args.getlist("subassembly_process")
            if request.args.get("priority"):
                priority = request.args.getlist("priority")
            if request.args.get("system"):
                system = request.args.getlist("system")

    creator = alias(models.MaskhubUser, "creator")

    data_query = (
        models.SubassemblyRequest.query.outerjoin(creator, creator.c.id == models.SubassemblyRequest.maskhub_user_id)
        .outerjoin(models.MaskhubUser, models.MaskhubUser.id == models.SubassemblyRequest.chip_selector_id)
        .outerjoin(models.SubassemblyDefinition, models.SubassemblyRequest.subassembly_definition_id == models.SubassemblyDefinition.id)
        .outerjoin(models.Subassembly, models.SubassemblyRequest.id == models.Subassembly.subassembly_request_id)
    )

    if subassembly_definition_name:
        data_query = data_query.filter(models.SubassemblyDefinition.name.in_(subassembly_definition_name))

    if validation_lot_name:
        data_query = data_query.filter(models.SubassemblyRequest.validation_lot_name.in_(validation_lot_name))

    if subassembly_process:
        data_query = data_query.filter(models.SubassemblyRequest.subassembly_process.in_(subassembly_process))

    if priority:
        data_query = data_query.filter(models.SubassemblyRequest.priority.in_(priority))

    if system:
        data_query = data_query.filter(models.SubassemblyRequest.system.in_(system))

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

    if is_approved:
        if is_approved == ["True"]:
            is_approved = True
        elif is_approved == ["False"]:
            is_approved = False
        if isinstance(is_approved, bool):
            data_query = data_query.filter(models.SubassemblyRequest.is_approved.is_(is_approved))
        else:
            data_query = data_query.filter(
                or_(models.SubassemblyRequest.is_approved.is_(True), models.SubassemblyRequest.is_approved.is_(False))
            )

    agg_function = func.group_concat if "sqlite" in current_app.config["SQLALCHEMY_DATABASE_URI"] else func.array_agg

    data_query = (
        data_query.filter(models.SubassemblyRequest.validation_lot_name != "LEGACY")
        .with_entities(
            models.SubassemblyRequest.id,
            models.SubassemblyRequest.name,
            models.SubassemblyDefinition.name,
            models.SubassemblyRequest.priority,
            models.SubassemblyRequest.validation_lot_name,
            models.SubassemblyRequest.created_date,
            creator.c.name,
            models.SubassemblyRequest.quantity,
            func.count(models.Subassembly.id).label("num_subassemblies"),
            agg_function(models.Subassembly.name).label("subassemblies"),
            agg_function(models.Subassembly.id).label("subassembly_ids"),
            models.MaskhubUser.name,
            models.SubassemblyRequest.subassembly_process,
            models.SubassemblyRequest.system,
            models.SubassemblyRequest.is_archived,
            models.SubassemblyRequest.is_approved,
        )
        .group_by(models.SubassemblyRequest.id, models.SubassemblyDefinition.name, creator.c.name, models.MaskhubUser.name)  # noqa
    )

    data = data_query.all()

    return data


def _convert_list_to_dict_and_merge(mh_data):
    subassembly_names = list(set(chain.from_iterable(item[9] or [] for item in mh_data)))
    mfg_order_names = [f"SAR-{item[0]}" for item in mh_data]
    mapping_base = get_current_workflow_steps(subassembly_names, mfg_order_names) or {}
    subassembly_details = {r["Subassembly"]: (r["Current Workflow Step"], r["Hold Reason"], r["Status"]) for r in mapping_base}
    subassembly_request_details = {
        int(r["id"].replace("SAR-", "")): (r["status"], r["approved_date"], r["completed_date"]) for r in mapping_base
    }
    data_dict = [
        {
            "id": item[0],
            "name": item[1],
            "definition_name": item[2],
            "priority": item[3],
            "validation_lot_name": item[4],
            "requested_date": item[5].replace(tzinfo=timezone.utc).astimezone(PST_TZ),
            "requested_by": item[6],
            "status": subassembly_request_details.get(item[0], ("", "", ""))[0] or "To-Do",
            "quantity": item[7],
            "num_subassemblies": [
                item[8],
                [(sa, val, subassembly_details.get(sa, ("", "", ""))) for sa, val in zip(item[9] or [], item[10] or []) if sa],
            ],
            "subassemblies_to_build": sum(
                1
                for sa in item[9] or []
                if subassembly_details.get(sa, ("", "", ""))[0] == "SA-Kitting" and subassembly_details.get(sa, ("", "", ""))[2] == "Active"
            ),
            "subassemblies_in_progress": sum(
                1
                for sa in item[9] or []
                if subassembly_details.get(sa, ("", "", ""))[0] != "SA-Kitting"
                and subassembly_details.get(sa, ("", "", ""))[2] == "Active"
                and subassembly_request_details.get(item[0], ("", "", ""))[0] != "Completed"  # noqa
            ),
            "subassemblies_completed": sum(
                1
                for sa in item[9] or []
                if subassembly_details.get(sa, ("", "", ""))[2] == "Issued"
                or subassembly_details.get(sa, ("", "", ""))[2] == "Closed"
                or subassembly_request_details.get(item[0], ("", "", ""))[0] == "Completed"
            ),
            "assigned_die_selector": item[11],
            "process": item[12],
            "system": item[13],
            "approved_date": subassembly_request_details.get(item[0], ("", "", ""))[1] or None,
            "completed_date": subassembly_request_details.get(item[0], ("", "", ""))[2] or None,
            "days_since_approval": int(
                round(
                    (
                        datetime.now(timezone.utc) - PST_TZ.localize(subassembly_request_details.get(item[0], ("", "", ""))[1])  # noqa
                    ).total_seconds()
                    / 3600
                    / 24,
                    0,
                )
            )
            if subassembly_request_details.get(item[0], ("", "", ""))[1]
            else None,
            "days_to_approval": int(
                round(
                    (
                        (PST_TZ.localize(subassembly_request_details.get(item[0], ("", "", ""))[1]))
                        - (item[5].replace(tzinfo=timezone.utc).astimezone(PST_TZ))  # noqa
                    ).total_seconds()
                    / 3600
                    / 24,
                    0,
                )
            )
            if subassembly_request_details.get(item[0], ("", "", ""))[1]
            else None,
            "days_approval_to_completion": int(
                round(
                    (
                        (PST_TZ.localize(subassembly_request_details.get(item[0], ("", "", ""))[2]))
                        - (PST_TZ.localize(subassembly_request_details.get(item[0], ("", "", ""))[1]))  # noqa
                    ).total_seconds()
                    / 3600
                    / 24,
                    0,
                )
            )
            if subassembly_request_details.get(item[0], ("", "", ""))[2]
            else None,
            "days_requested_to_completion": int(
                round(
                    (
                        (PST_TZ.localize(subassembly_request_details.get(item[0], ("", "", ""))[2]))
                        - (item[5].replace(tzinfo=timezone.utc))  # noqa
                    ).total_seconds()
                    / 3600
                    / 24,
                    0,
                )
            )
            if subassembly_request_details.get(item[0], ("", "", ""))[2]
            else None,
            "is_archived": item[14],
            "on_hold": any(subassembly_details.get(sa, ("", "", ""))[0] == "On-Hold" for sa in item[9] or []),
        }
        for item in mh_data
    ]
    status_priority = {
        "In Progress": 0,
        "To-Do": 1,
        "Completed": 2,
    }
    past_date = datetime(1970, 1, 1)
    sorted_data_dict = sorted(
        data_dict,
        key=lambda x: (
            status_priority.get(x["status"], float("inf")),
            x.get("priority") or float("inf"),
            -((x.get("completed_date") or past_date).timestamp()),
            -((x.get("approved_date") or past_date).timestamp()),
        ),
    )

    return sorted_data_dict


def _apply_mes_based_filter(table_data, filters):
    completed_on_or_after_date = request.args.get("completed_on_or_after_date")
    completed_on_or_before_date = request.args.get("completed_on_or_before_date")
    completed_on_or_after_date = (
        datetime.strptime(completed_on_or_after_date, "%Y-%m-%d").date() if completed_on_or_after_date else (PST_NOW - timedelta(days=7))
    )  # noqa
    completed_on_or_before_date = (
        datetime.strptime(completed_on_or_before_date, "%Y-%m-%d").date() if completed_on_or_before_date else PST_NOW
    )  # noqa

    if filters:
        requested_status = request.args.getlist("status")
        if requested_status:
            table_data = [d for d in table_data if d.get("status") in requested_status]

        on_hold = request.args.getlist("on_hold")
        if on_hold:
            if request.args.getlist("on_hold") == ["True"]:
                on_hold = True
            elif request.args.getlist("on_hold") == ["False"]:
                on_hold = False
            table_data = [d for d in table_data if d.get("on_hold") == on_hold]

        table_data = [
            d
            for d in table_data
            if d.get("completed_date") is None
            or (
                isinstance(d.get("completed_date"), datetime)
                and completed_on_or_after_date <= d["completed_date"].date() <= completed_on_or_before_date
            )
        ]

    return table_data


def _aggregate_fields(mh_data):
    keys = [
        "id",
        "quantity",
        "num_subassemblies",
        "subassemblies_to_build",
        "subassemblies_in_progress",
        "subassemblies_completed",
        "approved_date",
        "completed_date",
        "days_since_approval",
        "days_to_approval",
        "days_approval_to_completion",
        "days_requested_to_completion",
    ]
    totals = {key: 0 for key in keys}

    for d in mh_data:
        for key in keys:
            if (
                "hrs" in key
                or "quantity" in key
                or "time" in key
                or "days" in key
                or "subassemblies" in key
                and "num_subassemblies" not in key
            ):  # noqa
                totals[key] += d.get(key, 0) if d.get(key) else 0
            elif "num_subassemblies" in key:
                totals[key] += d.get(key, 0)[0] if d.get(key) else 0
            else:
                totals[key] += 1 if d.get(key) else 0

    avg_days_to_approval = int(round(totals["days_to_approval"] / totals["approved_date"] if totals["approved_date"] > 0 else 0, 2))
    avg_days_approval_to_completion = (
        int(round(totals["days_approval_to_completion"] / totals["completed_date"] if totals["completed_date"] > 0 else 0, 2))  # noqa
    )
    avg_days_requested_to_completion = (
        int(round(totals["days_requested_to_completion"] / totals["completed_date"] if totals["completed_date"] > 0 else 0, 2))  # noqa
    )

    return [
        totals["id"],
        avg_days_to_approval or "-",
        avg_days_approval_to_completion or "-",
        avg_days_requested_to_completion or "-",
        totals["quantity"],
        totals["num_subassemblies"],
        totals["subassemblies_to_build"],
        totals["subassemblies_in_progress"],
        totals["subassemblies_completed"],
    ]


def _reorder_table_data(table_data, column_list_and_order):
    ordered_data = [_reorder_dict(d, column_list_and_order) for d in table_data]

    return ordered_data


def _reorder_dict(d, key_order):
    return {key: d[key] for key in key_order if key in d}
