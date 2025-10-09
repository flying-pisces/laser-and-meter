from flask import flash, redirect, render_template, request
from maskhub import models
from maskhub.entities.measurement.forms import AddMeasurementsToDataset
from maskhub.entities.measurement.search import Search
from urllib.parse import parse_qs, urlparse


MAX_MEASUREMENTS_TO_ADD_TO_DATASET_AT_A_TIME = 200000


def add_to_dataset_search_lookup():
    request_url = urlparse(request.referrer)
    query_dict = parse_qs(request_url.query)

    if not query_dict:
        flash("Did not provide a search criteria.", category="warning")
        return redirect(request.referrer)

    search_context = Search()
    search_string = query_dict["search"][0]
    options = search_context.parse_options(False, search=search_string)
    query = search_context.query_with_metadata(options)["query"]

    num_items = query.with_entities(models.Measurement.id).count()
    if num_items == 0:
        flash("Did not find any measurements with the search criteria provided.", category="warning")
        return redirect(request.referrer)
    elif num_items > MAX_MEASUREMENTS_TO_ADD_TO_DATASET_AT_A_TIME:
        flash(
            f"Found more than {MAX_MEASUREMENTS_TO_ADD_TO_DATASET_AT_A_TIME} measurements. MaskHub is too scared to add them to a dataset.",  # noqa
            category="warning",
        )
        return redirect(request.referrer)
    else:
        measurement_ids = {measurement.id for measurement in query.all()}
        if not request.referrer:
            return measurement_ids
        return render_template(
            "measurement/add_measurements_to_dataset_via_search.html",
            measurement_ids=measurement_ids,
            form=AddMeasurementsToDataset(measurement_ids=",".join(map(str, measurement_ids))),
        )
