"""Code to generate all the POSTs and GETs required for a dummy database"""

import json
import os
import io
import time
import uuid

import requests
from datetime import datetime, timedelta, timezone
from flask import current_app
from pathlib import Path
from urllib.parse import urlsplit

from maskhub import models
from maskhub.entities.circuit.types import CircuitTypes
from maskhub.entities.subassembly_request.enums import SubassemblyProcess, Systems
import maskhub.entities.subassembly_test_request.enums as subassembly_test_request_enums
from maskhub.entities.validation_lot.enums import WaferTypes
from maskhub.entities.wafer_receive_request.enums import Foundries
from PIL import Image

API_V2 = "http://localhost:5000/api/v2"
API_V3 = "http://localhost:5000/api/v3"


class UnexpectedAPIResponseError(Exception):
    pass


def populate(pytest_client=None, include_waferless_mask=False, **kwargs):
    """Fully populates the database with junk"""
    client = PytestClient(pytest_client) if pytest_client else RequestsClient()
    apiv3_client = PytestClient(pytest_client, api_root=API_V3) if pytest_client else RequestsClient(api_root=API_V3)
    client.get("poll/database")

    # File handling
    test_data_root = current_app.config["TEST_DATA_ROOT"]

    _populate_heuristics(client)
    _populate_bulk_specs(client, test_data_root)
    _populate_spec_limit(client)

    project_id = _populate_project(client)

    testsite_id = _populate_testsite(client, project_id, test_data_root)
    mask_id = _populate_mask(client, project_id, testsite_id, test_data_root)
    validation_lot_id = _populate_validation_lot(client, mask_id)
    _ = _populate_wafer_receive_request(client, validation_lot_id)
    subdie_id, subdie_name = _populate_subdie(client, mask_id)
    dies = _populate_material(client, project_id)

    teststation_id = _populate_test_station(client, kwargs, project_id)
    _populate_test_station_group(client, teststation_id)

    _populate_metrology_station(client)
    _populate_metrology_station_update(client)
    _populate_metrology_request(client)
    _populate_metrology_step(client)

    run_id, plans = _start_run(client, project_id, mask_id, dies, test_data_root)
    _complete_run(client, plans, run_id, teststation_id, test_data_root)

    # In addition to the 16 triggered when creating the run, this will trigger two measurement analyses = 18 total
    _populate_additional_measurement_analysis(client, run_id)
    # This will trigger two wafer analyses = 20 total
    _populate_wafer_analysis(client)

    # This is a workaround for all the unit tests that use the populator and then assume there will only be one mask
    # Those tests should probably set up exactly what they need or be robust to changes like this
    # However, there are a lot of them to update...
    if include_waferless_mask:
        waferless_testsite_id = _populate_waferless_testsite(client, project_id)
        _populate_mask(
            client,
            project_id,
            waferless_testsite_id,
            test_data_root,
            suffix="_waferless",
        )

    _populate_layer_map(client, test_data_root)
    test_method_id = _populate_test_method(client)
    _populate_test_setting(client, test_method_id)
    _populate_standard_test(client, mask_id, test_data_root)
    test_request_group_id = _populate_test_request_group(client, "test_request_group_1", "A dummy test request group")
    _populate_test_request(client, mask_id, test_request_group_id, validation_lot_id)
    fiber_array_unit_id = _populate_fiber_array_unit(client)
    _populate_fau_part(client, fiber_array_unit_id)
    _populate_fiber(client, fiber_array_unit_id)
    _populate_port(client)

    subassembly_definition_id = _populate_subassembly_definition(client)
    subassembly_request_id = _populate_subassembly_request(client, subassembly_definition_id)
    _populate_sad_standard_test(client, subassembly_definition_id, teststation_id, test_data_root)
    subassembly_id = _populate_subassembly(client, subassembly_request_id)
    _populate_subassembly_test_request(client, subassembly_id)
    box_id = _populate_box(client, subassembly_id)
    optical_path_id = _populate_optical_path(client, subassembly_definition_id)
    subassembly_measurement_id = _create_subassembly_measurement(
        apiv3_client, teststation_id, project_id, run_id, subassembly_id, test_data_root
    )
    _create_optical_path_measurement(
        apiv3_client,
        teststation_id,
        project_id,
        run_id,
        subassembly_id,
        optical_path_id,
        test_data_root,
    )
    _populate_subassembly_analyses(client, subassembly_id)
    _populate_circuit(client, mask_id, subdie_name)
    _populate_study(client, mask_id, test_data_root)
    _create_dataset(client, run_id)
    _populate_attachment(
        client,
        "project_tiff",
        "project",
        project_id,
        _sample_tiff(),
        "tiff",
    )
    attachment_id = _populate_attachment(client, "mask_json", "mask", mask_id, _sample_json(), "json")
    _populate_attachment_analyses(client, attachment_id)
    chip_id = _populate_chip(client, subassembly_id, subdie_id, dies[0].get("id"))
    _create_crazy_measurement(
        apiv3_client,
        run_id,
        teststation_id,
        subassembly_measurement_id,
        subassembly_id,
        mask_id,
        optical_path_id,
        box_id,
        chip_id,
        dies,
        test_data_root,
    )
    _populate_analysis_via_post(client, test_data_root)
    _populate_dataset_analyses(client, models.DataSet.query.first().id)


def _populate_heuristics(client):
    for name, message, function in [
        ["Always green", "This should never happen", "is_bad"],
        ["Always break", "Always raises an exception", "exception_raiser"],
    ]:
        heuristic = {
            "name": name,
            "message": message,
            "function": function,
            "criteria": json.dumps({}),
            "parameters": json.dumps({}),
        }
        client.post("heuristics/", heuristic).get("id")


def _populate_bulk_specs(client, test_data_root):
    specs_list = os.path.join(test_data_root, "specs.csv")
    client.post("analysis_specs/bulk_new", files={"spec_bulk_new": specs_list})


def _populate_spec_limit(client):
    spec_limit = {
        "spec_id": 1,
        "analysis_function": "dataset_analysis_function_example",
        "analysis_key": "success",
        "bin_list_strategy": "First in List",
        "bin_limits": "[100, 150, 200]",
        "criteria": '{"dataset_id": 1}',
    }
    return client.post("spec_limit/", spec_limit).get("id")


def _populate_project(client):
    return client.post("projects/", {"name": "project", "owner_id": 1, "is_protected": False}).get("id")


def _populate_testsite(client, project_id, test_data_root):
    testsite = client.post(
        "testsites/",
        {
            "name": f"testsite_{project_id}",
            "project_id": project_id,
            "wafer_dies": json.dumps(
                [
                    {"x": 0, "y": 0, "mes_id": 1},
                    {"x": 0, "y": 1, "mes_id": 2},
                    {"x": 2, "y": 1, "mes_id": 3},
                    {"x": -1, "y": 2, "mes_id": 4},
                ]
            ),
            "die_size_x": "26",
            "die_size_y": "33",
            "die_offset_x": "-1",
            "die_offset_y": "0",
            "die_selection_presets": json.dumps(
                [
                    {
                        "name": "Default (2 Dies)",
                        "value": [(0, 0), (2, 1)],
                    }
                ]
            ),
        },
    )

    testsite_id = testsite.get("id")

    filename = os.path.join(test_data_root, "Hulk3.png")
    client.post(f"testsites/{testsite_id}/wafer_map", files={"wafer_map": filename})

    return testsite_id


def _populate_layer_map(client, test_data_root):
    filename = os.path.join(test_data_root, "layermap.json")
    layermap = client.post(
        "layermaps/",
        {"name": "layermap", "mapping": json.dumps(json.load(open(filename, "rb")))},
    )

    return layermap.get("id")


def _populate_additional_measurement_analysis(client, run_id):
    """Populates two additional measurement analyses and a wafer analysis"""
    measurements = models.Measurement.query.join(models.Run).filter(models.Run.id == run_id).limit(2).all()

    ids = ",".join(str(measurement.id) for measurement in measurements)

    client.post(
        "analysis/batch?target_model=measurement&function_name=device_group_column_mean",
        {
            "parameters": '{"col_name": "wavelength_m", "device_group_names": ["ALL"]}',
            "ids": ids,
        },
    )


def _populate_wafer_analysis(client):
    wafer_id = models.Wafer.query.first().id
    subdie_name = models.Subdie.query.first().name

    ids = str(wafer_id)

    # Should tie to subdie
    client.post(
        "analysis/batch?target_model=wafer&function_name=wafer_analysis_function_example",
        {
            "parameters": json.dumps({"subdie_name": subdie_name}),
            "ids": ids,
        },
    )

    # Does not tie to subdie
    client.post(
        "analysis/batch?target_model=wafer&function_name=wafer_analysis_function_example",
        {
            "parameters": json.dumps({"subdie_name": "invalid"}),
            "ids": ids,
        },
    )


def _populate_subassembly_analyses(client, subassembly_id):
    ids = str(subassembly_id)

    # subassembly_id high-order analysis
    client.post(
        "analysis/batch?target_model=subassembly&function_name=subassembly_analysis_higher_order_function_example",
        {"parameters": json.dumps({"subassembly_name": "BR-DUMMY-1"}), "ids": ids},
    )

    # subassembly_id with measurement_id tied to it
    client.post(
        "analysis/batch?target_model=subassembly&function_name=subassembly_analysis_lower_order_function_example",
        {
            "parameters": json.dumps(
                {
                    "subassembly_name": "BR-DUMMY-2",
                }
            ),
            "ids": ids,
        },
    )


def _populate_dataset_analyses(client, dataset_id):
    ids = str(dataset_id)
    client.post(
        "analysis/batch?target_model=dataset&function_name=dataset_analysis_function_example",
        {"parameters": json.dumps({"title_name": "DUMMY_TITLE"}), "ids": ids},
    )


def _populate_attachment_analyses(client, attachment_i):
    ids = str(attachment_i)
    client.post(
        "analysis/batch?target_model=attachment&function_name=attachment_analysis_example_function",
        {"parameters": json.dumps({}), "ids": ids},
    )


def _populate_analysis_via_post(client, test_data_root):
    analysis = client.post(
        "analysis/",
        data={
            "function_name": "populator_analysis_function_via_post",
            "software_name": "psi-maskhub",
            "version": "0.0.1",
            "target_model_name": models.Attachment.model_name,
            "target_model_id": 1,
            "parameters": '{"a": 1, "b": 2}',
            "result": '{"output": {"loss_mdb": 0.5}, "meta": {"execution_flags": ["API Analysis"]}}',
        },
        files=[
            ("files", ("summary_plot", (Path(test_data_root) / "analysis_images/summary_plot.png").open("rb"))),
            ("files", ("quantum_validation", (Path(test_data_root) / "analysis_images/supplementary_plot_1.png").open("rb"))),
            ("files", ("quantum_simulation", (Path(test_data_root) / "analysis_images/supplementary_plot_2.png").open("rb"))),
        ],
    )
    return analysis.get("id")


def _populate_waferless_testsite(client, project_id):
    testsite = client.post(
        "testsites/",
        {
            "name": f"testsite_{project_id}_waferless",
            "project_id": project_id,
        },
    )

    return testsite.get("id")


def _populate_mask(client, project_id, testsite_id, test_data_root, suffix=""):
    mask = client.post(
        "masks/",
        {
            "project_id": project_id,
            "testsite_id": testsite_id,
            "name": f"mask_{project_id}{suffix}",
            "mes_id": "TESTSITE1",
            "is_under_active_testing": False,
        },
    )
    mask_id = mask.get("id")

    mask = models.Mask.query.get_or_404(mask_id)
    mask.is_under_active_testing = True
    models.db.session.add(mask)
    models.db.session.commit()

    gds_filename = os.path.join(test_data_root, "example.gds")
    client.post(f"masks/{mask_id}/gds", files={"gds": gds_filename})

    manifest_filename = os.path.join(test_data_root, "manifests/example.csv")
    client.post(f"masks/{mask_id}/manifest", files={"manifest": manifest_filename})

    analysis_config_filename = os.path.join(test_data_root, "manifests/analysis_example.csv")
    client.post(f"masks/{mask_id}/analysis_config", files={"analysis_config": analysis_config_filename})
    client.poll(f"masks/{mask_id}", "has_gds", True)
    client.poll(f"masks/{mask_id}", "has_manifest", True)

    return mask_id


def _populate_validation_lot(client, mask_id):
    validation_lot = client.post(
        "validation_lots/",
        {
            "mask_id": mask_id,
            "name": "validation_lot_1",
            "box_thickness_um": 10,
            "tox_thickness_um": 15,
            "wafer_type": WaferTypes.full_flow.value,
            "expected_number_of_wafers": 5,
            "estimated_arrival_date": "2025-06-03",
        },
    )
    return validation_lot.get("id")


def _populate_wafer_receive_request(client, validation_lot_id):
    wafer_receive_request = client.post(
        "wafer_receive_requests/",
        {
            "validation_lot_id": validation_lot_id,
            "estimated_arrival_date": "2025-06-02",
            "vendor_lot_name": "lot",
            "foundry": Foundries.skywater.value,
            "tracking_id": "123456789",
            "wafer_names": "wafer",
        },
    )
    return wafer_receive_request.get("id")


def _populate_subdie(client, mask_id):
    analysis_configs = [
        {
            "id": 1,
            "function_name": "dummy_function",
            "device_name": "DUMMY_DEVICE",
            "parameters": ["p1", "p2"],
        }
    ]

    fom_netlist = {
        "0": [
            {
                "name": "dummy_fom",
                "code": "fom_df = a[1].df",
            },
            {
                "name": "MR_fom",
                "code": "fom_df = hf.multi_devices(a['opcm'].df)",
                # "spec": "4 < w_mean < 6",
            },
            {
                "name": "wl_c_nm_1",
                "code": (
                    "df = a[0].df.sort_values(by=['die_x', 'die_y'])\n"
                    "df = hf.interp_on_test("
                    "df,'w0_THz',die_sizes_mm=(25.79, 32.79),"
                    "test_coords_mm=(3.25, 27.43),device_coords_mm=(5.751, 26.96))\n"
                    "df['wl_c_nm_1'] = 299_792_458 / df['w0_THz_interp'] / 1e3 - 2.45 - 1560.61\n"
                    "fom_df = df"
                ),
            },
        ]
    }

    bins = {"A": "75< dummy_fom< 100", "B": "50< dummy_fom< 150 and wl_c_nm_1 > 200", "C": "0 < dummy_fom< 200 and MR_fom < 1000"}
    subdie = client.post(
        "subdies/",
        {
            "mask_id": mask_id,
            "name": "subdie_1",
            "mes_id": "A",
            "description": "This is a subdie description from the populator.",
            "lower_left_x": 0,
            "lower_left_y": 0,
            "length_x_um": 12000,
            "length_y_um": 12000,
            "arena_part_number": "11111111",
            "analysis_configs": json.dumps(analysis_configs),
            "fom_netlist": json.dumps(fom_netlist),
            "bins": json.dumps(bins),
        },
    )
    return subdie.get("id"), subdie.get("name")


def _populate_study(client, mask_id, test_data_root):
    study_filename = os.path.join(test_data_root, "studies.json")
    study = client.post("studies/", {"mask_id": mask_id}, files={"study_file": study_filename})
    data_set_id = models.DataSet.query.one().id
    client.post(f"datasets/{data_set_id}/add_measurements_via_meta")

    return study.get("id")


def _populate_material(client, project_id):
    lot_id = client.post("lots/", {"project_id": project_id, "name": "lot"}).get("id")
    wafer_metadata = json.dumps({"id": 1, "name": "GoldenWafer", "type": "Silicon"})
    wafer_id = client.post("wafers/", {"lot_id": lot_id, "name": "wafer", "meta": wafer_metadata}).get("id")

    die1_metadata = json.dumps({"id": 1, "name": "GoldenDie1", "type": "edge"})
    die2_metadata = json.dumps({"id": 2, "name": "GoldenDie2", "type": "center"})
    dies = []

    for x, y, meta in [(-2, -2, die1_metadata), (-2, 1, die2_metadata)]:
        die = client.post(
            "dies/",
            {
                "wafer_id": wafer_id,
                "name": f"Die_{x}_{y}",
                "x": x,
                "y": y,
                "meta": meta,
            },
        )
        dies.append(die)

    return dies


def _populate_test_station(client, kwargs, project_id):
    name = kwargs.get("test_station_name", f"teststation_{project_id}")
    teststation_id = client.post(
        "teststations/",
        {"name": name},
    ).get("id")

    client.post("heartbeats/", {"teststation_id": teststation_id, "status": "OK", "code": 0})
    client.post("heartbeats/", {"teststation_id": teststation_id, "status": "Error", "code": -1})

    return teststation_id


def _populate_test_station_group(client, test_station_id):
    teststationgroup_id = client.post(
        "teststationgroups/",
        {"name": "Test Station Group", "description": "From the populator", "test_stations": [test_station_id]},
    ).get("id")
    return teststationgroup_id


def _populate_metrology_station(client):
    examples = [
        {"name": "VSE01"},
        {"name": "AFM01"},
        {"name": "MCT01"},
    ]

    for example in examples:
        client.post("metrologystations/", example)


def _populate_metrology_request(client):
    examples = [
        {
            "request_name": "request 1",
            "priority": 1,
            "wafer_name": "ABCDEFGH1234",
        },
        {
            "request_name": "request 2",
            "priority": 0,
            "wafer_name": "ABCDEFG12345",
        },
    ]

    for example in examples:
        client.post("metrology_requests/", example)


def _populate_metrology_step(client):
    examples = [
        {
            "recipe": "my recipe",
            "instruction": "run the test",
            "station_name": "VSE01",
            "metrology_request_id": 1,
        },
        {
            "recipe": "other recipe",
            "instruction": "run the tool",
            "station_name": "AFM01",
            "metrology_request_id": 1,
        },
    ]

    for example in examples:
        client.post("metrologysteps/", example)


def _populate_metrology_station_update(client):
    examples = [
        {
            "station_name": "VSE01",
            "status_code": models.MetrologyStationStatusCode.productive.value,
            "status": "Running",
        },
        {
            "station_name": "VSE01",
            "status_code": models.MetrologyStationStatusCode.unscheduled_down.value,
            "status": "Broke something",
        },
        {
            "station_name": "VSE01",
            "status_code": models.MetrologyStationStatusCode.standby.value,
            "status": "Fixed something",
        },
    ]

    for example in examples:
        client.post("metrologystationupdates/", example)


def _populate_standard_test(client, mask_id, test_data_root):
    standard_test = client.post(
        "standardtests/",
        {"name": "teststandardtest", "description": "description", "mask_id": mask_id},
    )
    client.post(f"standardtests/{standard_test.get('id')}/generate_runfile")

    return standard_test.get("id")


def _populate_test_method(client):
    test_method = client.post(
        "testmethods/",
        {
            "name": "Spectrum",
            "description": "Standard optical sweep method",
            "is_active": True,
            "test_duration": 3,
        },
    )
    return test_method.get("id")


def _populate_test_setting(client, test_method_id):
    test_setting = client.post(
        "testsettings/",
        {
            "name": "Optical C-Band Coarse",
            "description": "Standard settings for a coarse step sweep - often used for testing cutback and other optical non-resonant devices",  # noqa
            "test_method_id": test_method_id,
            "test_setting": '{"range": {"units": "db", "value": -10}, "sweep_power": {"units": "db", "value": 0}, "sweep_speed": {"units": "m/s", "value": 2e-07}, "wavelength_step": {"units": "m", "value": 1e-10}, "wavelength_stop": {"units": "m", "value": 1.6e-06}, "wavelength_start": {"units": "m", "value": 1.5e-06}, "sweep_number_scans": {"units": "int>0", "value": 1}}',  # noqa
        },
    )
    return test_setting.get("id")


def _populate_test_request(client, mask_id, test_request_group_id, validation_lot_id):
    test_request = client.post(
        "testrequests/",
        {
            "mask_id": mask_id,
            "test_type": "Wafer",
            "status": "T&M Inbox",
            "requestor_id": 1,
            "department": "Actives",
            "validation_lot_id": validation_lot_id,
            "test_goal": "Screening - System Build",
            "priority": "Medium",
            "test_objective": "Test objective for populated request",
            "test_measurement_type": "Optical",
            "test_instructions": "Test instructions for populated request",
            "estimated_arrival": "2023-11-27",
            "tracking_number": "123456789",
            "fab": "COAX",
            "lot_id": "lot_id",
            "lot_description": "dummy",
            "wafer_ids": "wafer",
            "test_request_group_id": test_request_group_id,
        },
    )
    return test_request.get("id")


def _populate_fiber_array_unit(client):
    fiberarrayunit = client.post(
        "fiberarrayunits/",
        {
            "fau_model": "fau_model",
            "part_number": "arena_part_number",
            "description": "FAU description",
            "pitch": 80,
            "core_diameter": 10,
            "cladding_diameter": 20,
            "vendor_part_number": "vendor_part_number",
        },
    )
    return fiberarrayunit.get("id")


def _populate_fau_part(client, fiber_array_unit_id):
    fau_part = client.post(
        "fauparts/",
        {
            "fau_id": fiber_array_unit_id,
            "serial_number": "fau_xyz_123",
        },
    )
    return fau_part.get("id")


def _populate_fiber(client, fiber_array_unit_id):
    fiber = client.post(
        "fibers/",
        {
            "fau_id": fiber_array_unit_id,
            "channel": 1,
            "connector_index": 1,
            "connector_type": "MPO",
            "fiber_in_connector_index": 1,
            "ribbon_index": 1,
            "fiber_in_ribbon_index": 1,
        },
    )
    return fiber.get("id")


def _populate_port(client):
    port = client.post(
        "ports/",
        {
            "subdie_id": 1,
            "x": 100,
            "y": 100,
            "name": "Port",
            "port_group_name": "Example Group Name !@#$ 1234",
        },
    )
    return port.get("id")


def _populate_subassembly_definition(client):
    subassembly_definition = client.post(
        "subassemblydefinitions/",
        {
            "name": "SAD-1",
            "description": "SAD",
            "purpose": Systems.design_characterization.value,
            "bom_name": "0833-0001-22",
            "workflow_name": "SA-011-EC[F1-C1]",
            "mes_last_changed_date": "2024-01-01",
            "last_changed_date": datetime.now(timezone.utc).isoformat(),
        },
    )
    return subassembly_definition.get("id")


def _populate_sad_standard_test(client, subassembly_definition_id: int, test_station_id: int, test_data_root: str) -> int | None:
    sad_standard_test = client.post(
        "subassemblydefinitionstandardtests/",
        {
            "name": "SAD-1 Standard Test",
            "description": "Populated SAD standard test",
            "subassembly_definitions": [subassembly_definition_id],
            "compatible_stations": [test_station_id],
        },
    )
    sad_standard_test_id = sad_standard_test.get("id")
    runfile_name = os.path.join(test_data_root, "runfile.xlsx")
    client.post(f"subassemblydefinitionstandardtests/{sad_standard_test_id}/runfiles", files={"runfile": runfile_name})
    return sad_standard_test_id


def _populate_subassembly_request(client, subassembly_definition_id: int) -> int | None:
    maskhub_user_id = models.MaskhubUser.query.get(1).id
    subassembly_request = client.post(
        "subassemblyrequests/",
        {
            "name": "SAR-1",
            "description": "A description for this SAR",
            "quantity": 3,
            "subassembly_definition_id": subassembly_definition_id,
            "validation_lot_name": "VTP-2",
            "system": Systems.gen_0_alpha.value,
            "subassembly_process": SubassemblyProcess.room_temperature.value,
            "chip_selector_id": maskhub_user_id,
            "maskhub_user_id": maskhub_user_id,
            "updated_maskhub_user_id": maskhub_user_id,
        },
    )
    return subassembly_request.get("id")


def _populate_subassembly(client, subassembly_request_id: int):
    subassembly = client.post(
        "subassemblies/",
        {
            "container_id": "0004108000002152",
            "container_name": "SA-SAR-1-1",
            "product_name": "0833-0001-22",
            "mes_last_changed_date": "2024-04-16",
            "last_changed_date": datetime.now(timezone.utc).isoformat(),
            "subassembly_request_id": subassembly_request_id,
        },
    )
    return subassembly.get("id")


def _populate_subassembly_test_request(client, subassembly_id: int) -> int | None:
    subassembly_test_request = client.post(
        "subassemblytestrequests/",
        {
            "priority": subassembly_test_request_enums.Priorities.low.value,
            "test_objective": "An objective for this test request",
            "test_instructions": "Instructions for the test to be performed.",
            "subassembly_ids": [subassembly_id],
        },
    )
    return subassembly_test_request.get("id")


def _populate_box(client, subassembly_id: int) -> int:
    box = client.post(
        "boxes/",
        {
            "name": "PopulatedBox",
            "purpose": "To test the box model",
            "arena_part_number": "0833-0001-22",
            "maskhub_user_id": models.MaskhubUser.query.get(1).id,
            "updated_maskhub_user_id": models.MaskhubUser.query.get(1).id,
            "subassemblies": [subassembly_id],
        },
    )
    return box.get("id")


def _populate_optical_path(client, subassembly_definition_id):
    optical_path = client.post(
        "opticalpaths/",
        {
            "name": "Optical Path 1",
            "description": "Path description from the populator",
        },
    )
    client.post(
        f"opticalpaths/{optical_path.get('id')}/subassemblydefinitions",
        {
            "subassembly_definition_ids": [subassembly_definition_id],
        },
    )
    optical_path_id = optical_path.get("id")
    client.post(f"ports/1/opticalpath/{optical_path_id}", {"order": 1})
    client.post(f"fibers/1/opticalpath/{optical_path_id}", {"order": 2})
    return optical_path_id


def _create_subassembly_measurement(
    client,
    teststation_id: int,
    project_id: int,
    run_id: int,
    subassembly_id: int,
    test_data_root,
) -> int:
    project_name = models.Project.query.get(project_id).name
    subassembly_name = models.Subassembly.query.get(subassembly_id).name
    station_name = models.TestStation.query.get(teststation_id).name
    run_name = models.Run.query.get(run_id).name

    data = {
        "type": "Spectrum",
        "run_name": run_name,
        "subassembly_name": subassembly_name,
        "test_station_name": station_name,
        "project_name": project_name,
        "meta": json.dumps(
            {
                "tag": "Subassembly Measurement",
            }
        ),
        "start_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "end_time": datetime.now(timezone.utc).isoformat(),
    }
    spectrum_filename = os.path.join(test_data_root, "measurements", "spectrum.json")
    subassembly_measurement = client.post("measurements/subassemblies", data, files={"raw_data": spectrum_filename})
    return subassembly_measurement.get("id")


def _create_optical_path_measurement(
    client,
    teststation_id: int,
    project_id: int,
    run_id: int,
    subassembly_id: int,
    optical_path_id: int,
    test_data_root,
) -> int:
    project_name = models.Project.query.get(project_id).name
    subassembly_name = models.Subassembly.query.get(subassembly_id).name
    optical_path_name = models.OpticalPath.query.get(optical_path_id).name
    station_name = models.TestStation.query.get(teststation_id).name
    run_name = models.Run.query.get(run_id).name

    data = {
        "type": "Spectrum",
        "run_name": run_name,
        "subassembly_name": subassembly_name,
        "optical_path_name": optical_path_name,
        "test_station_name": station_name,
        "project_name": project_name,
        "start_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "end_time": datetime.now(timezone.utc).isoformat(),
    }
    spectrum_filename = os.path.join(test_data_root, "measurements", "spectrum.json")
    client.post("measurements/subassemblies", data, files={"raw_data": spectrum_filename})


def _populate_circuit(client, mask_id, subdie_name):
    circuit = client.post(
        "circuits/",
        {
            "name": "circuit_1",
            "mask_id": mask_id,
            "subdie_name": subdie_name,
            "circuit_type": CircuitTypes.mzi.value,
        },
    )
    return circuit.get("id")


def _start_run(client, project_id, mask_id, dies, test_data_root):
    # Get the devices.
    devices = client.get(f"masks/{mask_id}/devices/")

    # Create a run.
    run_data = dict(
        name="run",
        project_id=project_id,
        config=json.dumps({"maximum_queue_size": 1000, "enable_slack_notification": 1}),
        calibration=json.dumps({"switch_polarization_map": {"control_type": "sop"}}),
        expected_measurement_count=7,
        expected_material_counts="""[
                ["wafer", -2, -2, 3],
                ["wafer", -2, 1, 3]
            ]""",
        test_software_name="psiqtest",
        test_software_version="v0.0.1",
        test_software_guid=str(uuid.uuid4()),
    )
    run_id = client.post("runs/", run_data).get("id")
    runfile_name = os.path.join(test_data_root, "runfile.xlsx")
    client.post(f"runs/{run_id}/runfile", files={"runfile": runfile_name})
    client.poll(f"runs/{run_id}", "has_runfile", True)

    # Create some planned measurements for the run.
    plans = []
    cell_names = [
        "ProcessMonitor_97",
        "TaperLinear_wdStripStripw1000w1000_wdStripStripw500w500_l10_113",
    ]
    devices = [device for device in devices if device["cell_name"] in cell_names]
    for device in devices:
        for die in dies:
            pm_data = {
                "run_id": run_id,
                "sequence": len(plans) + 1,
                "mask_id": mask_id,
                "lot_name": "lot",
                "wafer_name": "wafer",
                "temperature": 4.0,
                "die_x": int(die["x"]),
                "die_y": int(die["y"]),
                "cell_name": device["cell_name"],
                "device_metadata": device["cell_name"],
                "test_method": "Spectrum",
                "test_conditions": json.dumps({"KeysightLMS": None}),
                "device_coordinates": json.dumps(
                    {
                        "optical_mask_x_m": 0.0345,
                        "optical_mask_y_m": 0.0543,
                        "electrical_mask_x_m": 0.0445,
                        "electrical_mask_y_m": 0.0643,
                    }
                ),
                "system_api": "optical=1;electrical=0",
            }
            plans.append((die["id"], device["id"], pm_data["sequence"]))

    return run_id, plans


def _complete_run(client, plans, run_id, teststation_id, test_data_root):
    client.post(
        f"runs/{run_id}/runfile",
        files={"runfile": os.path.join(test_data_root, "runfile_with_test_request.xlsx")},
    )

    def create_measurement(die_id, device_id, sequence):
        measurement = {
            "type": "Spectrum",
            "run_id": run_id,
            "die_id": die_id,
            "device_id": device_id,
            "device_ids": [device_id],
            "teststation_id": teststation_id,
            "start_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
            "end_time": datetime.now(timezone.utc).isoformat(),
        }
        if sequence is not None:
            measurement.update(sequence=sequence)
        spectrum_filename = os.path.join(test_data_root, "measurements", "spectrum_with_test_meta.json")
        client.post("measurements/", measurement, files={"data": spectrum_filename})

    # Insert some measurements across the wafer. Measurements trigger two analyses based on manifest per die = 4 total
    for die_id, device_id, sequence in plans:
        create_measurement(die_id, device_id, None)

    # Four die analyses triggered per die on devices measured = 12 total
    client.post(f"runs/{run_id}/trigger_die_analysis_by_id")

    # Triggers an additional four analyses on a single die on devices that are measured = 16 total
    client.post(
        f"dies/{die_id}/runs/{run_id}/analysis",
        {"device_group_names": "ALL, Tapers"},
    )


def _create_dataset(client, run_id):
    """Create a dummy dataset from the run"""
    client.post(f"datasets/create_from_run?run_id={run_id}")


def _sample_tiff() -> io.BytesIO:
    image = Image.new("RGB", (100, 100), color="blue")
    tiff_image_io = io.BytesIO()
    image.save(tiff_image_io, format="TIFF")
    tiff_image_io.seek(0)
    tiff_image_io.name = "sample.tiff"
    return tiff_image_io


def _sample_json() -> io.BytesIO:
    sample_data = {"name": "Sample", "type": "Example", "items": [1, 2, 3, 4, 5]}
    json_data = json.dumps(sample_data)
    json_bytes_io = io.BytesIO(json_data.encode("utf-8"))
    json_bytes_io.seek(0)
    json_bytes_io.name = "sample.json"
    return json_bytes_io


def _populate_attachment(client, name, target_model_name, target_model_id, file_contents, extension):
    attachment = client.post(
        "attachments/",
        data={
            "name": name,
            "target_model_name": target_model_name,
            "target_model_id": target_model_id,
        },
        files={"files": file_contents},
    )
    return attachment[0].get("id")


def _populate_test_request_group(client, name, description):
    testrequestgroups = client.post(
        "testrequestgroups/",
        {
            "name": name,
            "description": description,
            "user_id": models.MaskhubUser.query.get(1).id,
        },
    )

    return testrequestgroups.get("id")


def _populate_chip(client, subassembly_id, subdie_id, die_id):
    chip = client.post(
        "chips/",
        {
            "description": "This is a chip description from the populator.",
            "subassembly_id": subassembly_id,
            "subdie_id": subdie_id,
            "die_id": die_id,
            "status": "Issued",
        },
    )
    return chip.get("id")


def _create_crazy_measurement(
    client,
    run_id: int,
    teststation_id: int,
    subassembly_measurement_id: int,
    subassembly_id: int,
    mask_id: int,
    optical_path_id: int,
    box_id: int,
    chip_id: int,
    dies: list[dict],
    test_data_root,
) -> int:
    devices = models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_id).all()
    station_name = models.TestStation.query.get(teststation_id).name
    run_name = models.Run.query.get(run_id).name

    data = {
        "mask_id": mask_id,
        "run_name": run_name,
        "type": "Spectrum",
        "test_station_name": station_name,
        "lot_name": "lot",
        "wafer_name": "wafer",
        "die_x": int(dies[0]["x"]),
        "die_y": int(dies[0]["y"]),
        "device_name": "ProcessMonitor_97",
        "reference_measurement_ids": [subassembly_measurement_id],
        "device_ids": [d.id for d in devices],
        "subassembly_ids": [subassembly_id],
        "box_ids": [box_id],
        "chip_ids": [chip_id],
        "optical_path_ids": [optical_path_id],
        "die_ids": [d.get("id") for d in dies],
        "tag": "Crazy Measurement",
        "start_time": (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(),
        "end_time": datetime.now(timezone.utc).isoformat(),
    }
    spectrum_filename = os.path.join(test_data_root, "measurements", "spectrum.json")
    client.post("measurements/", data, files={"raw_data": spectrum_filename})


class NormalizedClient(object):
    """
    This is an authenticating API client which can GET and POST.
    It needs a bit of complexity to handle subtle differences between
    requests and pytest-flask, so that we can use the populator both
    for automated testing and local development
    """

    def __init__(self, api_root=None, headers=None):
        self.api_root = api_root or current_app.config.get("API_URL") or API_V2
        if headers:
            self.headers = headers
        else:
            user = models.MaskhubUser.query.get(1)
            self.headers = {"X-API-KEY": user.jwt}

    def get(self, url):
        """Wraps HTTP GET"""
        return self.get_http(url)["json"]

    def post(self, url, data=None, files=None):
        """Wraps HTTP POST"""
        data = data or {}
        files = files or {}

        response = self.post_http(url, data, files)
        assert response["code"] in (200, 302), response
        return response["json"]

    def poll(self, url, key, value, timeout_s=30):
        """Polls a certain URL until the response meets some condition or the timeout is reached."""
        start = time.time()
        end = start + timeout_s

        while time.time() < end:
            response = self.get_http(url)
            if response["json"].get(key) == value:
                return
            time.sleep(0.5)


class RequestsClient(NormalizedClient):
    """A client which uses requests to talk to the outside world"""

    def get_http(self, url):
        """GET using requests"""
        response = requests.get(f"{self.api_root}/{url}", headers=self.headers)
        if isinstance(response.json(), dict) and response.json().get("message"):
            raise UnexpectedAPIResponseError(response.json().get("message"))
        return dict(json=response.json(), code=response.status_code)

    def post_http(self, url, data, files):
        """POST using requests"""
        if isinstance(files, list):
            formatted_files = files
        else:
            formatted_files = []
            for key, value in files.items():
                if isinstance(value, list):
                    for item in value:
                        if isinstance(item, tuple):
                            filename, fileobj = item
                            formatted_files.append((key, (filename, fileobj)))
                elif isinstance(value, tuple):
                    formatted_files.append((key, value))
                elif isinstance(value, io.BytesIO):
                    formatted_files.append((key, (f"{key}.bin", value, "application/octet-stream")))
                else:
                    path = Path(value)
                    formatted_files.append((key, (path.name, path.open("rb"), "image/png")))

        response = requests.post(f"{self.api_root}/{url}", data=data, files=formatted_files, headers=self.headers)
        if response.status_code in [200, 302]:
            return dict(json=response.json(), code=response.status_code)
        else:
            raise UnexpectedAPIResponseError(response.text)


class PytestClient(NormalizedClient):
    """A client which uses the flask-pytest client to talk to the test instance"""

    def __init__(self, pytest_client, api_root=API_V2):
        self.client = pytest_client
        self.api_root = urlsplit(api_root).path

    def get_http(self, url):
        """GET using the authenticated client"""
        response = self.client.get(f"{self.api_root}/{url}")
        return dict(json=response.json, code=response.status_code)

    def post_http(self, url, data, files):
        """POST using the authenticated client"""
        data = {k: v for k, v in data.items()}
        if isinstance(files, list):
            data["files"] = [(fileobj[1], fileobj[0]) for _, fileobj in files]
        else:
            for key, value in files.items():
                if isinstance(value, io.BytesIO):
                    data[key] = value
                else:
                    data[key] = (open(value, "rb"), value)
        response = self.client.post(f"{self.api_root}/{url}", data=data, content_type="multipart/form-data")
        return dict(json=response.json, code=response.status_code)
