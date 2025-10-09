import csv
import math
import io
import pytz
from datetime import datetime, timezone
from flask import (
    current_app,
    request,
    redirect,
    render_template,
    flash,
    send_file,
)
from sqlalchemy import func, select, or_, cast, Integer, Text, case
from sqlalchemy.sql import literal_column

from maskhub import models
from maskhub.mes.queries import get_wip_report_data
from maskhub.entities.test_request.enums import TestRequestStatus
from maskhub.entities.test_request.test_request_form import AggregatedViewFilterForm
from maskhub.entities.test_request.configuration import departments as department_mapping


PLANNING_VIEW_COLUMN_LIST_AND_ORDER = [
    "test_request_id",
    "validation_lot_name",
    "vendor_lot_id",
    "mask_name",
    "hours_since_creation",
    "hours_until_test_approval",
    "hours_here",
    "hours_since_test_approval",
    "dispatcher_priority",
    "dispatcher_comments",
    "needed_by_date",
    "test_goal",
    "compatible_stations",
    "ran_on_test_station",
    "wafer_count",
    "est_test_time",
    "runs_count",
    "total_active_run_time",
    "test_request_owner",
    "test_request_type",
    "test_type",
    "test_subtype",
    "department",
    "arrival_date",
    "status",
    "mes_current_step",
    "priority",
    "engineering_hold",
    "is_npi",
    "is_planned",
    "is_moved",
]


PLANNING_VIEW_TEST_REQUEST_STATUSES = [
    TestRequestStatus.test_definition_inbox.name,
    TestRequestStatus.pre_queue.name,
    TestRequestStatus.test_queue.name,
    TestRequestStatus.engineering_testing.name,
    TestRequestStatus.testing_in_progress.name,
]


def get_planning_view():
    test_types = request.args.getlist("test_type")
    test_subtypes = request.args.getlist("test_subtype")
    test_request_types = request.args.getlist("test_request_type")
    maskhub_statuses = request.args.getlist("maskhub_status")
    mask_names = request.args.getlist("mask_name")
    departments = request.args.getlist("department")
    test_goals = request.args.getlist("test_goal")
    mes_current_step = request.args.getlist("mes_current_step")
    completion_start_date = request.args.get("completion_start_date")
    completion_end_date = request.args.get("completion_end_date")
    hours_here = request.args.getlist("hours_here")
    compatible_stations = request.args.getlist("compatible_stations")
    engineering_hold = request.args.getlist("engineering_hold")
    is_npi = request.args.getlist("is_npi")
    is_planned = request.args.getlist("is_planned")
    is_moved = request.args.getlist("is_moved")

    if completion_start_date or completion_end_date:
        completed_test_request_ids = _get_completed_test_request_ids_on_or_after(completion_start_date, completion_end_date)
    else:
        completed_test_request_ids = []

    form = AggregatedViewFilterForm(
        get_table_data(
            column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
            test_request_statuses=PLANNING_VIEW_TEST_REQUEST_STATUSES,
            filters=False,
        )[0],
        department_mapping=department_mapping,
        test_type=test_types,
        test_subtype=test_subtypes,
        test_request_type=test_request_types,
        maskhub_status=maskhub_statuses,
        mask_name=mask_names,
        department=departments,
        test_goal=test_goals,
        mes_current_step=mes_current_step,
        completion_start_date=completion_start_date,
        completion_end_date=completion_end_date,
        hours_here=hours_here,
        compatible_stations=compatible_stations,
        engineering_hold=engineering_hold,
        is_npi=is_npi,
        is_planned=is_planned,
        is_moved=is_moved,
    )

    table_data, aggregated_values = get_table_data(
        column_list_and_order=PLANNING_VIEW_COLUMN_LIST_AND_ORDER,
        test_request_statuses=PLANNING_VIEW_TEST_REQUEST_STATUSES,
        completed_test_request_ids=completed_test_request_ids,
        filters=True,
    )

    return render_template(
        "test_request/planning_view/planning_view.html",
        table_data=table_data,
        aggregated_values=aggregated_values,
        department_mapping=department_mapping,
        completed_test_request_ids=completed_test_request_ids,
        form=form,
    )


def save_form_input():
    form = request.form

    test_request_ids = [item.strip("-ENG").strip("-NPI").strip("-ENG-NPI") for item in form.getlist("test_request_ids")]
    dispatcher_priority = [item if item.strip() else None for item in form.getlist("dispatcher_priority")]
    dispatcher_comments = [item.replace("\r\n", "").strip() for item in form.getlist("dispatcher_comments")]
    priority = [item if item.strip() else None for item in form.getlist("priority")]
    is_planned = _filter_checkbox_list(form.getlist("is_planned"))
    is_moved = _filter_checkbox_list(form.getlist("is_moved"))

    test_requests = models.TestRequest.query.filter(models.TestRequest.id.in_(test_request_ids))
    test_request_mapping = {str(tr.id): tr for tr in test_requests}
    test_request_records_to_update = []

    if dispatcher_priority and dispatcher_comments and test_request_ids and priority and is_planned and is_moved:
        request_priority_order = list(zip(test_request_ids, priority, dispatcher_priority, dispatcher_comments, is_planned, is_moved))

        for (
            test_request_id,
            priority,
            dispatcher_priority,
            dispatcher_comments,
            is_planned,
            is_moved,
        ) in request_priority_order:
            test_request = test_request_mapping[test_request_id]
            test_request.priority = priority
            test_request.dispatcher_priority = dispatcher_priority
            test_request.dispatcher_comments = dispatcher_comments
            test_request.is_planned = _str_to_bool(is_planned)
            test_request.is_moved = _str_to_bool(is_moved)
            test_request_records_to_update.append(test_request)

    elif is_moved:
        request_priority_order = list(zip(test_request_ids, is_moved))
        for test_request_id, is_moved in request_priority_order:
            test_request = test_request_mapping[test_request_id]
            test_request.is_moved = _str_to_bool(is_moved)
            test_request_records_to_update.append(test_request)

    models.db.session.add_all(test_request_records_to_update)
    models.db.session.commit()
    flash("Successfully saved the Planning Board input.")

    return redirect(request.referrer)


def download_aggregated_view_report():
    column_list_and_order = PLANNING_VIEW_COLUMN_LIST_AND_ORDER
    test_request_statuses = PLANNING_VIEW_TEST_REQUEST_STATUSES

    completion_start_date = request.args.get("completion_start_date")
    completion_end_date = request.args.get("completion_end_date")

    if completion_start_date or completion_end_date:
        completed_test_request_ids = _get_completed_test_request_ids_on_or_after(completion_start_date, completion_end_date)
    else:
        completed_test_request_ids = []

    table_data = get_table_data(
        column_list_and_order=column_list_and_order,
        test_request_statuses=test_request_statuses,
        filters=True,
        completed_test_request_ids=completed_test_request_ids,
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
            download_name=f"planning_data_{datetime.today().strftime('%Y-%m-%d')}.csv",
        )
    else:
        flash("Nothing to download.", category="warning")
        return redirect(request.referrer, code=200)


def get_table_data(
    column_list_and_order: list,
    test_request_statuses: list,
    filters: bool,
    completed_test_request_ids: list = [],
):
    test_request_mh_data = _get_test_requests_aggregated_view_data_maskhub(filters=filters, test_request_statuses=test_request_statuses)
    mes_data = get_wip_report_data(tuple(str(item[0]) for item in test_request_mh_data))
    merged_table_data = _merge_maskhub_mes_data(mes_data, test_request_mh_data, completed_test_request_ids)
    mes_filtered_data = _apply_mes_based_filter(merged_table_data, filters=filters)
    aggregated_values = _aggregate_fields(mes_filtered_data)
    reordered_table_data = _reorder_table_data(mes_filtered_data, column_list_and_order)
    return reordered_table_data, aggregated_values


def _get_test_requests_aggregated_view_data_maskhub(filters: bool, test_request_statuses: list):
    test_types = []
    test_subtypes = []
    test_request_types = []
    maskhub_statuses = []
    mask_names = []
    departments = []
    completed_test_request_ids = []
    compatible_stations = []
    engineering_hold = []
    is_npi = []
    is_planned = []
    is_moved = []

    if request.args.get("completion_start_date") or request.args.get("completion_end_date"):
        completed_test_request_ids = _get_completed_test_request_ids_on_or_after(
            request.args.get("completion_start_date"), request.args.get("completion_end_date")
        )

    if filters:
        if request.args.get("update"):
            if request.args.get("test_type"):
                test_types = request.args.getlist("test_type")
            if request.args.get("test_subtype"):
                test_subtypes = request.args.getlist("test_subtype")
            if request.args.get("test_request_type"):
                test_request_types = request.args.getlist("test_request_type")
            if request.args.get("maskhub_status"):
                maskhub_statuses = request.args.getlist("maskhub_status")
            if request.args.get("mask_name"):
                mask_names = request.args.getlist("mask_name")
            if request.args.get("department"):
                departments = request.args.getlist("department")
                departments = _replace_values_with_keys(department_mapping, departments)
            if request.args.get("compatible_stations"):
                compatible_stations = request.args.getlist("compatible_stations")
            if request.args.get("engineering_hold"):
                engineering_hold = request.args.getlist("engineering_hold")
            if request.args.get("is_npi"):
                is_npi = request.args.getlist("is_npi")
            if request.args.get("is_planned"):
                is_planned = request.args.getlist("is_planned")
            if request.args.get("is_moved"):
                is_moved = request.args.getlist("is_moved")

    agg_function = func.group_concat if "sqlite" in current_app.config["SQLALCHEMY_DATABASE_URI"] else func.array_agg

    station_subquery = (
        select(
            models.test_request_station_compatibility.c.test_request_id,
            agg_function(models.TestStation.name).label("compatible_test_stations"),
        )
        .join(
            models.TestStation,
            models.test_request_station_compatibility.c.test_station_id == models.TestStation.id,
        )
        .group_by(models.test_request_station_compatibility.c.test_request_id)
        .subquery()
    )

    standard_test_station_subquery = (
        select(
            models.standard_test_test_station_association.c.standard_test_id,
            agg_function(models.TestStation.name).label("compatible_test_stations"),
        )
        .join(
            models.TestStation,
            models.standard_test_test_station_association.c.test_station_id == models.TestStation.id,
        )
        .group_by(models.standard_test_test_station_association.c.standard_test_id)
        .subquery()
    )

    last_queue_time_subquery = (
        models.TestRequestStatusChange.query.filter(models.TestRequestStatusChange.status == TestRequestStatus.pre_queue.name)
        .with_entities(
            models.TestRequestStatusChange.test_request_id.label("test_request_id"),
            func.max(models.TestRequestStatusChange.timestamp).label("queue_timestamp"),
        )
        .group_by(models.TestRequestStatusChange.test_request_id)
        .subquery()
    )

    if "sqlite" in current_app.config["SQLALCHEMY_DATABASE_URI"]:
        extracted_id_text = literal_column("''")
    else:
        extracted_id_text = func.regexp_replace(
            cast(models.TestRequest.meta["form_data"]["test_details"]["standard_device_list"], Text), "[^0-9]", "", "g"
        )

    safe_cast_id = case((extracted_id_text != "", cast(extracted_id_text, Integer)), else_=None)

    test_request_data_query = (
        models.TestRequest.query.join(models.Mask)
        .outerjoin(
            station_subquery,
            models.TestRequest.id == station_subquery.c.test_request_id,
        )
        .outerjoin(
            last_queue_time_subquery,
            models.TestRequest.id == last_queue_time_subquery.c.test_request_id,
        )
        .outerjoin(
            models.TestStation,
            models.TestRequest.ran_on_test_station_id == models.TestStation.id,
        )
        .join(models.MaskhubUser, models.TestRequest.requestor_id == models.MaskhubUser.id)
        .outerjoin(models.Run, models.TestRequest.id == models.Run.test_request_id)
        .outerjoin(models.StandardTest, safe_cast_id == models.StandardTest.id)
        .outerjoin(standard_test_station_subquery, models.StandardTest.id == standard_test_station_subquery.c.standard_test_id)
        .filter(
            or_(
                models.TestRequest.status.in_(test_request_statuses),
                models.TestRequest.id.in_(completed_test_request_ids),
            )
        )
    )

    if test_types:
        test_request_data_query = test_request_data_query.filter(
            models.TestRequest.meta["form_data"]["test_details"]["test_type"].astext.in_(test_types)
        )

    if test_subtypes:
        test_request_data_query = test_request_data_query.filter(
            models.TestRequest.meta["form_data"]["test_details"]["test_subtype"].astext.in_(test_subtypes)
        )

    if test_request_types:
        test_request_data_query = test_request_data_query.filter(
            models.TestRequest.meta["form_data"]["test_type"].astext.in_(test_request_types)
        )

    if mask_names:
        test_request_data_query = test_request_data_query.filter(models.Mask.name.in_(mask_names))

    if maskhub_statuses:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.status.in_(maskhub_statuses))

    if departments:
        test_request_data_query = test_request_data_query.filter(
            models.TestRequest.meta["form_data"]["overview"]["department"].astext.in_(departments)
        )
    if engineering_hold == ["True"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.on_hold.is_(True))
    if engineering_hold == ["False"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.on_hold.is_(False))

    if is_npi == ["True"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_npi.is_(True))
    if is_npi == ["False"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_npi.is_(False))

    if is_planned == ["True"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_planned.is_(True))
    if is_planned == ["False"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_planned.is_(False))

    if is_moved == ["True"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_moved.is_(True))
    if is_moved == ["False"]:
        test_request_data_query = test_request_data_query.filter(models.TestRequest.is_moved.is_(False))

    if compatible_stations:
        if compatible_stations == ["None"]:
            test_request_data_query = test_request_data_query.filter(station_subquery.c.compatible_test_stations.is_(None))
        else:
            test_request_data_query = test_request_data_query.filter(
                *[station_subquery.c.compatible_test_stations.any(station.strip()) for station in compatible_stations]
            )

    test_request_data_query = (
        test_request_data_query.with_entities(
            models.TestRequest.id,
            models.Mask.name,
            models.Mask.id,
            models.TestRequest.test_request_group_id,
            models.TestRequest.test_request_group_order,
            models.TestRequest.priority,
            models.TestRequest.dispatcher_priority,
            models.TestRequest.dispatcher_comments,
            models.TestRequest.needed_by_date,
            models.TestRequest.status,
            models.TestRequest.test_time,
            models.TestRequest.meta["form_data"]["test_type"].astext.label("test_request_type"),
            models.TestRequest.meta["form_data"]["test_details"]["test_type"].astext.label("test_type"),
            models.TestRequest.meta["form_data"]["test_details"]["test_subtype"].astext.label("test_subtype"),
            models.TestRequest.meta["form_data"]["material_details"]["wafer_id"].astext.label("wafer_ids"),
            models.TestRequest.meta["form_data"]["material_details"]["lot_description"].astext.label("validation_lot_name"),
            station_subquery.c.compatible_test_stations,
            models.TestRequest.meta["form_data"]["overview"]["department"].astext.label("department"),
            models.TestRequest.meta["form_data"]["material_details"]["lot_id"].astext.label("vendor_lot_id"),
            models.TestRequest.created,
            models.MaskhubUser.name,
            models.TestRequest.test_goal,
            last_queue_time_subquery.c.queue_timestamp,
            models.TestStation.name.label("ran_on_test_station"),
            func.count(models.Run.id).label("runs_count"),
            models.TestRequest.on_hold.label("engineering_hold"),
            models.TestRequest.meta["form_data"]["material_details"]["arrival"].astext.label("arrival_date"),
            models.TestRequest.is_npi,
            models.TestRequest.is_planned,
            models.TestRequest.is_moved,
            standard_test_station_subquery.c.compatible_test_stations,
            models.TestRequest.total_active_run_time,
        )
        .filter(models.TestRequest.status.not_in([TestRequestStatus.archived.name]))
        .group_by(
            models.TestRequest.id,
            models.Mask.name,
            models.Mask.id,
            models.TestRequest.test_request_group_id,
            station_subquery.c.compatible_test_stations,
            models.MaskhubUser.name,
            last_queue_time_subquery.c.queue_timestamp,
            models.TestStation.name,
            models.TestRequest.on_hold,
            standard_test_station_subquery.c.compatible_test_stations,
        )
        .order_by(models.TestRequest.dispatcher_priority)
    )

    test_request_data = test_request_data_query.all()
    return test_request_data


def _get_completed_test_request_ids_on_or_after(start_date: str, end_date: str) -> list[int]:
    pdt = pytz.timezone("America/Los_Angeles")

    query = models.TestRequest.query.join(models.TestRequestStatusChange).filter(
        models.TestRequestStatusChange.status == TestRequestStatus.completed.name
    )
    if start_date:
        local_start_date = pdt.localize(datetime.strptime(start_date, "%Y-%m-%d"))
        utc_start_date = local_start_date.astimezone(pytz.utc)
        query = query.filter(models.TestRequestStatusChange.timestamp >= utc_start_date)

    if end_date:
        local_end_date = pdt.localize(datetime.strptime(end_date, "%Y-%m-%d"))
        utc_end_date = local_end_date.astimezone(pytz.utc)
        query = query.filter(models.TestRequestStatusChange.timestamp <= utc_end_date)

    query = query.with_entities(models.TestRequest.id).distinct().all()
    return [tr.id for tr in query]


def _merge_maskhub_mes_data(mes_data, test_request_mh_data, completed_test_request_ids):
    result = []
    test_request_data_list = [
        {
            "test_request_id": _get_test_request_id_with_suffix(item),
            "mask_name": (item[1], item[2]),
            "test_request_group_id": item[3],
            "test_request_group_order": item[4],
            "priority": item[5],
            "dispatcher_priority": item[6],
            "dispatcher_comments": item[7].replace("\r\n", "").strip() if item[7] else None,
            "needed_by_date": item[8].strftime("%Y-%m-%d") if item[8] else "-",
            "status": item[9],
            "est_test_time": round(item[10], 2) if item[10] else None,
            "wafer_count": len(item[14].split(",")) if item[14] else None,
            "time_per_wafer": None if item[10] is None or not item[14] else math.ceil(float(item[10]) / len(item[14].split(","))),
            "test_request_type": item[11],
            "test_type": item[12],
            "test_subtype": item[13],
            "wafer_ids": item[14],
            "validation_lot_name": item[15],
            "compatible_stations": _get_compatible_stations(item),
            "department": item[17],
            "vendor_lot_id": item[18],
            "test_request_owner": item[20],
            "test_goal": item[21] if item[21] else "",
            "hours_since_test_approval": (
                round(
                    (datetime.now(timezone.utc) - item[22].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
                if item[22]
                else None
            ),
            "hours_until_test_approval": (
                round(
                    (item[22].replace(tzinfo=timezone.utc) - item[19].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
                if item[22] and item[19]
                else None
            ),
            "hours_since_creation": (
                round(
                    (datetime.now(timezone.utc) - item[19].replace(tzinfo=timezone.utc)).total_seconds() / 3600,
                    2,
                )
                if item[19]
                else None
            ),
            "hours_here": None,
            "mes_current_step": "",
            "ran_on_test_station": item[23],
            "runs_count": item[24],
            "engineering_hold": item[25],
            "arrival_date": item[26],
            "is_npi": item[27],
            "is_planned": item[28],
            "is_moved": item[29],
            "total_active_run_time": round(item[31] / 3600, 2) if item[31] else None,
        }
        for item in test_request_mh_data
    ]

    if mes_data:
        mes_data_dict = {item["test_request_id"]: item for item in mes_data}
        for item in test_request_data_list:
            key = item["test_request_id"].strip("-ENG").strip("-NPI").strip("-ENG-NPI")
            merged_item = {**item}
            if key in mes_data_dict:
                merged_item.update(mes_data_dict[key])
                merged_item["test_request_id"] = item["test_request_id"]
                result.append(merged_item)
            else:
                merged_item.update({"hours_here": None, "mes_current_step": ""})
                result.append(merged_item)
    else:
        result = test_request_data_list

    return result


def _get_compatible_stations(item):
    if isinstance(item[16], list) and item[16]:
        return ", ".join(item[16])
    elif item[30]:
        return ", ".join(item[30])
    else:
        return None


def _apply_mes_based_filter(table_data, filters):
    filters_to_apply = []
    if filters:
        mes_current_step = request.args.getlist("mes_current_step")
        hours_here = request.args.getlist("hours_here")
        if mes_current_step:
            filters_to_apply.append(lambda d: d.get("mes_current_step") in mes_current_step)
        if hours_here == ["Received"]:
            filters_to_apply.append(lambda d: d.get("test_request_type") == "Die" or d.get("hours_here") is not None)
        if hours_here == ["Not Received"]:
            filters_to_apply.append(lambda d: d.get("test_request_type") == "Die" or d.get("hours_here") is None)

    if filters_to_apply == []:
        return table_data
    else:
        return [d for d in table_data if all(condition(d) for condition in filters_to_apply)]


def _reorder_table_data(table_data, column_list_and_order):
    ordered_data = [_reorder_dict(d, column_list_and_order) for d in table_data]

    return ordered_data


def _reorder_dict(d, key_order):
    return {key: d[key] for key in key_order if key in d}


def _aggregate_fields(dict_list):
    keys = [
        "est_test_time",
        "wafer_count",
        "test_request_number",
        "wafer_ids",
        "total_active_run_time",
    ]
    totals = {key: 0 for key in keys}
    wafer_ids = set()

    for d in dict_list:
        for key in keys:
            if "number" in key:
                totals[key] += 1
            elif key == "wafer_ids":
                if d.get(key) is not None:
                    wafer_ids.update(d.get(key).split(","))
            else:
                totals[key] += d.get(key, 0) or 0

    total_hours_per_wafer = round(totals["est_test_time"] / totals["wafer_count"], 2) if totals["wafer_count"] > 0 else 0

    unique_wafer_ids = len(wafer_ids)
    total_capacity_hours = 720

    return [
        round(totals["est_test_time"], 2),
        totals["wafer_count"],
        total_hours_per_wafer,
        total_capacity_hours,
        totals["test_request_number"],
        unique_wafer_ids,
        round(totals["total_active_run_time"], 2),
    ]


def _replace_values_with_keys(d, lst):
    reverse_dict = {v: k for k, v in d.items()}
    return [reverse_dict.get(item, item) for item in lst]


def _get_test_request_id_with_suffix(item) -> str:
    result = ""

    if (str(item[9]) == TestRequestStatus.engineering_testing.name or item[25]) and item[27]:
        result = f"{str(item[0])}-ENG-NPI"
    elif str(item[9]) == TestRequestStatus.engineering_testing.name or item[25]:
        result = f"{str(item[0])}-ENG"
    elif item[27]:
        result = f"{str(item[0])}-NPI"
    else:
        result = str(item[0])

    return result


def _str_to_bool(s: str) -> bool:
    return s == "on"


def _filter_checkbox_list(ls: list[str]) -> list[str]:
    indices_checked = [i for i, val in enumerate(ls) if val == "on"]
    result = [ls[i] for i in range(len(ls)) if (i not in [x - 1 for x in indices_checked])]
    return result
