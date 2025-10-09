from datetime import datetime
import io
from flask import (
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
import pandas as pd
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.mes.forms import (
    WaferDetailsForm,
    CarrierDetailsForm,
    SetLocationForm,
    PrintLabel,
    WaferTrackingForm,
    ToolTransactionDatesForm,
    LocationSettingForm,
    MaterialCheckoutForm,
    T0SAInventoryManagementForm,
    PQFMaterialMoves,
    PQFLotSplits,
)
from maskhub.mes.queries import (
    execute_mes_query,
    container_all_details_query,
    carrier_all_details_query,
    wafer_tracking_info_query,
    pqf_wafer_all_details_query,
)
from maskhub.mes.tool_transactions import A_WEEK_AGO, CURRENT_TIME, get_plots_and_summaries_by_tools
from maskhub.mes.api_calls import (
    print_label_in_mes,
    set_carrier_location_in_mes,
    submit_mes_transaction,
    update_t0sa_inventory,
    conduct_pqf_material_moves,
    split_pqf_wafers_into_lot,
)


def init(bp):
    bp.add_url_rule(
        "/mes/homepage",
        endpoint="mes_homepage",
        view_func=homepage,
    )
    bp.add_url_rule(
        "/mes/get_container_details_form",
        endpoint="mes_get_container_details_form",
        view_func=get_container_details_form,
    )
    bp.add_url_rule(
        "/mes/post_container_details_form",
        endpoint="mes_post_container_details_form",
        view_func=post_container_details_form,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/mes/get_carrier_details_form",
        endpoint="mes_get_carrier_details_form",
        view_func=get_carrier_details_form,
    )
    bp.add_url_rule(
        "/mes/post_carrier_details_form",
        endpoint="mes_post_carrier_details_form",
        view_func=post_carrier_details_form,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/mes/set_location_carriers",
        endpoint="mes_set_location_carriers",
        view_func=mes_set_location_carriers,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/mes/print_label",
        endpoint="mes_print_label",
        view_func=mes_print_label,
        methods=["POST"],
    )
    bp.add_url_rule(
        "/mes/get_wafer_tracking_info_form",
        endpoint="mes_get_wafer_tracking_info_form",
        view_func=get_wafer_tracking_info_form,
        methods=["GET"],
    )
    bp.add_url_rule(
        "/mes/get_wafer_tracking_info_form_with_args",
        endpoint="mes_get_wafer_tracking_info_form_with_args",
        view_func=get_wafer_tracking_info_form_with_args,
        methods=["GET"],
    )
    bp.add_url_rule(
        "/mes/wafer_tracking_info_download",
        endpoint="mes_wafer_tracking_info_download",
        view_func=mes_wafer_tracking_info_download,
        methods=["GET"],
    )
    bp.add_url_rule(
        "/mes/get_tool_transactions_report",
        endpoint="mes_get_tool_transactions_report",
        view_func=mes_get_tool_transactions_report,
        methods=["GET"],
    )
    bp.add_url_rule(
        "/mes/location_setting_transaction",
        endpoint="mes_location_setting_transaction",
        view_func=mes_location_setting_transaction,
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/mes/t0sa_inventory_management",
        endpoint="mes_t0sa_inventory_management",
        view_func=mes_t0sa_inventory_management,
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/mes/pqf_material_moves",
        endpoint="mes_pqf_material_moves",
        view_func=mes_pqf_material_moves,
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/mes/pqf_wafer_details",
        endpoint="mes_pqf_container_details",
        view_func=mes_pqf_container_details,
        methods=["GET"],
    )
    bp.add_url_rule(
        "/mes/pqf_lot_splitting",
        endpoint="mes_pqf_lot_splitting",
        view_func=mes_pqf_lot_splitting,
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/mes/material_checkout",
        endpoint="mes_material_checkout",
        view_func=mes_material_checkout,
        methods=["GET", "POST"],
    )
    bp.add_url_rule(
        "/mes/container_details",
        endpoint="mes_container_details",
        view_func=mes_container_details,
        methods=["GET"],
    )


def homepage():
    return render_template("mes/homepage.html")


def get_container_details_form():
    form = WaferDetailsForm()
    return render_template("mes/container_details.html", form=form)


def post_container_details_form():
    requestor_form = request.form

    if requestor_form.get("back"):
        flash("Canceled Wafer details action.", category="warning")
        return redirect(url_for("frontend.mes_homepage"))

    container_ids = _get_wafers_carriers_from_form(requestor_form.get("wafer_ids"))
    query = container_all_details_query()

    container_details_dic = _get_container_all_details_from_mes(ids=container_ids, query=query)

    message = ""

    if not requestor_form.get("wafer_ids").strip():
        message = "Tried to find details without providing wafer IDs."
    elif isinstance(container_details_dic, str) or len(container_details_dic) == 0:
        message = "Could not find MES data for the wafers you entered. Please check your Wafer IDs carefully."
    elif len(container_details_dic) != len(container_details_dic):
        message = "Could only find MES information for some wafers entered. Please check your Wafer IDs carefully."

    return render_template(
        "mes/container_details.html",
        container_details_dic=container_details_dic,
        message=message,
        form=WaferDetailsForm(requestor_form),
    )


def _get_wafers_carriers_from_form(names: str):
    return set(w.strip() for w in names.split(","))


def _get_container_all_details_from_mes(ids: set[str], query: str) -> dict[str, str]:
    if not ids:
        return None
    results = execute_mes_query(query, (tuple(ids),))
    if not results:
        return None
    results = {
        result["ContainerName"].strip(): tuple(value for key, value in result.items() if key != "ContainerName") for result in results
    }
    return results


def _get_carrier_all_details_from_mes(ids: set[str], query: str):
    return execute_mes_query(query, (tuple(ids),))


def get_carrier_details_form():
    form = CarrierDetailsForm()
    return render_template("mes/carrier_details.html", form=form)


def post_carrier_details_form():
    requestor_form = request.form

    if requestor_form.get("back"):
        flash("Canceled Carrier details action.", category="warning")
        return redirect(url_for("frontend.mes_homepage"))

    form_carrier_names = requestor_form.get("carrier_names")
    carrier_names = _get_wafers_carriers_from_form(form_carrier_names)
    query = carrier_all_details_query()

    carrier_details_data = _get_carrier_all_details_from_mes(ids=carrier_names, query=query)

    if carrier_details_data and not isinstance(carrier_details_data, str):
        valid_carrier_names = ",".join(list({cd["CarrierID"] for cd in carrier_details_data}))
    else:
        valid_carrier_names = ""

    message = ""

    if not requestor_form.get("carrier_names").strip():
        message = "Tried to find details without providing Carrier Names."
    elif isinstance(carrier_details_data, str) or len(carrier_details_data) == 0:
        message = "Could not find MES data for the Carriers you entered. Please check your Carrier Names carefully."
    elif len(carrier_names) != len({row["CarrierID"] for row in carrier_details_data}):
        message = "Could only find MES data for some Carriers entered. Please check your Carrier Names carefully."

    return render_template(
        "mes/carrier_details.html",
        carrier_details_data=carrier_details_data,
        message=message,
        form=CarrierDetailsForm(requestor_form),
        location_form=SetLocationForm(
            valid_carrier_names=valid_carrier_names,
            input_carrier_names=form_carrier_names,
            message=message,
        ),
        print_label_form=PrintLabel(carrier_names=valid_carrier_names, message=message),
    )


def mes_set_location_carriers():
    form = request.form
    valid_carriers = form.get("valid_carrier_names").split(",")
    input_carriers = form.get("input_carrier_names")
    message = form.get("message")
    location = form.get("location")

    successful_carriers = []
    for c in valid_carriers:
        response_code = set_carrier_location_in_mes(c.strip(), location)
        if response_code != 200:
            flash(f"Could not update location for {c}!", category="danger")
        else:
            successful_carriers.append(c)

    if successful_carriers:
        flash(
            f"Updated the location for Carriers: {successful_carriers}",
            category="success",
        )

    carrier_names = _get_wafers_carriers_from_form(input_carriers)
    query = carrier_all_details_query()

    carrier_details_data = _get_carrier_all_details_from_mes(ids=carrier_names, query=query)

    return render_template(
        "mes/carrier_details.html",
        carrier_details_data=carrier_details_data,
        message=message,
        form=CarrierDetailsForm(carrier_names=input_carriers),
        location_form=SetLocationForm(),
        print_label_form=PrintLabel(),
    )


def mes_print_label():
    label_form = request.form
    carrier_names = label_form.get("carrier_names")
    message = label_form.get("message")

    if label_form.get("hpa_carrier"):
        _print_label_call_api(carrier_names, "CarrierLabel", "HPA Warehouse")
    elif label_form.get("hpa_carrier_detail"):
        _print_label_call_api(carrier_names, "SubstratLabel254X6Inch", "HPA Warehouse")
    elif label_form.get("hpa_library"):
        _print_label_call_api(carrier_names, "LibraryLabel254X6Inch", "HPA Warehouse")
    elif label_form.get("pqf_carrier"):
        _print_label_call_api(carrier_names, "CarrierLabel", "PQF Warehouse")
    elif label_form.get("pqf_carrier_detail"):
        _print_label_call_api(carrier_names, "SubstratLabel254X6Inch", "PQF Warehouse")
    elif label_form.get("pqf_library"):
        _print_label_call_api(carrier_names, "LibraryLabel254X6Inch", "PQF Warehouse")

    carrier_names = _get_wafers_carriers_from_form(carrier_names)
    query = carrier_all_details_query()

    carrier_details_data = _get_carrier_all_details_from_mes(ids=carrier_names, query=query)

    return render_template(
        "mes/carrier_details.html",
        form=CarrierDetailsForm(carrier_names=carrier_names),
        carrier_details_data=carrier_details_data,
        location_form=SetLocationForm(),
        message=message,
        print_label_form=PrintLabel(),
    )


def _print_label_call_api(carrier_names: str, label_type, print_queue):
    carriers = carrier_names.split(",")
    successful_carriers = []
    for c in carriers:
        response_code = print_label_in_mes(c.strip(), 1, label_type, print_queue)
        if response_code != 200:
            flash(f"Could not print label for {c}!", category="danger")
        else:
            successful_carriers.append(c)

    if successful_carriers:
        flash(
            f"Printed the label for Carriers: {successful_carriers}",
            category="success",
        )


def get_wafer_tracking_info_form():
    form = WaferTrackingForm()
    return render_template("mes/wafer_tracking_info.html", form=form)


def get_wafer_tracking_info_form_with_args():
    form_query_parameters = request.args

    if form_query_parameters.get("back"):
        flash("Canceled Wafer Tracking Info action.", category="warning")
        return redirect(url_for("frontend.mes_homepage"))

    from_date = form_query_parameters.get("from_date")
    if from_date:
        from_date = datetime.strptime(from_date, "%Y-%m-%d")

    to_date = form_query_parameters.get("to_date")
    if to_date:
        to_date = datetime.strptime(to_date, "%Y-%m-%d")
    show_vendor_received_wafers_flag = form_query_parameters.get("vendor_received_wafers")
    show_shipped_wafers_flag = form_query_parameters.get("shipped_wafers")
    show_received_wafers_flag = form_query_parameters.get("received_wafers")

    query = wafer_tracking_info_query(
        show_vendor_received_wafers_flag,
        show_shipped_wafers_flag,
        show_received_wafers_flag,
    )

    data = _get_wafer_tracking_info(query, from_date, to_date)

    message = ""

    if data == "Could not connect to MES database.":
        message = data
    elif from_date == "" or to_date == "":
        message = "Tried to find wafer tracking info without To or From Date."
    elif data == []:
        message = "Could not find data for the provided dates."

    return render_template(
        "mes/wafer_tracking_info.html",
        form=WaferTrackingForm(
            from_date=from_date,
            to_date=to_date,
            vendor_received_wafers=show_vendor_received_wafers_flag,
            shipped_wafers=show_shipped_wafers_flag,
            received_wafers=show_received_wafers_flag,
        ),
        message=message,
        from_date=from_date,
        to_date=to_date,
        show_vendor_received_wafers_flag=show_vendor_received_wafers_flag,
        show_shipped_wafers_flag=show_shipped_wafers_flag,
        show_received_wafers_flag=show_received_wafers_flag,
        wafer_tracking_info_data=data,
    )


def _get_wafer_tracking_info(query: str, from_date: str, to_date: str):
    return execute_mes_query(query, (from_date, to_date))


def mes_wafer_tracking_info_download():
    form_query_parameters = request.args
    show_vendor_received_wafers_flag = form_query_parameters.get("show_vendor_received_wafers_flag")
    show_shipped_wafers_flag = form_query_parameters.get("show_shipped_wafers_flag")
    show_received_wafers_flag = form_query_parameters.get("show_received_wafers_flag")

    query = wafer_tracking_info_query(
        show_vendor_received_wafers_flag,
        show_shipped_wafers_flag,
        show_received_wafers_flag,
    )
    wafer_tracking_info_data = _get_wafer_tracking_info(query, request.args.get("from_date"), request.args.get("to_date"))

    current_date = datetime.today().strftime("%Y-%m-%d")

    if isinstance(wafer_tracking_info_data, list):
        table = pd.DataFrame(wafer_tracking_info_data)

        return send_file(
            io.BytesIO(table.to_csv(index=False).encode()),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"wafer_tracking_info_{current_date}.csv",
        )
    else:
        return ""


def mes_get_tool_transactions_report():
    args = request.args
    start_date = datetime.strptime(args.get("start_date"), "%Y-%m-%d") if args.get("start_date") else A_WEEK_AGO
    end_date = datetime.strptime(args.get("end_date"), "%Y-%m-%d") if args.get("end_date") else CURRENT_TIME

    form = ToolTransactionDatesForm(start_date=start_date, end_date=end_date)

    if args and args.get("start_date") > args.get("end_date"):
        flash("End date must be greater than or equal to the start date.", category="danger")

    plots_and_summaries = get_plots_and_summaries_by_tools(start_date, end_date)

    return render_template(
        "mes/tool_transactions_report.html",
        form=form,
        rt_probers_plot=plots_and_summaries.get("RT Probers", {}).get("plot"),
        rt_probers_summary=plots_and_summaries.get("RT Probers", {}).get("summary"),
        rt_probers_summary_pct=plots_and_summaries.get("RT Probers", {}).get("proportions"),
        cryo_tools_plot=plots_and_summaries.get("Cryo Tools", {}).get("plot"),
        cryo_tools_summary=plots_and_summaries.get("Cryo Tools", {}).get("summary"),
        cryo_tools_summary_pct=plots_and_summaries.get("Cryo Tools", {}).get("proportions"),
        other_tools_plot=plots_and_summaries.get("Other Tools", {}).get("plot"),
        other_tools_summary=plots_and_summaries.get("Other Tools", {}).get("summary"),
        other_tools_summary_pct=plots_and_summaries.get("Other Tools", {}).get("proportions"),
    )


def mes_location_setting_transaction():
    form = LocationSettingForm()
    if request.method == "POST" and form.validate_on_submit():
        params = {
            "Container": list(set([c.strip() for c in form.material.data.split(",")])),
            "psiLocation": form.location.data,
            "Employee": get_current_user().username.split("@")[0],
            "Comments": form.comments.data or "",
        }
        response = submit_mes_transaction(params=params)
        if response and response.status_code == 200:
            flash(f"Successfully moved material {form.material.data} to location {form.location.data}.")
            form.material.data = ""
            form.location.data = ""
            form.comments.data = ""
        else:
            flash(f"There was an error submitting the transaction to MES: {getattr(response, 'text', None)}", category="danger")
    return render_template("mes/location_setting.html", form=form)


def mes_t0sa_inventory_management():
    form = T0SAInventoryManagementForm()
    if request.method == "POST" and form.validate_on_submit():
        try:
            int(form.quantity_consumed.data)
        except ValueError:
            flash("Quantity consumed provided must be an integer value.", category="danger")
            return render_template("mes/t0sa_inventory_management.html", form=form)
        params = {
            "Product": form.product.data,
            "Quantity": form.quantity_consumed.data,
            "Username": get_current_user().username.split("@")[0],
        }
        response = update_t0sa_inventory(params=params)
        if response and response.status_code == 200:
            flash(f"Successfully decreased quantity for product {form.product.data} by {form.quantity_consumed.data}.")
            form.product.data = ""
            form.quantity_consumed.data = ""
        else:
            flash(f"There was an error submitting the transaction to MES: {getattr(response, 'text', None)}", category="danger")
    return render_template("mes/t0sa_inventory_management.html", form=form)


def mes_pqf_material_moves():
    form = PQFMaterialMoves()
    if request.method == "POST" and form.validate_on_submit():
        task = form.task.data
        if task == "Carrier Move":
            params = {
                "Container": form.material.data.rstrip(","),
                "Path": form.path.data,
                "ToLocation": form.location.data,
                "Username": get_current_user().username.split("@")[0],
            }
        else:
            params = {
                "User": get_current_user().username.split("@")[0],
                "Task": form.task.data,
                "Resource": form.resource_name.data or "",
                "Location": form.location.data or "",
                "Path": form.path.data or "",
                "Containers": [{"WaferId": wid} for wid in _get_wafer_ids_to_move(form.material.data)],
            }
        response = conduct_pqf_material_moves(params=params, task=form.task.data)
        if response and response.status_code == 200:
            flash(f"Successfully moved material {form.material.data}.")
            form.material.data = ""
            form.task.data = ""
            form.resource_name.data = ""
            form.location.data = ""
            form.path.data = "300MM-BTO-FLOW"
        else:
            flash(f"There was an error submitting the transaction to MES: {getattr(response, 'text', None)}", category="danger")

    return render_template("mes/pqf_material_moves.html", form=form)


def mes_pqf_lot_splitting():
    form = PQFLotSplits()
    if request.method == "POST" and form.validate_on_submit():
        params = {
            "User": get_current_user().username.split("@")[0],
            "FilmType": form.film_type.data,
            "Resource": form.resource_name.data or "",
            "LotType": form.lot_type.data or "",
            "PrinterName": form.printer.data or "",
            "Containers": [{"WaferId": wid} for wid in _get_wafer_ids_to_move(form.material.data)],
        }
        response = split_pqf_wafers_into_lot(params=params)
        if response and response.status_code == 200:
            flash(response.text)
            form.material.data = ""
            form.resource_name.data = ""
            form.film_type.data = ""
            form.lot_type.data = ""
            form.printer.data = ""
        else:
            flash(f"There was an error submitting the transaction to MES: {getattr(response, 'text', None)}", category="danger")

    return render_template("mes/pqf_lot_splitting.html", form=form)


def mes_pqf_container_details():
    container_ids = request.args.get("material")
    container_ids = list(set([c.strip() for c in container_ids.split(",") if c]))
    query = pqf_wafer_all_details_query()
    container_details_dic = _get_container_all_details_from_mes(ids=container_ids, query=query)
    return render_template("mes/pqf_wafer_details_table.html", container_details_dic=container_details_dic)


def mes_material_checkout():
    form = MaterialCheckoutForm()
    if request.method == "POST" and form.validate_on_submit():
        mh_user = models.MaskhubUser.query.get_or_404(form.user.data)
        employee = mh_user.username.split("@")[0]
        params = {
            "Container": list(set([c.strip() for c in form.material.data.split(",")])),
            "psiLocation": "Checked-Out",
            "Employee": employee,
            "Comments": form.comments.data or "",
        }
        response = submit_mes_transaction(params=params)
        if response and response.status_code == 200:
            flash(f"Successfully checked-out material {form.material.data} to user {employee}.")
            form.material.data = ""
            form.user.data = ""
            form.comments.data = ""
        else:
            flash(f"There was an error submitting the transaction to MES: {getattr(response, 'text', None)}", category="danger")
    return render_template("mes/material_checkout.html", form=form)


def mes_container_details():
    container_ids = request.args.get("material")
    container_ids = list(set([c.strip() for c in container_ids.split(",") if c]))
    query = container_all_details_query()
    container_details_dic = _get_container_all_details_from_mes(ids=container_ids, query=query)
    return render_template("mes/container_details_table_with_header.html", container_details_dic=container_details_dic)


def _get_wafer_ids_to_move(wafer_ids: str):
    return list(set([wid.strip() for wid in wafer_ids.split(",")]))
