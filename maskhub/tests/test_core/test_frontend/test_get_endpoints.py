"""
This test just iterates over each route known to Flask, and issues an HTTP GET with some basic settings.
In other words, it tests every URL pattern in the app.
This is a smoke test that mostly will detect things like broken templates or broken views.
Try to avoid using SKIP if you can!
"""

from flask import url_for, current_app
from bs4 import BeautifulSoup
import pytest
from maskhub import models
from maskhub.analysis_functions.measurement import device_group_column_mean

# TODO: get rid of some of these - our goal should be to test all endpoints!
# Most of these entries are here because populate is not populating the tables
SKIP = {
    # Miscellaneous
    "frontend.prometheus_sd_config",
    "frontend.device_find",
    "frontend.favicon",
    "frontend.job_table_mini",
    "frontend.profile",
    "frontend.sql_hash",
    "frontend.sql_csv",
    "frontend.wafer_map_die",
    "frontend.test_station_utilization_excel",
    "frontend.attachments_search_lookup",
    "frontend.measurements_add_to_dataset_search_lookup",
    "frontend.retest_run_runfile",
    # Metrology
    "frontend.metrologyrequest_show_expandable_list",
    "frontend.metrologyrequest_display_other",
    "frontend.metrologyrequest_download_other",
    "frontend.metrologyrequest_send_image",
    "frontend.metrologyrequest_download_json",
    "frontend.metrologyrequest_edit_confirmation",
    # Cloudjob model - will remove all these after streamlining cloudjobs
    "frontend.cloudjob",
    "frontend.cloudjob_trigger_dummy_job",
    "frontend.cloudjob_exception",
    "frontend.cloudjob_logs",
    "frontend.cloudjob_attachments",
    "frontend.cloudjob_attachments_cloudjob_infinite_scroll",
    "frontend.cloudjob_attachments_cloudjob_attachments_infinite_scroll",
    # Dataset drilldown endpoints
    "frontend.dataset_get_experiment_recipe",
    "frontend.get_batch_analysis_drilldown_prompt",
    # Test Requests
    "frontend.show_nested_select",
    "frontend.trigger_runfile_generation_job",
    "frontend.get_mes_submission_form",
    "frontend.load_mes_lot_data",
    # Status changed models
    "frontend.standardteststatuschange_search",
    "frontend.subassemblytestrequeststatuschange_search",
    "frontend.validationlotstatuschange_search",
    # Download stream causing app context issues
    "frontend.download_stream",
    # Nested ???
    "frontend.spec_limit_show_nested_select",
}

SPECIAL_CASE = {
    "frontend.heuristics_badge": {"measurement_id": 1},
    "frontend.measurement_feed": {"latest_measurement_id": 1, "measurement_count": 1},
    "frontend.count": {
        "parent_class": "project",
        "parent_id": 1,
        "child_class": "measurement",
    },
    "frontend.breadcrumb": {"model_name": "die", "id": 1},
    "frontend.wafer_map_die": {"die_id": 1, "index": 1},
    "frontend.download": {"model": "device", "obj_id": 1},
    "frontend.download_stream": {"model": "device", "obj_id": 1},
    "frontend.run_runfile_tab": {"run_id": 1},
    "frontend.lookup": {"model_name": "mask", "target_field": "project_id"},
    "frontend.lookup_preview": {"model_name": "mask", "project_id": 1},
    "frontend.lookup_scroll": {"model_name": "mask"},
    "frontend.analyze_data_form": {"obj_name": "measurement"},
    "frontend.get_default_args_for_analysis_function": {
        "function_name": device_group_column_mean.__name__,
        "obj_name": models.Measurement.model_name,
    },
    "frontend.batch_polygons": {"cell_ids": [1]},
    "frontend.measurement_raw": {"view": 1},
    "frontend.get_dataset_drilldown": {"wafer_name": "wafer", "dataset_id": 1, "coordinates": "-2,1"},
    "frontend.dataset_drilldown_get_analysis_default_args": {
        "function_name": device_group_column_mean.__name__,
        "obj_name": models.Measurement.model_name,
    },
    "frontend.dataset_drilldown_filter": {"dataset_id": 1, "coordinates": "-2, 1", "wafer_name": "wafer"},
    "frontend.subassemblydefinitions_expand_subdies": {"field_name": "subdie_id"},
    "frontend.optical_path_expand_field": {"field_name": "subassembly_definition_id"},
    "frontend.subassemblydefinitions_expand_fieldlist": {"field_name": "subdie_id"},
    "frontend.subassembly_test_request_expandable_field": {"field_name": "subassembly_id"},
    "frontend.wafers_expand_fieldlist": {"field_name": "reference_wafer_id"},
    "frontend.subassembly_definition_standard_test_expand_fieldlist": {"field_name": "test_station_id"},
    "frontend.test_station_group_expand_fieldlist": {"field_name": "test_station_id"},
    "frontend.wafer_receive_requests_show_expandable_list": {"field_name": "wafer_names"},
    "frontend.mes_container_details": {"material": "C"},
    "frontend.mes_pqf_container_details": {"material": "C"},
    "frontend.attachment_get_image": {"attachment_id": "3"},
}


@pytest.fixture
def rules(app):
    return [
        rule
        for rule in sorted(app.url_map.iter_rules(), key=lambda x: x.endpoint)
        if (rule.endpoint.startswith("frontend.") and "GET" in rule.methods and rule.endpoint not in SKIP)
    ]


def test_most_frontend_views(rules, aclient, populated, jwt_user, mocker):
    """Basic test to see that all endpoints return HTTP 200 OK"""
    for rule in rules:
        args = {arg: "1" for arg in rule.arguments}
        args.update(SPECIAL_CASE.get(rule.endpoint, {}))

        url = url_for(rule.endpoint, **args)
        print(f"Testing {url} ({rule.endpoint})", args)
        response = aclient.get(url)
        assert response.status_code == 200, f"url={url}\nresponse.data={response.data}"


def _get_page(aclient, model, method):
    """Fetches the edit/new page"""
    response = aclient.get(current_app.frontend.get_crud(model.model_name).url(method, 1))
    assert response.status_code == 200
    return BeautifulSoup(response.data, "html.parser")


def test_new(aclient, populated, jwt_user, mocker):
    """Test that we can create objects through the frontend"""
    page = _get_page(aclient, models.Lot, "new")
    print(page)
