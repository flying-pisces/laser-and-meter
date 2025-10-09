"""
Code for analyzing manifests.
Manifests store metadata about devices.
This does the work of loading the CSV, parsing it,
and then either generating new data or merging with existing GDS data.
"""

import math
from typing import Optional, Set, Union
from itertools import chain
import io
import json
from collections import defaultdict
import enum
from datetime import datetime, timezone

from flask import current_app
import pandas as pd
from sqlalchemy.orm.attributes import flag_modified
from sqlalchemy import or_

from maskhub import models
from maskhub import storage
from maskhub.entities.cell import affine
from maskhub.entities.standard_test.frontend import make_standard_test_status_change, create_device_group_association
from maskhub.analysis_functions.configuration import (
    validate_and_set_analysis_configuration,
)
from maskhub.analysis_functions.utils.analysis_keys import validate_raw_analysis_keys, contains_analysis_columns, ANALYSIS_COLUMN_NAMES
from maskhub.analysis_functions import measurement
from maskhub.analysis_functions import die
from maskhub.analysis_functions import get_default_args
from maskhub.entities.attachment.crud import add_attachment


IGNORE_SHEETS = ["Column Template"]
MANIFEST_COLUMN_ORDER = ["device_id", "device_group_id", "additional_device_groups", "test_type"]


class MaskAttachments(enum.Enum):
    MANIFEST = "manifest"
    ANALYSIS_CONFIG = "analysis_config"


def get_device_groups(mask):
    """Get all device groups of the mask"""
    devicegroups = models.DeviceGroup.query.filter_by(mask=mask)
    return {devicegroup.name: devicegroup for devicegroup in devicegroups}


def device_uid(device):
    """Get an unique identifier for this device."""
    return device.cell.name, tuple(device.transform_global)


def filter_nans(row):
    """Remove float-like NaNs (keys and values) from a dictionary"""
    output = {k: v for k, v in row.items() if not (isinstance(k, float) and math.isnan(k))}
    output = {k: v for k, v in row.items() if not (isinstance(v, float) and math.isnan(v))}
    return output


def normalize(row):
    """Normalizes data a little"""
    row["x"] = 0
    row["y"] = 0

    if "device_mask_x_um" in row.keys():
        row["x"] = float(row.get("device_mask_x_um", 0))
        row["y"] = float(row.get("device_mask_y_um", 0))
    elif "align_optical_mask_x_um" in row.keys():
        row["x"] = row.get("align_optical_mask_x_um", 0)
        row["y"] = row.get("align_optical_mask_y_um", 0)
        if str(row["x"]).strip() == "-":
            row["x"] = row.get("align_electrical_mask_x_um", 0)
            row["y"] = row.get("align_electrical_mask_y_um", 0)
        try:
            row["x"] = float(row["x"])
            row["y"] = float(row["y"])
        except TypeError:
            row["x"] = 0
            row["y"] = 0

    return row


def load_rows(mask):
    """Loads and sanitizes rows from the input file"""
    # Analyze as CSV
    df = pd.read_csv(storage.get_manifest_file(mask))
    analysis_columns = contains_analysis_columns(df.columns)
    if analysis_columns:
        raise ValueError(f"Invalid Manifest columns names of {analysis_columns}, for defining analysis please use Analysis Config")
    rows = [dict(row) for ind, row in df.iterrows()]

    # Make unique, filter NaNs
    rows = [filter_nans(row) for row in rows]
    rows = [normalize(row) for row in rows]
    rows = {row["device_id"]: row for row in rows if "device_id" in row}.values()
    return rows


def load_analysis_rows(mask):
    """Loads and sanitizes rows from the input file"""
    # Analyze as CSV
    df = pd.read_csv(storage.get_analysis_config_file(mask))
    rows = [dict(row) for ind, row in df.iterrows()]

    # Make unique, filter NaNs
    rows = [filter_nans(row) for row in rows]
    rows = [normalize(row) for row in rows]
    rows = {row["device_id"]: row for row in rows if "device_id" in row}.values()
    return rows


def _create_top_cell_and_associate_to_mask(mask):
    top_cell = models.Cell(name="MANIFEST_TOP", mask_id=mask.id)
    models.db.session.add(top_cell)
    models.db.session.commit()
    mask.top_cell_id = top_cell.id
    models.db.session.add(mask)
    models.db.session.commit()

    return top_cell


def get_or_create_top_cell(mask):
    """Creates or updates the topcell"""
    if mask.top_cell_id is None:
        top_cell = _create_top_cell_and_associate_to_mask(mask)
    else:
        top_cell = models.Cell.query.get(mask.top_cell_id)
        if not top_cell:
            top_cell = _create_top_cell_and_associate_to_mask(mask)
    return top_cell


def get_device_group_cell_map(mask: models.Mask) -> Optional[dict[int, str]]:
    cells_with_device_groups = _get_cells_with_device_group_query(mask).all()
    return {cell.name: cell for cell in cells_with_device_groups}


def get_additional_device_group_cell_map(mask: models.Mask) -> dict[str, str]:
    rows = (
        models.db.session.query(models.Cell.name.label("cell_name"), models.DeviceGroup.name.label("device_group_name"))
        .join(models.Device, models.Device.cell_id == models.Cell.id)
        .join(models.device_device_group_association, models.device_device_group_association.c.device_id == models.Device.id)
        .join(models.DeviceGroup, models.DeviceGroup.id == models.device_device_group_association.c.device_group_id)
        .filter(models.Cell.mask_id == mask.id)
        .distinct()
        .all()
    )

    cell_to_device_groups = defaultdict(set)
    for cell_name, device_group_name in rows:
        cell_to_device_groups[cell_name].add(device_group_name)
    return {cell_name: ",".join(sorted(device_group_names)) for cell_name, device_group_names in cell_to_device_groups.items()}


def get_measured_cell_map(mask: models.Mask) -> Optional[dict[int, str]]:
    measured_cells_with_device_groups = _get_cells_with_device_group_query(mask).join(models.Measurement).all()
    return {cell.name: cell for cell in measured_cells_with_device_groups}


def validate_measurement_cells_in_manifest(measured_cell_map, manifest_rows):
    measurement_cell_names = set(measured_cell_map.keys())
    manifest_cell_names = {row.get("device_id") for row in manifest_rows}

    if not measurement_cell_names.issubset(manifest_cell_names):
        missing_cells = measurement_cell_names - manifest_cell_names
        raise ManifestCellValidationError(f"The following measured devices are missing from manifest {missing_cells}")


def delete_non_measured_device_group_cells(device_group_cell_map, measured_cell_map, mask_id, top_cell) -> dict[str:dict]:
    deleted_cell_meta = {}
    mask_home_device_id = models.Mask.query.get_or_404(mask_id).home_device_id
    home_cell_id = (
        models.Cell.query.join(models.Device).filter(models.Device.id == mask_home_device_id).with_entities(models.Cell.id).one_or_none()
    )

    if measured_cell_map:
        cells_to_delete = [v.id for k, v in device_group_cell_map.items() if k not in measured_cell_map and tuple([v.id]) != home_cell_id]
    else:
        cells_to_delete = [v.id for v in device_group_cell_map.values() if tuple([v.id]) != home_cell_id]

    if cells_to_delete:
        device_ids = models.Device.query.filter(models.Device.cell_id.in_(cells_to_delete)).all()
        device_ids = [device.id for device in device_ids]

        models.db.session.execute(
            models.device_device_group_association.delete().where(models.device_device_group_association.c.device_id.in_(device_ids))
        )
        models.db.session.commit()

        models.db.session.execute(models.Device.__table__.delete().where(models.Device.id.in_(device_ids)))
        models.db.session.commit()

        cells_with_labels = [cell.id for cell in models.Cell.query.join(models.Label).filter(models.Cell.mask_id == mask_id).all()]
        valid_reference_cells = (
            models.Cell.query.join(models.CellReference, models.Cell.id == models.CellReference.cell_id)
            .filter(models.Cell.mask_id == mask_id)
            .filter(models.CellReference.parent_id != top_cell.id)
            .with_entities(models.Cell.id)
            .distinct()
            .all()
        )
        cells_with_valid_references = [cell_id[0] for cell_id in valid_reference_cells]
        cells_to_plunge = [cell for cell in cells_to_delete if cell not in cells_with_labels and cell not in cells_with_valid_references]

        if cells_to_plunge:
            cells_with_meta = models.Cell.query.filter(models.Cell.id.in_(cells_to_plunge)).all()
            for cell in cells_with_meta:
                analysis_meta = {key: value for key, value in cell.meta.items() if key in ANALYSIS_COLUMN_NAMES}
                if cell.meta and analysis_meta:
                    deleted_cell_meta[cell.name] = analysis_meta

            # then delete
            models.db.session.execute(models.Label.__table__.delete().where(models.Label.cell_id.in_(cells_to_plunge)))
            models.db.session.commit()
            models.db.session.execute(models.CellReference.__table__.delete().where(models.CellReference.cell_id.in_(cells_to_plunge)))
            models.db.session.commit()
            models.db.session.execute(models.Cell.__table__.delete().where(models.Cell.id.in_(cells_to_plunge)))
            models.db.session.commit()

    return deleted_cell_meta


def get_set_params(keys, params, lookup):
    """Return a list of dicts showing only the non-default parameters."""
    set_params = []
    for meas, current_params in zip(keys, params):
        try:
            default_params = get_default_args(lookup[meas])
        except KeyError:
            # lookup fails, display all params available
            default_params = {}
        diff = {k: v for k, v in current_params.items() if default_params.get(k) != v}
        set_params.append(diff)
    return set_params


def mask_analysis_query(mask: models.Mask):
    return (
        models.Cell.query.join(models.Mask)
        .join(models.Device, models.Device.cell_id == models.Cell.id)
        .filter(models.Cell.mask_id == mask.id)
        .with_entities(models.Cell.name, models.Cell.meta)
        .filter(
            or_(
                models.Cell.meta["measurement_analysis"] != "null",
                models.Cell.meta["die_analysis"] != "null",
            )
        )
    )


def mask_analysis_count(mask: models.Mask) -> int:
    return mask_analysis_query(mask).count()


def query_mask_analysis(mask: models.Mask):
    return mask_analysis_query(mask).all()


def query_mask_devices(mask: models.Mask):
    return (
        models.Cell.query.join(models.Mask)
        .join(models.Device, models.Device.cell_id == models.Cell.id)
        .filter(models.Cell.mask_id == mask.id)
        .with_entities(models.Cell.name, models.Cell.meta)
    )


def reconstruct_manifest_file(mask: models.Mask) -> io.StringIO:
    cells = query_mask_devices(mask)
    device_groups = get_additional_device_group_cell_map(mask)
    rows = []
    analysis_columns_set = set(ANALYSIS_COLUMN_NAMES)
    manifest_columsn_set = set(MANIFEST_COLUMN_ORDER)

    for cell_name, meta in cells:
        # Initialize row with all keys in MANIFEST_COLUMN_ORDER
        row = {key: meta.get(key, "") for key in MANIFEST_COLUMN_ORDER}

        # Add any remaining keys not in MANIFEST_COLUMN_ORDER and not in the analysis config
        extra_keys = (set(meta.keys()) - analysis_columns_set) - manifest_columsn_set
        for key in extra_keys:
            row[key] = meta[key]

        # explicitly set columns that may have updated data from other tables
        row["device_id"] = cell_name

        cell_device_groups = device_groups.get(cell_name, "").split(",")

        # setting the primary device group to oldest device group if is not explicitly set
        if row.get("device_group_id") == "" and (len(cell_device_groups) > 0):
            row["device_group_id"] = cell_device_groups[0]

        # compile all other device groups that are not equal to the primary device group
        row["additional_device_groups"] = ",".join([g for g in cell_device_groups if g != row.get("device_group_id")])
        rows.append(row)

    df = pd.DataFrame(rows)

    # Ensure all MANIFEST_COLUMN_ORDER columns are present, even if rows is empty
    for key in MANIFEST_COLUMN_ORDER:
        if key not in df.columns:
            df[key] = ""

    if not df.empty:
        df.sort_values(by=["device_group_id", "device_id"], inplace=True)

    # Reorder columns: MANIFEST_COLUMN_ORDER first, then the rest
    ordered_cols = MANIFEST_COLUMN_ORDER + [col for col in df.columns if col not in MANIFEST_COLUMN_ORDER]
    df = df[ordered_cols]

    output = io.StringIO()
    df.to_csv(output, index=False, na_rep="")
    return output


def reconstruct_analysis_config_file(mask: models.Mask) -> io.StringIO:
    cells = query_mask_devices(mask)

    rows = []
    for cell_name, meta in cells:
        # Process measurement parameters
        meas_keys = meta.get("measurement_analysis", [])
        meas_type = meta.get("measurement_analysis_type")
        meas_params = meta.get("measurement_analysis_parameters", {})
        set_meas_params = get_set_params(meas_keys, meas_params, measurement.FUNCTION_LOOKUP)

        # Process die parameters
        die_keys = meta.get("die_analysis", [])
        die_type = meta.get("die_analysis_type")
        die_params = meta.get("die_analysis_parameters", {})
        set_die_params = get_set_params(die_keys, die_params, die.FUNCTION_LOOKUP)

        analysis_keys = meta.get("analysis_keys", "")
        display_device_group_name = meta.get("device_group_id", "")

        rows.append(
            {
                "device_id": cell_name,
                "device_group_id": display_device_group_name,
                "measurement_analysis": f"[{','.join(meas_keys)}]" if meas_keys else "",
                "measurement_analysis_type": meas_type or "",
                "measurement_analysis_parameters": json.dumps(set_meas_params) if set_meas_params else "",
                "die_analysis": f"[{','.join(die_keys)}]" if die_keys else "",
                "die_analysis_type": die_type or "",
                "die_analysis_parameters": json.dumps(set_die_params) if set_die_params else "",
                "analysis_keys": analysis_keys if analysis_keys else "",
            }
        )

    df = pd.DataFrame(rows)
    if rows:
        df.sort_values(by=["device_group_id", "device_id"], inplace=True)

    output = io.StringIO()
    df.to_csv(output, index=False)
    return output


def update_analysis_configuration(mask, rows, cell_map):
    cells_to_update = []
    for row in rows:
        if row.get("device_id") in cell_map:
            analysis_keys = row.get("analysis_keys")
            if analysis_keys:
                validate_raw_analysis_keys(analysis_keys)
            validate_and_set_analysis_configuration(row)
            db_cell = cell_map[row.get("device_id")]
            db_cell.meta = db_cell.meta or {}
            cell_meta = {k: v for k, v in db_cell.meta.items() if k not in ANALYSIS_COLUMN_NAMES}
            cell_meta.update({k: v for k, v in row.items() if k in ANALYSIS_COLUMN_NAMES})
            db_cell.meta = cell_meta
            flag_modified(db_cell, "meta")
            current_app.logger.info("Updating cell id=%s meta=%s", db_cell.id, db_cell.meta)
            cells_to_update.append(db_cell)
    # Commit the session
    models.db.session.bulk_save_objects(cells_to_update)
    models.db.session.commit()


def update_existing_cells(mask, rows, cell_map):
    """Updates any existing cells"""
    cells_to_update = []
    for row in rows:
        if row.get("device_id") in cell_map:
            db_cell = cell_map[row.get("device_id")]
            db_cell.description = row.get("device_description")
            db_cell.meta = db_cell.meta or {}
            db_cell.meta = {**db_cell.meta, **row}
            db_cell.meta = {k: v for k, v in db_cell.meta.items() if k in set(row.keys() | ANALYSIS_COLUMN_NAMES)}
            db_cell.visible = True
            cells_to_update.append(db_cell)

    # Commit the session
    models.db.session.bulk_save_objects(cells_to_update)
    models.db.session.commit()


def create_new_cells(mask, rows, cell_map):
    """Creates all the necessary new cells"""
    cells_to_insert = []
    for row in rows:
        if row.get("device_id") not in cell_map:
            cells_to_insert.append(
                dict(
                    name=row.get("device_id"),
                    mask_id=mask.id,
                    visible=True,
                    meta=row,
                    description=row.get("device_description"),
                )
            )

    # Commit the session
    models.db.session.bulk_insert_mappings(models.Cell, cells_to_insert)


def get_mask_device_groups(mask):
    device_groups = (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Cell)
        .filter(models.DeviceGroup.mask_id == mask.id)
        .all()
    )

    return [device_group.name for device_group in device_groups if device_group]


def create_device_groups(mask, rows):
    """Creates any device groups defined in the manifest"""
    device_groups = set(row.get("device_group_id").strip() for row in rows if row.get("device_group_id"))
    device_groups |= set(chain(*[_get_additional_device_groups(row) for row in rows]))
    device_groups -= {None}
    current_mask_device_groups = get_mask_device_groups(mask)
    device_groups_to_insert = [dict(name=dg, mask_id=mask.id) for dg in device_groups if dg not in current_mask_device_groups]
    models.db.session.bulk_insert_mappings(models.DeviceGroup, device_groups_to_insert)


def apply_cell_meta(mask, cell_map, meta):
    for cell in cell_map.values():
        if cell.name in meta:
            cell.meta = cell.meta or {}
            update_data = {k: v for k, v in meta[cell.name].items() if k in ANALYSIS_COLUMN_NAMES}
            cell.meta.update(update_data)
            flag_modified(cell, "meta")
    models.db.session.commit()


def create_cell_references(mask, rows, cell_map, top_cell):
    """Create any necessary cell references"""
    if mask.has_gds:
        return

    refs_to_insert = [
        dict(
            x=row["x"],
            y=row["y"],
            parent_id=top_cell.id,
            cell_id=cell_map[row["device_id"]].id,
        )
        for row in rows
    ]
    models.db.session.bulk_insert_mappings(models.CellReference, refs_to_insert)


def delete_existing_devices(mask):
    """Delete any devices and their associations that were created by a previous manifest"""
    query = models.Device.query
    query = query.join(models.Cell, models.Device.cell_id == models.Cell.id)
    query = query.filter(models.Cell.mask_id == mask.id)
    ids = [device.id for device in query.all()]
    (
        models.db.session.execute(
            models.device_device_group_association.delete().where(models.device_device_group_association.c.device_id.in_(ids))
        )
    )
    models.db.session.commit()
    (models.db.session.execute(models.Device.__table__.delete().where(models.Device.id.in_(ids))))
    models.db.session.commit()


def delete_existing_device_groups(mask):
    """Delete device groups that were created by a previous manifest"""
    query = models.DeviceGroup.query
    query = query.filter(models.DeviceGroup.mask_id == mask.id)
    ids = [device_group.id for device_group in query.all()]
    (models.db.session.execute(models.DeviceGroup.__table__.delete().where(models.DeviceGroup.id.in_(ids))))
    models.db.session.commit()


def find_devices(device_map, cell_name, x, y):
    """Tries to find an existing device"""
    if cell_name not in device_map:
        return []
    if len(device_map[cell_name]) == 1:  # If there's a single match, return it
        return device_map[cell_name]
    if x is not None and y is not None:  # Try to match on location
        for device in device_map[cell_name]:
            if int(device.x) == int(x) and int(device.y) == int(y):
                return [device]
    # Give up and return all matching devices
    return device_map[cell_name]


def update_existing_devices(mask, rows, device_map):
    """Just sets the location and metadata on existing devices"""
    devices_to_update = []
    for row in rows:
        devices = find_devices(device_map, row["device_id"], row["x"], row["y"])
        for device in devices:
            device.meta = row
            devices_to_update.append(device)
    models.db.session.bulk_save_objects(devices_to_update)


def create_new_devices(mask, rows, device_map, cell_map):
    """Create all of the devices"""
    devices_to_insert = []
    for row in rows:
        x, y = row["x"], row["y"]
        if len(find_devices(device_map, row["device_id"], x, y)) == 0:
            cell = cell_map[row["device_id"]]
            rt = affine.AffineTransform()
            gt = affine.AffineTransform()
            gt.translate(x, y)
            devices_to_insert.append(
                dict(
                    x=x,
                    y=y,
                    cell_id=cell.id,
                    bbox=[[x - 100, y - 100], [x + 100, y + 100]],
                    transform_relative=rt.matrix,
                    transform_global=gt.matrix,
                )
            )

    models.db.session.bulk_insert_mappings(models.Device, devices_to_insert)

    # Set mask.has_device_locations
    if any(row.get("x", 0) != 0 or row.get("y", 0) != 0 for row in devices_to_insert):
        mask.has_device_locations = True
        models.db.session.add(mask)
        models.db.session.commit()


def update_device_groups(mask, rows, device_map):
    """Checks that all devices are added to the appropriate device groups"""
    # Figure out what we have to do
    device_groups = get_device_groups(mask)
    wip = {key: set(value.devices) for key, value in device_groups.items()}
    for row in rows:
        devices = find_devices(device_map, row["device_id"], row["x"], row["y"])
        device_group_names = set()
        if row.get("device_group_id"):
            device_group_names.add(row.get("device_group_id").strip())
        device_group_names |= _get_additional_device_groups(row)
        device_group_names -= {None}
        for dg in device_group_names:
            wip[dg] |= set(devices)

        # remove devices from wip dicts that no longer are associated
        for d in devices:
            # get the names of device groups that are currenlty associated with the devices
            associated_device_group_names = {dg.name for dg in d.device_groups}
            # compare if any names are no longer associated
            unassociated_device_group_names = associated_device_group_names - device_group_names
            for udgn in unassociated_device_group_names:
                # remove the name from the set of the device group
                wip[udgn].discard(d)

    device_groups_to_update = []
    for key, device_group in device_groups.items():
        device_group.devices = list(wip[device_group.name])
        device_groups_to_update.append(device_group)
    models.db.session.bulk_save_objects(list(device_groups_to_update))


def delete_empty_device_groups(mask, rows):
    device_groups = set(row.get("device_group_id").strip() for row in rows if row.get("device_group_id"))
    device_groups |= set(chain(*[_get_additional_device_groups(row) for row in rows]))
    device_groups -= {None}

    device_groups_to_keep = (
        models.DeviceGroup.query.join(models.device_device_group_association)
        .join(models.Device)
        .join(models.Cell)
        .filter(models.DeviceGroup.mask_id == mask.id)
        .filter(models.DeviceGroup.name.in_(list(device_groups)))
        .all()
    )
    device_group_ids = [device_group.id for device_group in device_groups_to_keep if device_group]

    device_groups_to_delete = (
        models.DeviceGroup.query.filter(~models.DeviceGroup.id.in_(device_group_ids)).filter(models.DeviceGroup.mask_id == mask.id).all()
    )
    delete_device_group_ids = [device_group.id for device_group in device_groups_to_delete if device_group]

    if device_group_ids:
        models.db.session.execute(
            models.device_device_group_association.delete().where(
                models.device_device_group_association.c.device_group_id.in_(delete_device_group_ids)
            )
        )
        models.db.session.commit()
        models.db.session.execute(models.DeviceGroup.__table__.delete().where(models.DeviceGroup.id.in_(delete_device_group_ids)))
        models.db.session.commit()


def set_flag(mask):
    """Just sets the has_manifest flag"""
    mask.has_manifest = True
    models.db.session.commit()


class ManifestCellValidationError(Exception):
    pass


def _get_cells_with_device_group_query(mask):
    return (
        models.Cell.query.join(models.Device)
        .join(models.device_device_group_association)
        .join(models.DeviceGroup)
        .filter(models.Cell.mask_id == mask.id)
    )


def _get_additional_device_groups(row: dict[str, str]) -> Set[str]:
    if row.get("additional_device_groups"):
        return set(dg.strip() for dg in row.get("additional_device_groups").split(",") if dg)
    return set()


def attach_history(mask, manifest_rows, user_id, attachment_type: MaskAttachments):
    if attachment_type == MaskAttachments.MANIFEST:
        attachment_path = storage.get_manifest_file(mask)
    elif attachment_type == MaskAttachments.ANALYSIS_CONFIG:
        attachment_path = storage.get_analysis_config_file(mask)
    else:
        raise NotImplementedError(f"Could not attach history of attachment_type {attachment_type}")
    target_model_name = "mask"
    target_model_id = mask.id
    file_contents = attachment_path.read()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    add_attachment(
        target_model_name,
        target_model_id,
        file_contents,
        ".csv",
        attachment_name=f"{mask.name}_{attachment_type.value}_{timestamp}",
        description=f"Uploaded {attachment_type.value} for mask {mask.id}",
        meta=json.dumps({attachment_type.value: True}),
        user_id=user_id,
    )


def standard_tests_from_manifest(mask: models.Mask, rows: dict, user_id: int) -> Union[dict[str, set[str]], list]:
    """
    Creates standard tests as specified in the manifest file with column name 'standard_tests'

    The function requires that the format of the column be comma-separated (e.g. item_1, item_2 or ["item_1, "item_2"])

    """
    errors = list()
    tests = dict()
    for row in rows:
        if row.get("standard_tests"):
            try:
                row_tests = row.get("standard_tests").strip("[").strip("]").replace(" ", "").split(",")
                for test in row_tests:
                    try:
                        tests[test].append(row.get("device_group_id"))
                    except KeyError:
                        tests[test] = [row.get("device_group_id")]
            except Exception:
                errors.append(row)
    sets = dict()
    for name, test in tests.items():
        sets[name] = set(test)

    for name, group_names in sets.items():
        device_groups = list()
        for group_name in group_names:
            device_group = models.DeviceGroup.query.filter(
                models.DeviceGroup.name == group_name,
                models.DeviceGroup.mask_id == mask.id,
            ).one()
            device_groups.append(device_group)

        standard_test = models.StandardTest.query.filter(
            models.StandardTest.name == name,
            models.StandardTest.mask_id == mask.id,
        ).one_or_none()

        if standard_test is None:
            standard_test = models.StandardTest(
                name=name,
                mask_id=mask.id,
                device_groups=device_groups,
            )
            models.db.session.add(standard_test)
            models.db.session.commit()
            message = (
                f"Created standard test through manifest upload.<div> Name: {name}</div>"
                f"<div> # of Device Groups: {len(device_groups)}</div>"
                f"<div>{[g.name for g in device_groups]}</div>"
            )
            make_standard_test_status_change(standard_test.id, message, user_id)
        else:
            added_groups, removed_groups = create_device_group_association(standard_test, groups=[g.id for g in device_groups])
            message = "<div>Updated standard test through manifest upload.</div>"
            if added_groups:
                message += f"<div>Added {len(added_groups)} groups to test.</div><div>{added_groups}</div>"
            if removed_groups:
                message += f"<div>Removed {len(removed_groups)} groups from test.</div><div>{removed_groups}</div>"
            make_standard_test_status_change(standard_test.id, message, user_id)
    return sets, errors
