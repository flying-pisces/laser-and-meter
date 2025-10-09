"""
Code for parsing run files - an esoteric excel-based format used by PsiQuantum
"""

import io
from io import BytesIO
from pathlib import Path
import re
import itertools
from collections import defaultdict
from typing import Dict, Iterable, Any, Optional, Union

from openpyxl.reader.excel import load_workbook
from sqlalchemy.orm import load_only, joinedload, lazyload
from sqlalchemy import case, func, literal, Float, or_, cast, String
from flask import url_for, current_app
from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from maskhub import models
from maskhub import links

TEMPERATURE_COL = "Temperature"
DIE_COL = "Die"
TEST_COL = "Test? (Y/N)"
LOT_COL = "Lot ID"
WAFER_COL = "Wafer ID"
SHEET_NAME_CHARACTER_LIMIT = 31

runfile_column_dict_index = {TEMPERATURE_COL: 0, "Site": 1, DIE_COL: 2, TEST_COL: 3, LOT_COL: 4, WAFER_COL: 5}


class RetestSheetEntry(object):
    def __init__(self, runtab_name, main_run_entry, temperature):
        self.runtab_name = runtab_name
        self.main_run_entry = main_run_entry
        self.temperature = temperature


class RunfileEntry(object):
    def __init__(self, runtab_name, main_tab_index, material_dict):
        self.runtab_name = runtab_name
        self.main_tab_index = main_tab_index
        self.die = material_dict[DIE_COL]
        self.lot = material_dict[LOT_COL]
        self.wafer = material_dict[WAFER_COL]
        self.temperature = material_dict[TEMPERATURE_COL]
        self.todo_measure = True


def get_run_measurements(current_run_id) -> list:
    # get ordered list by end_time of measurements
    m = models.Measurement
    current_measurements = (
        models.Measurement.query.join(models.Device, models.Device.id == m.device_id)
        .join(models.Cell, models.Cell.id == models.Device.cell_id)
        .join(models.Die, models.Die.id == m.die_id)
        .join(models.Wafer, models.Wafer.id == models.Die.wafer_id)
        .filter(m.run_id == current_run_id)
        .order_by(m.end_time.asc())
        .all()
    )
    return current_measurements


def identify_run_progress(current_measurements, runfile_entries: list[RunfileEntry], parsed_sheet) -> list[RunfileEntry]:
    progressed_runfile_entries = []

    # iterate both current_measurements and the runfile entries ordered by time to determine which RunfileEntries were run
    measurement_index = 0
    for runfile_entry in runfile_entries:
        device_id_index = None
        runfile_device_index = 0
        runfile_sheet = parsed_sheet[runfile_entry.runtab_name]
        while (measurement_index < len(current_measurements)) and runfile_device_index < len(runfile_sheet):
            if "device_id" in runfile_sheet[runfile_device_index]:
                device_id_index = runfile_sheet[runfile_device_index].index("device_id")
                current_app.logger.info(f"device_id is at column {device_id_index}")
                runfile_device_index += 1
            current_measurement = current_measurements[measurement_index]
            if _compare_measurement_runfile_entry(current_measurement, runfile_entry, runfile_sheet[runfile_device_index][device_id_index]):
                # found a matching runfile entry
                progressed_runfile_entries.append((runfile_entry, runfile_sheet[runfile_device_index][device_id_index]))

                # look at the next measurement and the next runfile entry
                measurement_index += 1
                runfile_device_index += 1
                continue
            # iterate measurements until it matches the runfile entry
            measurement_index += 1

    return progressed_runfile_entries


def _compare_measurement_runfile_entry(measurement_entry, runfile_entry: RunfileEntry, device_name) -> bool:
    return (
        runfile_entry.wafer == measurement_entry.die.wafer.name
        and runfile_entry.die == f"({measurement_entry.die.x},{measurement_entry.die.y})"
        and device_name == measurement_entry.device.cell.name
    )


def identify_submitted_run(runfile_run_tab: list, measurement_list: list[models.Measurement]) -> list[RunfileEntry]:
    """
    measurement_list an ordered list of measurements from the run to identify the run's progress to be used to removed
    passed measurements for retest

    returns a list of indexes that have been marked for running and that have been run based on measurements

    raises exceptions if progress cannot be identified
    """
    device_run_tab_name = None
    current_label_index = {}
    material_rows = []
    last_row_labeled = False
    last_temperature = None
    for main_tab_index, runfile_run_tab_row in enumerate(runfile_run_tab):
        # blank row
        if all(col is None for col in runfile_run_tab_row):
            last_row_labeled = False
            continue

        # run tab name
        elif runfile_run_tab_row[0] is not None and all(col is None for col in runfile_run_tab_row[1:]):
            device_run_tab_name = runfile_run_tab_row[0]

        # column labels
        elif all(idx in list(runfile_column_dict_index.keys()) for idx in runfile_run_tab_row):
            # update the column labels to be the current index
            for lable_index, label in enumerate(runfile_run_tab_row):
                current_label_index[label] = lable_index
            last_row_labeled = True

        # materials
        elif last_row_labeled:
            material_dict = current_label_index.copy()
            for (
                ck,
                cv,
            ) in current_label_index.items():
                material_dict[ck] = runfile_run_tab_row[cv]
            was_tested = material_dict.get("Test? (Y/N)")
            if material_dict.get(TEMPERATURE_COL) is None:
                material_dict[TEMPERATURE_COL] = last_temperature
            else:
                last_temperature = material_dict[TEMPERATURE_COL]
            if was_tested and was_tested.upper() == "Y":
                material_rows.append(
                    RunfileEntry(runtab_name=device_run_tab_name, main_tab_index=main_tab_index, material_dict=material_dict)
                )

    return material_rows


def create_new_sheets(good_materials, runfile_entries: list[tuple[RunfileEntry, str]], original_runfile):
    added_sheets = []
    previous_sheet = runfile_entries[0][0].runtab_name
    previous_wafer = runfile_entries[0][0].wafer
    previous_die = runfile_entries[0][0].die
    previous_entry = runfile_entries[0][0]
    copied_sheet = []

    for entry, device_name in runfile_entries:
        if previous_sheet != entry.runtab_name or previous_wafer != entry.wafer or previous_die != entry.die:
            # process previous group
            og_sheet = original_runfile[previous_sheet]
            device_id_index = og_sheet[0].index("device_id") if "device_id" in og_sheet[0] else None
            if device_id_index is not None:
                for row in og_sheet[1:]:
                    if not _is_good_device(row[device_id_index], previous_die, previous_wafer, good_materials):
                        copied_sheet.append(row)

            if copied_sheet:
                new_sheet_name = generate_retest_sheetname(previous_sheet, original_runfile.keys())
                original_runfile[new_sheet_name] = [og_sheet[0]] + copied_sheet
                added_sheets.append(
                    RetestSheetEntry(new_sheet_name, original_runfile["Runs"][previous_entry.main_tab_index], entry.temperature)
                )

            # reset group
            previous_sheet, previous_wafer, previous_die = entry.runtab_name, entry.wafer, entry.die
            previous_entry = entry
            copied_sheet = []

    # flush the last group
    og_sheet = original_runfile[previous_sheet]
    device_id_index = og_sheet[0].index("device_id") if "device_id" in og_sheet[0] else None
    if device_id_index is not None:
        for row in og_sheet[1:]:
            if not _is_good_device(row[device_id_index], previous_die, previous_wafer, good_materials):
                copied_sheet.append(row)

    if copied_sheet:
        new_sheet_name = generate_retest_sheetname(previous_sheet, original_runfile.keys())
        original_runfile[new_sheet_name] = [og_sheet[0]] + copied_sheet
        added_sheets.append(RetestSheetEntry(new_sheet_name, original_runfile["Runs"][previous_entry.main_tab_index], entry.temperature))

    return added_sheets


def _is_good_device(og_device, die, wafer, good_materials):
    """
    checks if current device is in the good materials list
    """
    try:
        good_materials[wafer][die][og_device]
        return True
    except KeyError:
        return False


def set_run_id_retest(parsed_workbook, retest_string="retest-"):
    for row in parsed_workbook["Material"]:
        if "Run ID" in row[0]:
            row[1] = retest_string + row[1]
            return row[0]
    raise IndexError("unable to update and find Run ID")


def insert_runfile_entries(parsed_workbook, editted_runfile_entries: list[RetestSheetEntry]):
    for editted_rf in editted_runfile_entries:
        new_sheet_name = editted_rf.runtab_name
        old_materials = editted_rf.main_run_entry
        # append new entries to the bottom
        # add blank row
        blank_row = [None for _ in runfile_column_dict_index.keys()]
        parsed_workbook["Runs"].append(blank_row)
        # add sheetname
        sheet_row = [None for _ in runfile_column_dict_index.keys()]
        sheet_row[0] = new_sheet_name
        parsed_workbook["Runs"].append(sheet_row)
        # add column names
        parsed_workbook["Runs"].append([_ for _ in runfile_column_dict_index.keys()])
        # add materials
        new_sheet = parsed_workbook[new_sheet_name]
        if len(new_sheet) == 1 or all(not any(c not in ("", None) for c in r) for r in new_sheet[1:]):
            parsed_workbook["Runs"].append([o if o != "Y" else "N" for o in old_materials])
        else:
            parsed_workbook["Runs"].append([o if o != "N" else "Y" for o in old_materials])
        parsed_workbook["Runs"][-1][runfile_column_dict_index[TEMPERATURE_COL]] = editted_rf.temperature
        # update the old material's Y to N since the retest is being appended
        for m in range(len(old_materials)):
            if old_materials[m] == "Y":
                old_materials[m] = "N"


def write_sheet(ws: Worksheet, rows) -> None:
    """
    Populate an openpyxl worksheet from a 2D rows structure.
    Values are written as-is (same as parse_sheet used .value).
    """
    for row in rows:
        # ensure it's a list (append accepts any iterable, but list is safest)
        ws.append(list(row))


def update_specific_sheets_in_place(
    original_file: BytesIO | bytes,  # the original XLSX bytes or stream
    updates,  # {sheet_name: 2D rows} like your parsed workbook
    sheets_to_replace: Iterable[str],  # which sheet names to rewrite
) -> bytes:
    """
    Open the original workbook and replace ONLY the specified sheets' contents.
    Other sheets (and their images/drawings) are left intact.
    If a replace-target sheet doesn't exist, it is created (appended at end).
    """
    if isinstance(original_file, bytes):
        bio = BytesIO(original_file)
    else:
        # it's a file-like; copy to a BytesIO so we can read again on save
        bio = BytesIO(original_file.read())
        bio.seek(0)

    # Must NOT use read_only=True; we are modifying in place.
    # keep_vba=True is needed to preserve macros in .xlsm files.
    wb = load_workbook(filename=bio, read_only=False, data_only=False, keep_links=True)

    # Remember current order so recreated sheets go back in the same slot.
    name_to_index = {name: idx for idx, name in enumerate(wb.sheetnames)}

    for name in sheets_to_replace:
        rows = updates.get(name, [])
        # Remove and recreate the sheet to avoid leaving stale drawings on that sheet.
        if name in wb.sheetnames:
            idx = name_to_index[name]
            ws_old = wb[name]
            wb.remove(ws_old)
            ws = wb.create_sheet(title=name, index=idx)
        else:
            ws = wb.create_sheet(title=name)

        # Write the provided 2D rows (reuse your write_sheet)
        write_sheet(ws, rows)

    # Save to bytes
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def create_retest_runfile(
    run_id: int,
    original_xlsx: Union[str, Path, bytes, BytesIO],
) -> bytes:
    orig_bytes = bytes(original_xlsx)

    # --- parse original workbook into dict-of-rows ---
    parsed = parse_runfile(BytesIO(orig_bytes))

    # --- compute which materials passed and run progress ---
    passed_devices = get_passed_devices(run_id)
    measurements = get_run_measurements(run_id)
    runfile_entries = identify_submitted_run(parsed["Runs"], measurements)
    runfile_entries = identify_run_progress(measurements, runfile_entries, parsed)

    # --- create new *_retestN sheets in the parsed dict (copying only failing devices) ---
    todo_edit_runfile_entries = create_new_sheets(passed_devices, runfile_entries, parsed)

    # --- update "Material" (prefix Run ID) and append to "Runs" ---
    set_run_id_retest(parsed)
    insert_runfile_entries(parsed, todo_edit_runfile_entries)

    # --- only rewrite changed sheets; keep others (and their images/drawings) intact ---
    retest_sheet_names = sorted({rse.runtab_name for rse in todo_edit_runfile_entries})  # alphabetical
    sheets_to_replace: Iterable[str] = ["Runs", "Material", *retest_sheet_names]

    updated_bytes = update_specific_sheets_in_place(
        original_file=BytesIO(orig_bytes),
        updates=parsed,
        sheets_to_replace=sheets_to_replace,  # MUST be an ordered sequence (list), not a set
    )
    buf = BytesIO(updated_bytes)
    buf.seek(0)
    return buf


def build_workbook(parsed, sheet_order: Optional[Iterable[str]] = None) -> Workbook:
    """
    Given the parsed runfile output (sheet title -> 2D list of values),
    create and return an openpyxl Workbook.
    """
    wb = Workbook()
    # openpyxl creates a default sheet; we'll remove it unless we're about to reuse it
    default = wb.active
    used_default = False

    titles = list(sheet_order) if sheet_order is not None else list(parsed.keys())
    if not titles:
        # empty workbook; keep default sheet empty
        return wb

    for i, title in enumerate(titles):
        rows = parsed.get(title, [])
        if i == 0:
            ws = default
            ws.title = title
            used_default = True
        else:
            ws = wb.create_sheet(title=title)
        write_sheet(ws, rows)

    if not used_default and default in wb.worksheets:
        wb.remove(default)
    return wb


def generate_retest_sheetname(original_sheet_name: str, existing_sheet_names):
    rename_index = 0
    while True:
        new_sheetname = f"retest{rename_index}_{original_sheet_name}"
        if len(new_sheetname) > SHEET_NAME_CHARACTER_LIMIT:
            new_sheetname = new_sheetname[:SHEET_NAME_CHARACTER_LIMIT]
        if new_sheetname not in existing_sheet_names:
            return new_sheetname
        rename_index += 1


def parse_sheet(ws):
    """Parse a single sheet"""
    output = []
    empty_rows = 0
    for row in ws.iter_rows():
        row = [x.value for x in row]
        output.append(row)
        if not any(x not in ("", None) for x in row):
            empty_rows += 1
            if empty_rows > 100:
                return output
    return output


def parse_runfile(rf):
    """Parse an entire runfile - given a buffer"""
    output = {}
    wb = load_workbook(filename=io.BytesIO(rf.read()), read_only=True, keep_links=False)
    for ws in wb:
        output[ws.title] = parse_sheet(ws)
    return output


def translate_key(k):
    """Normalizes a few keys"""
    k = k.lower().strip().replace(" ", "_")
    k = k.replace("notes/comments", "comments")
    k = k.replace("mask_to_dft_delta_angle_(degrees)", "mask_to_dft_delta_angle")
    k = k.replace("wafer_notes_(optional)", "wafer_notes")
    k = k.replace("notch_angle_(degrees)", "notch_angle")
    k = k.replace("test?_(y/n)", "to_test")
    return k


def blank_row_separated(rows):
    """Handles the "empty-row-separated" format used by runfiles"""
    chunk = []
    for row in rows:
        if all(x is None for x in row):
            yield chunk
            chunk = []
        else:
            chunk.append(row)
    yield chunk


def run_id_separated(rows):
    """Handles data which is separated by "the "Run ID" row"""
    for index, row in enumerate(rows):
        if row[0].lower().strip() == "run id":
            return rows[:index], rows[index:]
    raise ValueError("Couldn't find a Run ID in the runfile")


def fill_blanks(rows):
    """Fills empty cells with the "previous" value"""
    prev = None
    for row in rows:
        prev = [r or p for r, p in zip(row, prev)] if prev else row
        yield prev


def get_material(workbook):
    """Get a summary of wafers from the Material tab"""
    material = workbook["Material"]
    chunks = list(blank_row_separated(material))
    if len(chunks) == 1:
        metadata, wafers = run_id_separated(material)
    else:
        metadata, wafers = itertools.chain(*chunks[:2]), chunks[2]
    output = {translate_key(row[0]): row[1] for row in metadata}
    output["wafers"] = get_wafers(wafers)
    return output


def get_wafers(rows):
    """Get a summary of wafers from the Material tab"""
    keys = [row[0] for row in rows]
    size = next(len(row[1:]) for row in rows)
    columns = [[row[i] for row in rows] for i in range(1, size + 1)]
    columns = [c for c in columns if not all(v in [None, ""] for v in c)]
    columns = [c for c in columns if "Open in MH" not in c]
    return [{translate_key(k): v for k, v in zip(keys, c)} for c in columns]


def get_objects_by_name(model, items, key):
    """Lookup a bunch of things by name"""
    names = set(str(item[key]) for item in items if key in item)
    keys = set(key for item in items for key in item.keys())
    groups = {name: [item for item in items if item.get(key) == name] for name in names}
    summaries = {key: {k: {i.get(k) for i in value} for k in keys} for key, value in groups.items()}
    query = model.query.filter(model.name.in_(names))
    query = query.options(load_only(model.id, model.name, model.description))
    query = query.enable_eagerloads(False)
    db_objs = {item.name: item for item in query.all()}
    summaries = {
        k: dict(
            **v,
            **{a: getattr(db_objs.get(k), a) for a in ["id", "name", "description"]},
            link=links.link_url(db_objs.get(k)),
        )
        for k, v in summaries.items()
        if k in db_objs
    }
    return summaries


def get_objects(material):
    """Get links to everything we might want to link to"""
    mask = models.Mask.query.filter_by(id=material["mask_id"]).scalar()
    return dict(
        wafers=get_objects_by_name(models.Wafer, material["wafers"], "wafer_id"),
        lots=get_objects_by_name(models.Lot, material["wafers"], "lot_id"),
        mask=mask,
        mask_url=links.link_url(mask) if mask else None,
        home_device_url=links.link_url(
            models.Device.query.join(models.Device.cell).filter(models.Cell.name == material["home_device_id"]).scalar()
        )
        if "home_device_url" in material
        else None,
    )


def make_die(columns, data):
    """Make a die"""
    output = {translate_key(k): v for k, v in zip(columns, data) if k}
    output["to_test"] = output.get("to_test").strip() == "Y"
    die_fmt = r"\(?\s*(-?\d)+\s*,\s*(-?\d)+\s*\)?"
    output["die"] = [int(x) for x in re.match(die_fmt, output.get("die")).groups()]
    return output


def get_runs(workbook):
    """Get the runs"""
    worksheets = [v for k, v in workbook.items() if k.startswith("Run")]
    chunks = list(c for ws in worksheets for c in blank_row_separated(ws) if c)
    for chunk in chunks:
        yield dict(
            name=chunk[0][0],
            dies=[make_die(chunk[1], row) for row in fill_blanks(chunk[2:])],
        )


def get_device_objects(device_names, mask):
    """Get database objects for all devices"""
    query = models.Device.query
    query = query.join(models.Device.cell)
    query = query.join(models.Cell.mask)
    query = query.filter(models.Mask.id == mask.id)
    query = query.filter(models.Cell.name.in_(device_names))
    query = query.options(lazyload("*"))
    query = query.options(joinedload(models.Device.cell))
    return {d.cell.name: d for d in query.all()}


def get_devices(workbook, mask):
    """Get the all the devices"""
    special = ["Material", "Default_Test_Settings", "Runs"]
    worksheets = {k: v for k, v in workbook.items() if k not in special and v}
    for worksheet_name, worksheet in worksheets.items():
        columns = worksheet[0]
        rows = [{k: v for k, v in zip(columns, row)} for row in worksheet[1:]]
        rows = [row for row in rows if row.get("device_id")]
        rows = [{k: v for k, v in row.items() if k} for row in rows]
        devices = get_device_objects((row["device_id"] for row in rows), mask=mask) if mask else {}
        rows = [dict(device=devices.get(row["device_id"]), **row) for row in rows]
        yield worksheet_name, rows


def get_default_test_settings(workbook):
    """Get the default test settings"""
    if "Default_Test_Settings" not in workbook:
        return {}

    worksheet = workbook["Default_Test_Settings"]
    output = {}
    for chunk in blank_row_separated(worksheet[1:]):
        if chunk:
            output[chunk[0][0]] = {row[1]: row[2] for row in chunk}
    return output


def get_run_summary(runs, objects, devices):
    """Get a simplified summary of all the runs in the runfile"""
    devices = {k: v for k, v in devices}
    for run in runs:
        dies = run["dies"]
        for temperature in set(die.get("temperature") for die in dies):
            for slot in set(die.get("slot") for die in dies):
                subset = [d.get("die") for d in dies if d.get("temperature") == temperature and d.get("slot") == slot and d.get("to_test")]
                coordinates = "_".join("{:},{:}".format(*die) for die in subset)
                thumbnail_url = url_for(
                    "frontend.runfile_minimap",
                    die_coordinates=coordinates,
                    width=40,
                )
                if subset:
                    yield dict(
                        name=run["name"],
                        device_count=len(devices.get(run["name"], [])),
                        die_count=len(subset),
                        temperature=temperature,
                        slot=slot,
                        thumbnail_url=thumbnail_url,
                    )


def get_passed_devices(
    run_id: int,
    heuristic_pass_threshold: float = 0.90,
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    hr = models.HeuristicResult
    m = models.Measurement
    d = models.Die
    w = models.Wafer
    r = models.Run
    s = models.TestStation
    dev = models.Device
    cell = models.Cell

    # "(x,y)" die label
    die_name_expr = func.concat(literal("("), cast(d.x, String), literal(","), cast(d.y, String), literal(")")).label("die_name")

    # --- Aggregates ---
    # Use raw expressions (unlabeled) for CASE math, then label once when selected.
    heuristic_total_expr = func.count(hr.id)
    heuristic_pass_expr = func.sum(
        case(
            (or_(hr.success.is_(True), hr.exception.isnot(None)), 1),
            else_=0,
        )
    )

    # If there are zero heuristics, consider pass_rate = 1.0; else pass_count/total.
    heuristic_pass_rate_expr = case(
        (heuristic_total_expr == 0, cast(1.0, Float)),
        else_=cast(heuristic_pass_expr, Float) / func.nullif(heuristic_total_expr, 0),
    )

    rows = (
        m.query.with_entities(
            r.id.label("run_id"),
            w.id.label("wafer_id"),
            w.name.label("wafer_name"),
            d.id.label("die_id"),
            die_name_expr,
            m.device_id.label("device_id"),
            cell.name.label("device_name"),
            heuristic_total_expr.label("heuristic_total"),
            heuristic_pass_expr.label("heuristic_pass_count"),
            heuristic_pass_rate_expr.label("heuristic_pass_rate"),
        )
        .join(r, r.id == m.run_id)
        .outerjoin(hr, hr.measurement_id == m.id)  # keep OUTER so 0-heuristic rows appear
        .join(d, d.id == m.die_id)
        .join(w, w.id == d.wafer_id)
        .join(s, s.id == m.teststation_id)
        .join(dev, dev.id == m.device_id)
        .join(cell, dev.cell_id == cell.id)
        .filter(r.id == run_id)
        .group_by(
            r.id,
            w.id,
            w.name,
            d.id,
            d.x,
            d.y,  # used in die_name_expr
            m.device_id,
            cell.name,
        )
        .having(heuristic_pass_rate_expr >= heuristic_pass_threshold)
        .all()
    )

    # lookup[wafer_name][die_name][device_name] -> details
    lookup = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        lookup[row.wafer_name][row.die_name][row.device_name] = {
            "run_id": row.run_id,
            "wafer_id": row.wafer_id,
            "die_id": row.die_id,
            "device_id": row.device_id,
            "heuristic_total": int(row.heuristic_total or 0),  # will be 0 for no-heuristic rows
            "heuristic_pass_count": int(row.heuristic_pass_count or 0),
            "heuristic_pass_rate": float(row.heuristic_pass_rate or 0.0),  # will be 1.0 if total==0
        }

    # return plain dicts (prevents accidental auto-creation on missing keys)
    return {wname: dict(dies) for wname, dies in lookup.items()}
