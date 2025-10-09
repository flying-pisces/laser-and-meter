import cairo
import webcolors
import math
from maskhub.entities.cell.gdspsi import CellArray, CellReference, Polygon, PolygonSet
import os

"""
Tools for drawing GDS files with Cairo graphics
"""

DEGREE = math.pi * 2 / 360.0


def hex_to_cairo(s):
    """Convert hex to cairo"""
    r, g, b = webcolors.hex_to_rgb(s)
    return r / 255.0, g / 255.0, b / 255.0


def closed_polygon(context, polygon):
    """Draw a closed polygon to a context"""
    context.move_to(polygon[0][0], polygon[0][1])
    for point in polygon:
        context.line_to(point[0], point[1])
    context.line_to(polygon[0][0], polygon[0][1])


def filled_polygon(context, tech, layer, datatype, polygon):
    key = "{}/{}".format(layer, datatype)
    layer_properties = tech.get(key, {})
    color_code = layer_properties.get("frame-color", "#000000")
    r, g, b = hex_to_cairo(color_code)
    context.set_source_rgb(r, g, b)
    closed_polygon(context, polygon)
    context.stroke()
    # context.set_source_rgba(r, g, b, .05)
    # closed_polygon(context, polygon)
    # context.fill()


class RenderedGdsLibrary(object):
    """
    A utility to render each cell in a GDS library, recursively
    """

    def __init__(
        self,
        library,
        size=2000,
        scale=None,
        antialias=True,
        callback=None,
        tech=None,
        ioports=[],
        gutter=0,
    ):
        """
        Constructs a rendered GDS library
        """
        self.images = {}
        self.library = library
        self.topcell = self.library.top_cell()
        self.antialias = antialias
        self.ioports = ioports
        self.gutter = gutter
        self.compute_scale(scale, size)
        self.render_cells(callback=callback, tech=tech)

    def compute_scale(self, scale, size):
        """Computes the right scaling factor"""
        if scale:
            self.scale = scale
            return

        # Compute the right size based on max dimension
        bbox = self.topcell.get_bounding_box()
        width = float((bbox[1][0] - bbox[0][0]))
        height = float((bbox[1][1] - bbox[0][1]))
        max_dimension = max(width, height)
        self.scale = size / max_dimension

    def render_cells(self, callback=None, tech=None):
        """Renders each cell"""
        count = len(self.library.cell_dict)

        # Set the progress callback if it is missing
        if callback is None:
            callback = print

        for index, cell in enumerate(self.library.iter_cells_bottom_up()):
            surface = self.render_cell(cell, tech)
            if surface:
                self.images[cell.name] = surface
                callback(100 * index / count)

        callback(100)

    def top_cell_image(self):
        """Shortcut to get the image of the top cell"""
        return self.images[self.library.top_cell().name]

    def write_png(self, filename=None, cell_name=None):
        """Write the image to PNG"""
        if cell_name is None:
            cell_name = self.library.top_cell().name

        if filename is None:
            filename = os.path.join("img", cell_name)

        # Save to disk
        with open(filename, "wb") as f:
            self.images[cell_name].write_to_png(f)

    def configure_context(self, context, element):
        """Gets into the reference frame of an element"""
        # Get bounding box
        bbox = element.ref_cell.get_bounding_box()

        # Placement within parent
        context.translate(element.origin[0], element.origin[1])

        # Rotation
        if element.rotation:
            context.rotate(element.rotation * DEGREE)

        # Mirroring
        if element.x_reflection:
            context.scale(1, -1)

        # Compensation for bounding box
        context.translate(bbox[0, 0], bbox[0, 1])

        # Scaling
        context.scale(1 / self.scale, 1 / self.scale)

    def render_cell(self, cell, tech):
        """Actually renders a GDS cell using Cairo"""
        # Compute scale and bounding box
        bbox = cell.get_bounding_box()

        gutter = self.gutter

        width = int((bbox[1][0] - bbox[0][0]) * self.scale) + gutter * 2
        height = int((bbox[1][1] - bbox[0][1]) * self.scale) + gutter * 2

        # Build the surface
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        if not self.antialias:
            context.set_antialias(cairo.ANTIALIAS_NONE)

        # Compensate for gutter
        context.translate(gutter, gutter)

        # Get into the relative frame of the cell
        context.scale(self.scale, self.scale)
        context.translate(-bbox[0][0], -bbox[0][1])

        # Prepare to draw lines
        context.set_line_width(1.5 / self.scale)
        context.set_line_cap(cairo.LINE_CAP_BUTT)

        # Iterate over the children
        for element in cell.elements:
            if isinstance(element, Polygon):
                for layer, datatype, polygon in zip(
                    element.layers, element.datatypes, element.polygons
                ):
                    filled_polygon(context, tech, layer, datatype, polygon)

            elif isinstance(element, PolygonSet):
                for layer, datatype, polygon in zip(
                    element.layers, element.datatypes, element.polygons
                ):
                    filled_polygon(context, tech, layer, datatype, polygon)

            elif isinstance(element, CellReference):
                # Get into the reference frame
                context.save()
                self.configure_context(context, element)

                # Render the cached image
                source = self.images[element.ref_cell.name]
                context.translate(-gutter, -gutter)
                context.set_source_surface(source)
                context.paint()
                context.restore()

            elif isinstance(element, CellArray):
                # Get into the reference frame
                context.save()
                self.configure_context(context, element)

                # Render the cached image multiple times
                source = self.images[element.ref_cell.name]
                context.set_source_surface(source)
                for column in range(element.columns):
                    for row in range(element.rows):
                        context.save()
                        # TODO: not totally sure why we need self.scale here
                        context.translate(
                            column * element.spacing[0] * self.scale,
                            row * element.spacing[1] * self.scale,
                        )
                        context.set_source_surface(source)
                        context.paint()
                        context.restore()

                # Get back into the parent frame
                context.restore()
        return surface


class FinishingTouches(object):
    """
    Used to apply the finishing touches to a rendered PCell
    Padding, overlays etc
    """

    def __init__(self, lib):
        """Constructor"""
        self.library = lib
        self.image = self.library.top_cell_image()

    def invert(self):
        """Mirrors on Y-axis to correct Cairo coordinate system"""
        width = int(self.image.get_width())
        height = int(self.image.get_height())
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        context.translate(0, height)
        context.scale(1, -1)
        context.set_source_surface(self.image)
        context.paint()
        self.image = surface

    def add_padding(self, padding):
        """Gets a picture of myself but with padding and transparency"""
        width = int(self.image.get_width() + padding * 2)
        height = int(self.image.get_height() + padding * 2)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        context.translate(padding, padding)
        context.set_source_surface(self.image)
        context.paint()
        self.image = surface

    def fill_background(self):
        """Fills the background"""
        width = int(self.image.get_width())
        height = int(self.image.get_height())
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        context = cairo.Context(surface)
        context.set_source_rgba(1, 1, 1, 1)  # White
        context.rectangle(0, 0, width, height)
        context.fill()
        context.set_source_surface(self.image)
        context.paint()
        self.image = surface

    def write_png(self, filename=None):
        """Write the image to PNG"""
        with open(filename, "wb") as f:
            self.image.write_to_png(f)
