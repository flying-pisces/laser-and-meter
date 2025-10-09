"""
This is where a bunch of heavy analysis jobs for masks and JSON live.
One of the nastiest problems which we attempt to solve here
is that manifests and GDS can be uploaded in any order...
"""

import io
import itertools
from maskhub import counting, jobs, models, naming, storage
from maskhub.entities.cell import gdspsi
from maskhub.entities.cell.gdspsi import drawing
from maskhub.entities.mask import manifest
from maskhub.entities.mask.manifest import MaskAttachments

ANALYZE_TIMEOUT = 60 * 60 * 4


def analyze_gds(mask):
    """Analyze the GDS"""
    job_type = models.CloudJobType.storage.value
    message_body = dict(mask_id=mask.id, job_type=job_type, target_model=models.Mask.model_name)

    jobs.enqueue_or_trigger(analyze_geometry, name=f"Analyze {mask.name} GDS", message_body=message_body)
    jobs.enqueue_or_trigger(make_thumbnail, name=f"Thumbnail {mask.name}", message_body=message_body)


def analyze_geometry(mask_id, job_id=None):
    """Highest-level sequencer for analyzing geometry"""
    mask = models.Mask.query.get(mask_id)
    jobs.set_progress(0, "Loading GDS", job_id)
    lib = gdspsi.GdsLibrary()
    gds = storage.get_gds_file(mask)
    lib.read_gds(gds, callback=lambda s: s)
    jobs.set_progress(5, "Deleting existing cell references", job_id)
    delete_existing_cell_references(mask)
    jobs.set_progress(10, "Analyzing bounding box", job_id)
    analyze_bounding_box(lib, mask)
    jobs.set_progress(20, "Analyzing cells", job_id)
    analyze_cells(lib, mask)
    jobs.set_progress(30, "Analyzing cell references", job_id)
    analyze_cell_references(lib, mask)
    jobs.set_progress(40, "Analyzing labels", job_id)
    analyze_labels(lib, mask)
    jobs.set_progress(100, "Done", job_id)
    mask.has_gds = True
    models.db.session.add(mask)
    models.db.session.commit()
    counting.delete_cached(models.Mask, mask.id, None)
    return mask


def get_cell_changes(lib, cell_map, mask):
    """Generator for cells to insert"""
    for name, cell in lib.cell_dict.items():
        data = dict(
            name=name,
            bbox=cell.get_bounding_box().tolist() or [[0, 0], [0, 0]],
            polygons=cell.to_json().get("polygonsets", []),
            gds=cell.to_gds(1000),
            mask_id=mask.id,
        )

        # Either use an existing cell or create a new one
        if name in cell_map:
            cell = cell_map[name]
            for key, value in data.items():
                setattr(cell, key, value)
            yield cell, True
        else:
            yield data, False


def analyze_cells(lib, mask):
    """
    Reads cells from a GDS library and adds them to the database
    """
    # Get a lookup table of existing cells
    cell_map = get_cell_map(mask)

    # Construct all the cells
    cell_changes = get_cell_changes(lib, cell_map, mask)
    cells_to_update = (c for c, update in cell_changes if update)
    cell_changes = get_cell_changes(lib, cell_map, mask)
    cells_to_insert = (c for c, update in cell_changes if not update)

    # Update/insert all the cells
    models.db.session.bulk_save_objects(cells_to_update)
    models.db.session.bulk_insert_mappings(models.Cell, cells_to_insert)

    # Set the top cell
    top_cell_name = lib.top_cell().name
    top_cell = models.Cell.query.filter(models.Cell.mask == mask, models.Cell.name == top_cell_name).first()
    mask.top_cell_id = top_cell.id
    models.db.session.add(top_cell)
    models.db.session.add(mask)
    models.db.session.commit()


def analyze_cell_references(lib, mask):
    """
    Creates all the cell references
    """
    # Get a mapping from names to DB IDs
    cell_map = get_cell_map(mask)

    # Make all the cell references
    references_to_insert = []
    for index, (name, cell) in enumerate(lib.cell_dict.items()):
        db_cell = cell_map[cell.name]
        parent_id = db_cell.id
        for e in cell.elements:
            if type(e) is not gdspsi.CellReference:
                continue

            # Build the CellReference
            json = e.to_json()
            x, y = json.pop("origin")
            cell_id = cell_map[json.pop("ref_cell")].id
            json.pop("transform")
            references_to_insert.append(dict(x=x or 0, y=y or 0, cell_id=cell_id, parent_id=parent_id, **json))

    # Commit the session
    models.db.session.bulk_insert_mappings(models.CellReference, references_to_insert)


def delete_existing_cell_references(mask):
    """Delete any cell references that may have been created by a manifest"""
    if mask.has_gds:
        return
    query = models.CellReference.query
    query = query.join(models.Cell, models.CellReference.cell_id == models.Cell.id)
    query = query.filter(models.Cell.mask_id == mask.id)
    ids = [cell_reference.id for cell_reference in query.all()]
    (models.db.session.execute(models.CellReference.__table__.delete().where(models.CellReference.id.in_(ids))))


def get_cell_map(mask):
    """Get a mapping from GDS cell names to database cells"""
    cells = models.Cell.query.filter_by(mask=mask)
    return {cell.name: cell for cell in cells}


def leftmost(label):
    """Used for sorting labels"""
    return label.position[0]


def analyze_label(label, is_input):
    """Analyze a label"""
    # Set the input port
    label["is_input"] = is_input

    # Add the type
    if naming.is_optical_io(label["text"]):
        label["type"] = "optical"
    if naming.is_electrical_io(label["text"]):
        label["type"] = "electrical"


def analyze_labels(lib, mask):
    """Analyze labels inside each cell, mark em up"""
    # Get a mapping from cell name to DB ID
    cellmap = get_cell_map(mask)

    # Iterate over the labels
    labels_to_insert = []
    for index, (name, cell) in enumerate(lib.cell_dict.items()):
        db_cell = cellmap[name]
        for index, label in enumerate(sorted(cell.labels, key=leftmost)):
            # Build the record
            db_label = dict(
                text=label.text,
                x=label.position[0],
                y=label.position[1],
                cell_id=db_cell.id,
            )

            # Do a little extra analysis
            analyze_label(db_label, index == 0)

            # Add to DB
            labels_to_insert.append(db_label)

    # Commit the session
    models.db.session.bulk_insert_mappings(models.Label, labels_to_insert)

    # Set the cell visibility
    cells_to_update = []
    for name, cell in lib.cell_dict.items():
        db_cell = cellmap[name]
        for index, label in enumerate(sorted(cell.labels, key=leftmost)):
            if naming.is_interesting(label.text):
                cellmap[name].visible = True
                cells_to_update.append(db_cell)

    # Commit the session
    models.db.session.bulk_save_objects(cells_to_update)


def analyze_bounding_box(lib, mask):
    """Figure out the top-level bounding box"""
    bb = lib.top_cell().get_bounding_box()
    mask.width = bb[1, 0] - bb[0, 0]
    mask.height = bb[1, 1] - bb[0, 1]
    mask.bbox = bb.tolist()
    models.db.session.add(mask)
    models.db.session.commit()


def make_thumbnail(mask_id, size=2000, job_id=None):
    """Makes a thumbnail of the mask. Can be pretty slow"""
    mask = models.Mask.query.get(mask_id)
    jobs.set_progress(0, "Loading GDS", job_id)
    lib = gdspsi.GdsLibrary()
    lib.read_gds(storage.get_gds_file(mask), callback=lambda x: x)
    lib.get_bounding_boxes()

    # Render an image
    jobs.set_progress(50, "Rendering", job_id)
    layermap = mask.layermap.mapping if mask.layermap else {}
    render = drawing.RenderedGdsLibrary(lib, callback=lambda x: x, tech=layermap)
    finished = drawing.FinishingTouches(render)
    finished.fill_background()
    finished.add_padding(-render.gutter)
    finished.invert()
    output = io.BytesIO()
    finished.image.write_to_png(output)
    output.seek(0)
    mask.screenshot = output.read()
    models.db.session.add(mask)
    models.db.session.commit()
    jobs.set_progress(100, "Done", job_id)


def get_device_map(mask):
    """Get a mapping from GDS cell names to sets of devices"""
    query = models.Device.query
    query = query.join(models.Cell)
    query = query.filter(models.Cell.mask_id == mask.id)
    return {k: tuple(v) for k, v in itertools.groupby(query.all(), lambda d: d.cell.name)}


def mask_has_measurements(mask):
    """Given a mask, returns whether or not there are measurements associated"""
    query = models.Measurement.query
    query = query.join(
        models.device_device_group_association,
        models.Measurement.device_id == models.device_device_group_association.c.device_id,
    )
    query = query.join(
        models.DeviceGroup,
        models.device_device_group_association.c.device_group_id == models.DeviceGroup.id,
    )
    query = query.filter(models.DeviceGroup.mask_id == mask.id)
    measurements = [measurements.id for measurements in query.all()]
    return True if len(measurements) > 0 else False


def analyze_manifest(mask_id, user_id, job_id=None):
    """Analyze device manifest as a CSV file (only if no measurements exist)"""
    mask = models.Mask.query.get(mask_id)

    jobs.set_progress(10, "Loading manifest", job_id)
    manifest_rows = manifest.load_rows(mask)
    top_cell = manifest.get_or_create_top_cell(mask)

    jobs.set_progress(20, "Getting relevant cell maps", job_id)
    device_group_cell_map = manifest.get_device_group_cell_map(mask)
    measured_cell_map = manifest.get_measured_cell_map(mask)

    jobs.set_progress(30, "Validating manifest contains all measured cells", job_id)
    manifest.validate_measurement_cells_in_manifest(measured_cell_map, manifest_rows)

    jobs.set_progress(40, "Updating cells/devices with device groups", job_id)
    cached_cell_analysis_meta = manifest.delete_non_measured_device_group_cells(device_group_cell_map, measured_cell_map, mask_id, top_cell)
    cell_map = get_cell_map(mask)
    manifest.update_existing_cells(mask, manifest_rows, cell_map)

    jobs.set_progress(50, "Creating new cells", job_id)
    manifest.create_new_cells(mask, manifest_rows, cell_map)

    jobs.set_progress(60, "Creating new devices and updating existing ones", job_id)
    cell_map = get_cell_map(mask)
    device_map = get_device_map(mask)
    manifest.update_existing_devices(mask, manifest_rows, device_map)
    manifest.create_new_devices(mask, manifest_rows, device_map, cell_map)

    jobs.set_progress(70, "Updating device groups", job_id)
    device_map = get_device_map(mask)
    manifest.create_device_groups(mask, manifest_rows)
    manifest.update_device_groups(mask, manifest_rows, device_map)
    manifest.delete_empty_device_groups(mask, manifest_rows)

    jobs.set_progress(75, "Updating cell references", job_id)
    cell_map = get_cell_map(mask)
    delete_existing_cell_references(mask)
    manifest.create_cell_references(mask, manifest_rows, cell_map, top_cell)

    jobs.set_progress(80, "Reapplying cell metadata", job_id)
    manifest.apply_cell_meta(mask, cell_map, cached_cell_analysis_meta)

    jobs.set_progress(85, "Setting manifest flag", job_id)
    manifest.set_flag(mask)
    counting.delete_cached(models.Mask, mask.id, None)

    jobs.set_progress(90, "Creating Standard Tests", job_id)
    manifest.standard_tests_from_manifest(mask, manifest_rows, user_id)

    jobs.set_progress(95, "Documenting Manifest History", job_id)
    manifest.attach_history(mask, manifest_rows, user_id, MaskAttachments.MANIFEST)

    jobs.set_progress(100, "Done", job_id)


def evaluate_analysis_config(mask_id, user_id, job_id=None):
    """Analyze device manifest as a CSV file (only if no measurements exist)"""
    mask = models.Mask.query.get(mask_id)

    jobs.set_progress(10, "Loading manifest", job_id)
    analysis_rows = manifest.load_analysis_rows(mask)

    jobs.set_progress(20, "Getting relevant cell maps", job_id)
    cell_map = get_cell_map(mask)

    jobs.set_progress(50, "Setting cell metadata with analysis", job_id)
    manifest.update_analysis_configuration(mask, analysis_rows, cell_map)

    jobs.set_progress(95, "Documenting Analysis Config History", job_id)
    manifest.attach_history(mask, analysis_rows, user_id, MaskAttachments.ANALYSIS_CONFIG)

    jobs.set_progress(100, "Done", job_id)
