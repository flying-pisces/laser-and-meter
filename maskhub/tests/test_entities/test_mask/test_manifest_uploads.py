import pytest
from flask import url_for
import json
import pandas as pd
import io

from maskhub import models
from maskhub.entities.mask.manifest import get_mask_device_groups, ManifestCellValidationError
from maskhub.analysis_functions.utils.analysis_keys import AnalysisKeysParsingError, validate_raw_analysis_keys
from tests import TEST_DATA_PATH

INVALID_ROW = {
    "device_id": "PSIQFAU_PAIR63_1_3 @ 443, 7460",
    "measurement_analysis": "[envelope_gc, pnrd_iv]",
    "measurement_analysis_parameters": json.dumps([{"fit_order": 3, "bandwidth_dB": 4}, {"switching_voltage_bound": 0.003}]),
    "die_analysis": "[compute_tc_da2, compute_tc_da2]",
    "die_analysis_parameters": json.dumps([{"wafer_name": "Wafer1"}, {}]),
    "analysis_keys": "badelements,2]",
}


@pytest.fixture()
def mask_with_device_groups(aclient, run, die, mask_empty):
    original_manifest = TEST_DATA_PATH.joinpath("manifests/device_group_test.csv").open("rb")
    data = dict(manifest=original_manifest)
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    return mask_empty


@pytest.fixture()
def mask_with_measurements(aclient, run, die, mask_empty):
    original_manifest = TEST_DATA_PATH.joinpath("manifests/original.csv").open("rb")
    data = dict(manifest=original_manifest)
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)

    original_manifest_analysis = TEST_DATA_PATH.joinpath("manifests/analysis_original.csv").open("rb")
    analysis_data = dict(analysis_config=original_manifest_analysis)
    aclient.post(url_for("apiv2.analysis_config", id=mask_empty.id), data=analysis_data)

    devices = models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).all()

    for device in devices:
        data = dict(
            type="spectrum",
            device_id=device.id,
            die_id=die.id,
            run_id=run.id,
            sequence=1,
            idempotency_hash=1,
            meta={"operator": {"name": "Ringo", "organization": "Beatles"}},
        )
        measurement = models.Measurement(**data)
        models.db.session.add(measurement)
        models.db.session.commit()

    assert models.Measurement.query.join(models.Device).join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).count() == 6
    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_empty.id).count() == 6
    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "ALL")
        .filter(models.DeviceGroup.mask_id == mask_empty.id)
        .count()
        == 2
    )

    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "new_group_1")
        .filter(models.DeviceGroup.mask_id == mask_empty.id)
        .count()
        == 1
    )

    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "new_group_2")
        .filter(models.DeviceGroup.mask_id == mask_empty.id)
        .count()
        == 1
    )

    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "new_group_3")
        .filter(models.DeviceGroup.mask_id == mask_empty.id)
        .count()
        == 1
    )

    return mask_empty


def test_all_cells_referenced_manifest(
    mask_empty,
    aclient,
):
    """Check that all cells get a reference except the topcell"""
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))

    # Post a manifest
    response = aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    assert response.status_code == 200

    # Check that every cell has at least one reference
    # unless it is the topcell
    mask = models.Mask.query.get(1)
    cells = models.Cell.query.all()
    assert all(len(c.references) > 0 or c.id == mask.top_cell_id for c in cells)


def test_all_cells_referenced_gds(
    mask_empty,
    aclient,
):
    """Check that all cells get a reference except the topcell"""
    data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb")))

    # Post a GDS
    response = aclient.post(url_for("apiv2.mask_gds", id=mask_empty.id), data=data)
    assert response.status_code == 200

    # Check that every cell has at least one reference
    # unless it is the topcell
    mask = models.Mask.query.get(1)
    cells = models.Cell.query.all()
    assert all(len(c.references) > 0 or c.id == mask.top_cell_id for c in cells)


def test_manifest_device_creation(
    mask_empty,
    aclient,
):
    """Check that some devices get created"""
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    devices = aclient.get(url_for("apiv2.mask_devices", id=mask_empty.id)).json
    assert len(devices) > 0


def test_mask_device_limit(
    mask_empty,
    aclient,
):
    """Check that some devices get created"""
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    devices = aclient.get(url_for("apiv2.mask_devices", id=mask_empty.id, limit=5)).json
    assert len(devices) == 5


def test_manifest_double_post(
    mask_empty,
    aclient,
):
    """See what happens if we upload a manifest twice"""
    # Post the manifest
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    devices = aclient.get(url_for("apiv2.mask_devices", id=mask_empty.id)).json
    device_count = len(devices)

    # Post the manifest again.
    # The number of devices should not change if merge is working correctly
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    devices = aclient.get(url_for("apiv2.mask_devices", id=mask_empty.id)).json
    assert len(devices) == device_count


def test_gds_then_manifest(
    mask_empty,
    aclient,
):
    """Post a GDS then post a manifest"""
    # Post the GDS
    data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb")))
    aclient.post(url_for("apiv2.mask_gds", id=mask_empty.id), data=data)
    assert models.Device.query.count() == 0

    # Post the manifest
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    assert models.Device.query.count() > 0

    # The manifest topcell still should not be there
    cells_after = aclient.get(url_for("apiv2.mask_cells", id=mask_empty.id)).json
    assert "MANIFEST_TOP" not in set(cell["name"] for cell in cells_after)


def test_for_recursive_references(
    mask_empty,
    aclient,
):
    """Check that there are no recursive references"""
    # Post the manifest
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)

    for ref in models.CellReference.query.all():
        assert ref.parent != ref.cell


def test_manifest_then_gds(
    mask_empty,
    aclient,
):
    """Post a manifest then post a GDS"""
    # Post the manifest
    data = dict(manifest=(open(TEST_DATA_PATH / "manifests" / "example.csv", "rb")))
    aclient.post(url_for("apiv2.mask_manifest", id=mask_empty.id), data=data)
    assert models.Device.query.count() > 0

    # There should be a topcell created by the manifest
    assert models.Cell.query.get(models.Mask.query.get(1).top_cell_id).name == "MANIFEST_TOP"

    # Post the GDS
    data = dict(gds=(open(TEST_DATA_PATH / "example.gds", "rb")))
    aclient.post(url_for("apiv2.mask_gds", id=mask_empty.id), data=data)
    devices = aclient.get(url_for("apiv2.mask_devices", id=mask_empty.id))
    device_count = len(devices.json)

    # Devices should still be there
    assert device_count > 0

    # The manifest topcell still should have been renamed
    assert models.Mask.query.get(1).top_cell_id is not None
    assert models.Cell.query.get(models.Mask.query.get(1).top_cell_id).name != "MANIFEST_TOP"


def test_manifest_update_no_measurements(mask_empty, aclient):
    original_manifest = TEST_DATA_PATH.joinpath("manifests/original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=original_manifest),
    )

    original_manifest_analysis = TEST_DATA_PATH.joinpath("manifests/analysis_original.csv").open("rb")
    aclient.post(url_for("apiv2.analysis_config", id=mask_empty.id), data=dict(analysis_config=original_manifest_analysis))

    assert models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).count() == 7
    assert models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).count() == 6
    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_empty.id).count() == 6
    assert (
        models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "p_VersionStamp_96").one().meta["color"]
        == "red"
    )

    updated_manifest = TEST_DATA_PATH.joinpath("manifests/updated_original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=updated_manifest),
    )

    assert models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).count() == 7
    assert models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).count() == 6
    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_empty.id).count() == 7

    assert (
        models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "p_VersionStamp_96").one().meta["color"]
        == "standard"
    )


def test_invalid_analysis_keys():
    with pytest.raises(AnalysisKeysParsingError):
        analysis_keys = INVALID_ROW.get("analysis_keys")
        validate_raw_analysis_keys(analysis_keys)


def test_manifest_update_no_measurement_less_devices(mask_empty, aclient):
    original_manifest = TEST_DATA_PATH.joinpath("manifests/original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=original_manifest),
    )

    updated_manifest = TEST_DATA_PATH.joinpath("manifests/updated_and_deleted.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=updated_manifest),
    )

    assert models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).count() == 4
    assert models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).count() == 3
    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_empty.id).count() == 3
    assert (
        models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "ProcessMonitor_97").one().meta["color"]
        == "gold"
    )


def test_manifest_update_no_measurement_additional_devices(mask_empty, aclient):
    original_manifest = TEST_DATA_PATH.joinpath("manifests/original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=original_manifest),
    )

    updated_manifest = TEST_DATA_PATH.joinpath("manifests/updated_and_added.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_empty.id),
        data=dict(manifest=updated_manifest),
    )

    assert models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).count() == 11
    assert models.Device.query.join(models.Cell).filter(models.Cell.mask_id == mask_empty.id).count() == 10
    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_empty.id).count() == 8
    assert (
        models.Cell.query.filter(models.Cell.mask_id == mask_empty.id).filter(models.Cell.name == "ProcessMonitor_97").one().meta["color"]
        == "gold"
    )

    added_cell = models.Cell.query.filter(models.Cell.name == "Added1")
    assert added_cell.count() == 1
    assert added_cell.one().meta["color"] == "blue"


def test_manifest_update_requires_measured_devices(mask_with_measurements, aclient):
    invalid_manifest = TEST_DATA_PATH.joinpath("manifests/no_measured_devices.csv").open("rb")

    with pytest.raises(ManifestCellValidationError):
        aclient.post(
            url_for("apiv2.mask_manifest", id=mask_with_measurements.id),
            data=dict(manifest=invalid_manifest),
        )


def test_reconstruct_manifest_file(mask_with_measurements, aclient):
    reconstructed_manifest = aclient.get(url_for("apiv2.mask_manifest", id=mask_with_measurements.id))
    csv_buffer = io.StringIO(reconstructed_manifest.data.decode("utf-8"))
    reconstructed_manifest_df = pd.read_csv(csv_buffer).fillna("")

    # p_VersionStamp_96,ALL2,red," new_group_2, new_group_3"
    row = reconstructed_manifest_df[reconstructed_manifest_df["device_id"] == "p_VersionStamp_96"].iloc[0]
    assert row["device_group_id"] == "ALL2", f"Expected device_group_id to be 'ALL2', got {row['device_group_id']}"
    assert row["additional_device_groups"] == "new_group_2,new_group_3", (
        f"Expected additional_device_groups to be 'new_group_2, new_group_3', got {row['additional_device_groups']}"
    )

    # QRPixel_17,ALL3,red,
    row = reconstructed_manifest_df[reconstructed_manifest_df["device_id"] == "QRPixel_17"].iloc[0]
    assert row["device_group_id"] == "ALL3", f"Expected device_group_id to be 'ALL3', got {row['device_group_id']}"
    assert row["additional_device_groups"] == ""


def test_reconstruct_manifest_file_no_device_groups(mask_with_device_groups, aclient):
    reconstructed_manifest = aclient.get(url_for("apiv2.mask_manifest", id=mask_with_device_groups.id))
    csv_buffer = io.StringIO(reconstructed_manifest.data.decode("utf-8"))
    reconstructed_manifest_df = pd.read_csv(csv_buffer).fillna("")

    # no_additional_groups_device,ALL,red,
    row = reconstructed_manifest_df[reconstructed_manifest_df["device_id"] == "no_additional_groups_device"].iloc[0]
    assert row["device_group_id"] == "ALL", f"Expected device_group_id to be 'ALL2', got {row['device_group_id']}"
    assert row["additional_device_groups"] == ""

    # no_cell_meta_device_device,,red," new_group_2,new_group_3,new_group_4"
    row = reconstructed_manifest_df[reconstructed_manifest_df["device_id"] == "no_cell_meta_device_device"].iloc[0]
    assert row["device_group_id"] in ["new_group_2", "new_group_3", "new_group_4"], (
        f"Expected device_group_id to default to one of 'new_group_2','new_group_3' received: {row['device_group_id']}"
    )
    assert row["additional_device_groups"] == "new_group_3,new_group_4"

    # no_groups_device,,red,
    row = reconstructed_manifest_df[reconstructed_manifest_df["device_id"] == "no_groups_device"].iloc[0]
    assert row["device_group_id"] == ""
    assert row["additional_device_groups"] == ""


def test_manifest_update_adds_new_groups_to_measured_devices(mask_with_measurements, aclient):
    original_device_groups = get_mask_device_groups(mask_with_measurements)
    updated_original = TEST_DATA_PATH.joinpath("manifests/updated_original.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_with_measurements.id),
        data=dict(manifest=updated_original),
    )

    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_with_measurements.id).count() == 7
    assert (
        models.Measurement.query.join(models.Device).join(models.Cell).filter(models.Cell.mask_id == mask_with_measurements.id).count() == 6
    )
    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "ALL")
        .filter(models.DeviceGroup.mask_id == mask_with_measurements.id)
        .count()
        == 0
    )
    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "ALL34")
        .filter(models.DeviceGroup.mask_id == mask_with_measurements.id)
        .count()
        == 1
    )
    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "ALL67")
        .filter(models.DeviceGroup.mask_id == mask_with_measurements.id)
        .count()
        == 1
    )
    new_device_groups = get_mask_device_groups(mask_with_measurements)
    assert original_device_groups != new_device_groups


def test_manifest_update_with_measured_devices_new_devices(mask_with_measurements, aclient):
    original_device_groups = get_mask_device_groups(mask_with_measurements)
    updated_original = TEST_DATA_PATH.joinpath("manifests/updated_and_added.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_with_measurements.id),
        data=dict(manifest=updated_original),
    )

    updated_analysis_original = TEST_DATA_PATH.joinpath("manifests/analysis_updated_and_added.csv").open("rb")
    aclient.post(
        url_for("apiv2.analysis_config", id=mask_with_measurements.id),
        data=dict(analysis_config=updated_analysis_original),
    )

    new_device_groups = get_mask_device_groups(mask_with_measurements)

    assert models.DeviceGroup.query.filter(models.DeviceGroup.mask_id == mask_with_measurements.id).count() == 8
    assert (
        models.Measurement.query.join(models.Device).join(models.Cell).filter(models.Cell.mask_id == mask_with_measurements.id).count() == 6
    )
    assert original_device_groups != new_device_groups

    assert (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Measurement)
        .filter(models.DeviceGroup.name == "ALL")
        .filter(models.DeviceGroup.mask_id == mask_with_measurements.id)
        .count()
        == 2
    )


def test_manifest_update_with_group_removal(mask_with_measurements, aclient):
    # # mask_with_measurements pytest fixture loads in original.csv
    # p_VersionStamp_96,ALL2,red," new_group_2, new_group_3"
    # VersionStamp_95,ALL2,red,
    assert (
        models.Device.query.join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.DeviceGroup.name == "ALL2")
        .count()
        == 2
    )

    updated_original = TEST_DATA_PATH.joinpath("manifests/updated_and_added.csv").open("rb")
    aclient.post(
        url_for("apiv2.mask_manifest", id=mask_with_measurements.id),
        data=dict(manifest=updated_original),
    )

    updated_analysis_original = TEST_DATA_PATH.joinpath("manifests/analysis_updated_and_added.csv").open("rb")
    aclient.post(
        url_for("apiv2.analysis_config", id=mask_with_measurements.id),
        data=dict(analysis_config=updated_analysis_original),
    )
    # # above uploads new manifest updated_and_added.csv
    # Added4,ALL2,pink
    # and only 1 belonging to the ALL2 group

    assert (
        models.Device.query.join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.DeviceGroup.name == "ALL2")
        .count()
        == 1
    )
