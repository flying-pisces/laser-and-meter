"""
Methods for rendering minimaps to SVG
"""

import cairo
import io
from flask import send_file

# from maskhub.cache import cache
from maskhub import models
from maskhub.entities.testsite.utils import get_testsite_for_wafer, wafermap_to_coordinates
from math import pi
from sqlalchemy.orm import joinedload
from flask import current_app


def render_device_minimap(device_ids, size, gutter=5):
    """Renders a nice device minimap"""
    query = models.Device.query
    query = query.filter(models.Device.id.in_(device_ids))
    query = query.enable_eagerloads(False)
    devices = query.all()

    # Figure out die dimensions
    real_bounding_box = False
    bb = None
    if len(set(device.cell.mask.id for device in devices)) == 1:
        device = devices[0]
        if (
            device.cell.mask
            and device.cell.mask.bbox
            and len(device.cell.mask.bbox) == 2
        ):
            # Yeah we found a real bounding box
            real_bounding_box = True
            bb = device.cell.mask.bbox

            # Sanitize bbox
            bb = [
                [min(bb[0][0], bb[1][0]), min(bb[0][1], bb[1][1])],
                [max(bb[0][0], bb[1][0]), max(bb[0][1], bb[1][1])],
            ]

    # Often we don't know dimensions, in this case, draw something else
    if bb is None:
        xmax = max([d.x for d in devices if d.x is not None] + [0])
        xmin = min([d.x for d in devices if d.x is not None] + [0])
        ymax = max([d.y for d in devices if d.y is not None] + [0])
        ymin = min([d.y for d in devices if d.y is not None] + [0])
        bb = [[xmin, ymin], [xmax, ymax]]
        current_app.logger.info(bb)

    # Try to infer die dimensions from the mask
    die_width = bb[1][0] - bb[0][0]
    die_height = bb[1][1] - bb[0][1]
    long_edge = max(die_width, die_height)

    # Add a buffer if we're guessing die size
    if not real_bounding_box:
        buf = 500 if long_edge == 0 else long_edge / 10
        bb = [[bb[0][0] - buf, bb[0][1] - buf], [bb[1][0] + buf, bb[1][1] + buf]]
        die_width += buf * 2
        die_height += buf * 2
        long_edge += buf * 2

    # Set up a canvas
    output = io.BytesIO()
    surface = cairo.SVGSurface(output, size, size)
    ctx = cairo.Context(surface)

    # Draw an invisible rectangle around the canvas
    ctx.set_source_rgb(1, 1, 1)
    ctx.set_line_width(1)
    ctx.rectangle(0, 0, size, size)
    ctx.stroke()

    # Scale to fit
    scale = (size - gutter * 2) / long_edge
    ctx.set_line_width(1 / scale)

    # Move coordinates
    ctx.translate(gutter, gutter)
    ctx.scale(scale, -scale)
    ctx.translate(-bb[0][0], -bb[0][1])
    ctx.translate(0, -die_height)

    # Center
    ctx.translate(-(die_width - long_edge) / 2, (die_height - long_edge) / 2)

    # Draw a rectangle to represent the die
    ctx.rectangle(bb[0][0], bb[0][1], die_width, die_height)
    ctx.set_source_rgb(0.95, 0.95, 0.95)
    ctx.fill()
    ctx.rectangle(bb[0][0], bb[0][1], die_width, die_height)
    ctx.set_source_rgb(0.5, 0.5, 0.5)
    if not real_bounding_box:
        ctx.set_dash([long_edge / 20, long_edge / 100])
    ctx.stroke()
    ctx.set_dash([])

    # Draw the origin
    ctx.set_source_rgb(255, 0, 0)
    radius = long_edge / 40
    ctx.arc(0, 0, radius, 0, 2 * pi)
    ctx.stroke()

    ctx.move_to(0, -radius * 2)
    ctx.line_to(0, radius * 2)
    ctx.stroke()
    ctx.move_to(-radius * 2, 0)
    ctx.line_to(radius * 2, 0)
    ctx.stroke()

    # Mark the device
    for device in devices:
        ctx.save()
        ctx.translate(device.x if device.x else 0, device.y if device.y else 0)
        ctx.set_source_rgb(0, 0, 0)
        radius = long_edge / 20 if len(devices) < 10 else long_edge / 40
        ctx.arc(0, 0, radius / 2, 0, pi * 2)
        ctx.fill()
        ctx.restore()

    # Finish and send
    surface.finish()
    output.seek(0)
    return send_file(output, mimetype="image/svg+xml")


def render_wafer_map(
    wafer=None,
    width=400,
    gutter=10,
    selected_dies=[],
    die_coordinates=[],
    testsite=None,
    testsite_color=(0.9, 0.9, 0.9),
):
    """Renders a minimap of a die in a wafer"""
    # Try to get the testsite - awful!
    testsite = testsite or (get_testsite_for_wafer(wafer) if wafer else None)
    testsite_coordinates = wafermap_to_coordinates(testsite) if testsite else []

    # Figure out canvas size, create a canvas, move to the middle
    canvas_width = gutter * 2 + width
    canvas_height = gutter * 2 + width
    output = io.BytesIO()
    surface = cairo.SVGSurface(output, canvas_width, canvas_height)
    ctx = cairo.Context(surface)
    ctx.translate(gutter, gutter)
    ctx.translate(width / 2, width / 2)

    # Draw a circle of width=width, and a notch
    ctx.set_source_rgb(0.95, 0.95, 0.95)
    ctx.arc(0, 0, width / 2, pi / 2 + 0.1, pi * 2.5 - 0.1)
    ctx.fill()
    ctx.set_line_width(1)
    ctx.set_source_rgb(0.5, 0.5, 0.5)
    ctx.arc(0, 0, width / 2, pi / 2 + 0.1, pi * 2.5 - 0.1)
    ctx.stroke()
    ctx.arc(0, width / 2, width / 20, pi, 0)
    ctx.stroke()

    # Get into die frame
    scale = width / 15
    aspect_ratio = 1.2
    ctx.scale(scale, -scale * aspect_ratio)
    # ctx.translate(-0.5, 0.5)
    ctx.set_line_width(1 / scale)

    # Offset a bit
    if testsite:
        xoff = max(x for x, y in testsite_coordinates) / len(testsite_coordinates)
        yoff = sum(y for x, y in testsite_coordinates) / len(testsite_coordinates)
        ctx.translate(-xoff, -yoff)

    # Draw the testsite
    for x, y in testsite_coordinates:
        ctx.set_source_rgb(*testsite_color)
        ctx.rectangle(x - 0.4, y - 0.4, 0.8, 0.8)
        ctx.fill()

    # Draw all the dies
    if wafer:
        for die in list(wafer.dies):
            if die.x is None or die.y is None:
                continue
            ctx.set_source_rgb(0, 0, 0)
            ctx.rectangle(die.x - 0.4, die.y - 0.4, 0.8, 0.8)
            if die.id in selected_dies:
                ctx.set_source_rgb(0, 0, 0)
                ctx.fill()
            else:
                ctx.set_source_rgb(0.5, 0.5, 0.5)
                ctx.stroke()

    # Draw any die_coordinates
    for x, y in die_coordinates:
        ctx.set_source_rgb(0.0, 0.0, 0.0)
        ctx.rectangle(x - 0.4, y - 0.4, 0.8, 0.8)
        ctx.fill()
        ctx.rectangle(x - 0.4, y - 0.4, 0.8, 0.8)
        ctx.stroke()

    # Finish and send
    surface.finish()
    output.seek(0)
    return send_file(output, mimetype="image/svg+xml")


def render_die_minimap(die_id, width=400, gutter=10):
    """Renders a minimap of a die in a wafer"""
    die = models.Die.query.options(joinedload(models.Die.wafer)).get(die_id)
    return render_wafer_map(die.wafer, width, gutter, selected_dies=[die.id])


def render_wafer_minimap(
    wafer_id=None, width=400, gutter=10, selected_dies=[], die_coordinates=[]
):
    """Renders a minimap of a wafer"""
    wafer = models.Wafer.query.get(wafer_id) if wafer_id else None
    return render_wafer_map(
        wafer, width, gutter, selected_dies, die_coordinates=die_coordinates
    )
