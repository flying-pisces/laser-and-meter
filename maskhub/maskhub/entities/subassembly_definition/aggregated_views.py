import io
import csv
from datetime import datetime, timezone
from flask import render_template, request, send_file, flash, redirect
from sqlalchemy import alias, not_, func, or_, case, and_

from maskhub import models
from maskhub.entities.subassembly_definition.forms import AggregatedViewFilterForm

PLANNING_VIEW_COLUMN_LIST_AND_ORDER = [
    "name",
    "purpose",
    "priority",
    "subdie_count",
    "mask_count",
    "need_by_date",
    "creator",
    "created_date",
    "hours_since_creation",
    "status",
    "reviewer",
    "review_date",
    "hours_since_reviewed",
    "designer",
    "workflow_name",
    "bom_name",
    "id",
]


def get_planning_view():
    status = request.args.getlist("status") or ["In-Design", "To-Review"]
    mask = request.args.getlist("mask")
    workflow_name = request.args.getlist("workflow_name")
    bom_name = request.args.getlist("bom_name")
    purpose = request.args.getlist("purpose")
    designer = request.args.getlist("designer")
    form = AggregatedViewFilterForm(
        get_table_data(
            column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
            filters=False,
        )[0],
        status=status,
        mask=mask,
        workflow_name=workflow_name,
        bom_name=bom_name,
        purpose=purpose,
        designer=designer,
    )
    table_data, aggregated_values = get_table_data(column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER, filters=True)

    return render_template(
        "subassembly_definition/aggregated_views/aggregated_view.html",
        table_data=table_data,
        aggregated_values=aggregated_values,
        form=form,
    )


def download_aggregated_view_report():
    column_list_and_order = PLANNING_VIEW_COLUMN_LIST_AND_ORDER

    table_data = get_table_data(
        column_list_and_order=[c for c in column_list_and_order if c != "id"],
        filters=True,
    )[0]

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


def save_priority():
    form = request.form

    ids = form.getlist("ids")
    priority = [item if item.strip() else None for item in form.getlist("priority")]

    definitions = models.SubassemblyDefinition.query.filter(models.SubassemblyDefinition.id.in_(ids))
    mapping = {str(tr.id): tr for tr in definitions}
    definition_records_to_update = []

    if priority and ids:
        definition_priority_order = list(zip(ids, priority))

        for (
            id,
            priority,
        ) in definition_priority_order:
            sad = mapping[id]
            sad.priority = priority
            definition_records_to_update.append(sad)

    models.db.session.add_all(definition_records_to_update)
    models.db.session.commit()
    flash("Updated subassembly definition priorities.")

    return redirect(request.referrer)


def get_table_data(column_list_and_order: list, filters: bool):
    subassembly_definition_mh_data = _get_subassembly_definitions_aggregated_view_data_maskhub(filters)
    subassembly_definition_data_list = _convert_list_to_dict(subassembly_definition_mh_data)
    aggregated_values = _aggregate_fields(subassembly_definition_data_list)
    reordered_table_data = _reorder_table_data(subassembly_definition_data_list, column_list_and_order)

    return reordered_table_data, aggregated_values


def _get_subassembly_definitions_aggregated_view_data_maskhub(filters: bool):
    status = ["In-Design", "To-Review"]
    mask = []
    workflow_name = []
    bom_name = []
    purpose = []
    designer_filter = []

    if filters:
        if request.args.get("update"):
            if request.args.get("status"):
                status = request.args.getlist("status")
            if request.args.get("mask"):
                mask = request.args.getlist("mask")
            if request.args.get("workflow_name"):
                workflow_name = request.args.getlist("workflow_name")
            if request.args.get("bom_name"):
                bom_name = request.args.getlist("bom_name")
            if request.args.get("purpose"):
                purpose = request.args.getlist("purpose")
            if request.args.get("designer"):
                designer_filter = request.args.getlist("designer")

    creator = alias(models.MaskhubUser, "creator")
    designer = alias(models.MaskhubUser, "designer")

    subassembly_definition_data_query = (
        models.SubassemblyDefinition.query.outerjoin(creator, creator.c.id == models.SubassemblyDefinition.creator_id)
        .outerjoin(designer, designer.c.id == models.SubassemblyDefinition.designer_id)
        .outerjoin(models.MaskhubUser, models.MaskhubUser.id == models.SubassemblyDefinition.reviewer_id)
        .outerjoin(
            models.subdie_subassembly_definition_association,
            models.subdie_subassembly_definition_association.c.subassembly_definition_id == models.SubassemblyDefinition.id,
        )
        .outerjoin(models.Subdie, models.subdie_subassembly_definition_association.c.subdie_id == models.Subdie.id)
        .outerjoin(models.Mask, models.Subdie.mask_id == models.Mask.id)
    )

    status_case = case(
        (models.SubassemblyDefinition.approval_status.is_(False), "Rejected"),
        (
            and_(
                models.SubassemblyDefinition.bom_name.is_not(None),
                models.SubassemblyDefinition.workflow_name.is_not(None),
                models.SubassemblyDefinition.approval_status.is_(True),
            ),
            "Completed",
        ),
        (
            and_(
                models.SubassemblyDefinition.approval_status.is_(True),
                or_(models.SubassemblyDefinition.bom_name.is_(None), models.SubassemblyDefinition.workflow_name.is_(None)),
            ),
            "In-Design",
        ),
        else_="To-Review",
    )

    if workflow_name:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(
            models.SubassemblyDefinition.workflow_name.in_(workflow_name)
        )

    if bom_name:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(models.SubassemblyDefinition.bom_name.in_(bom_name))

    if purpose:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(models.SubassemblyDefinition.purpose.in_(purpose))

    if mask:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(models.Mask.name.in_(mask))

    if designer_filter:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(designer.c.name.in_(designer_filter))

    subassembly_definition_data_query = subassembly_definition_data_query.with_entities(
        models.SubassemblyDefinition.purpose,
        models.SubassemblyDefinition.created_date,
        models.SubassemblyDefinition.last_changed_date,
        models.SubassemblyDefinition.id,
        models.SubassemblyDefinition.bom_name,
        models.SubassemblyDefinition.name,
        creator.c.name,
        models.SubassemblyDefinition.approval_status,
        models.MaskhubUser.name,
        models.SubassemblyDefinition.review_timestamp,
        models.SubassemblyDefinition.need_by_date,
        models.SubassemblyDefinition.workflow_name,
        status_case.label("status"),
        models.SubassemblyDefinition.priority,
        designer.c.name,
    ).filter(not_(models.SubassemblyDefinition.name.like("SAR-%")))
    if status:
        subassembly_definition_data_query = subassembly_definition_data_query.filter(status_case.in_(status))
    subassembly_definition_data_query = (
        subassembly_definition_data_query.add_columns(
            func.count(models.Mask.id).label("mask_count"), func.count(models.Subdie.id).label("subdie_count")
        )
        .group_by(
            models.SubassemblyDefinition.purpose,
            models.SubassemblyDefinition.created_date,
            models.SubassemblyDefinition.last_changed_date,
            models.SubassemblyDefinition.id,
            models.SubassemblyDefinition.bom_name,
            models.SubassemblyDefinition.name,
            creator.c.name,
            models.SubassemblyDefinition.approval_status,
            models.MaskhubUser.name,
            models.SubassemblyDefinition.review_timestamp,
            models.SubassemblyDefinition.need_by_date,
            models.SubassemblyDefinition.workflow_name,
            status_case,
            designer.c.name,
        )
        .order_by(
            status_case.desc(),
            models.SubassemblyDefinition.created_date.asc(),
        )
    )
    data = subassembly_definition_data_query.all()
    return data


def _convert_list_to_dict(
    subassembly_definition_mh_data,
):
    subassembly_definition_data_dict = [
        {
            "purpose": item[0],
            "created_date": item[1].strftime("%Y-%m-%d"),
            "last_changed_date": item[2].strftime("%Y-%m-%d"),
            "id": item[3],
            "bom_name": item[4],
            "name": item[5],
            "creator": item[6],
            "approval_status": item[7],
            "reviewer": item[8],
            "review_date": item[9].strftime("%Y-%m-%d") if item[9] else "-",
            "need_by_date": item[10].strftime("%Y-%m-%d") if item[10] else "-",
            "workflow_name": item[11],
            "hours_since_creation": (
                round(
                    (datetime.now(timezone.utc) - item[1].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
                if item[1]
                else None
            ),
            "hours_since_reviewed": (
                round(
                    (datetime.now(timezone.utc) - item[9].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
                if item[9]
                else None
            ),
            "status": item[12],
            "priority": item[13],
            "designer": item[14],
            "mask_count": item[15],
            "subdie_count": item[16],
        }
        for item in subassembly_definition_mh_data
    ]
    return subassembly_definition_data_dict


def _aggregate_fields(subassembly_definition_mh_data):
    keys = [
        "id",
        "approval_status",
        "hours_since_creation",
        "hours_since_reviewed",
    ]
    totals = {key: 0 for key in keys}

    for d in subassembly_definition_mh_data:
        for key in keys:
            if "approval" in key:
                totals[key] += 1 if d.get("approval_status") is True else 0
            elif "hours" in key:
                totals[key] += d.get(key, 0) or 0
            else:
                totals[key] += 1

    avg_hours_since_creation = round(totals["hours_since_creation"] / totals["id"], 2) if totals["id"] > 0 else 0
    total_reviewed = len([d for d in subassembly_definition_mh_data if d.get("hours_since_reviewed")])
    avg_hours_since_review = round(totals["hours_since_reviewed"] / total_reviewed, 2) if totals["id"] > 0 and total_reviewed else 0  # noqa

    return [totals["id"], totals["approval_status"], avg_hours_since_creation, avg_hours_since_review]


def _reorder_table_data(table_data, column_list_and_order):
    ordered_data = [_reorder_dict(d, column_list_and_order) for d in table_data]

    return ordered_data


def _reorder_dict(d, key_order):
    return {key: d[key] for key in key_order if key in d}
