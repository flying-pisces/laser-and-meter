"""
Wrangle JSON metadata
"""

from collections import defaultdict
from collections.abc import Iterable
import numpy as np
from sqlalchemy import literal
from maskhub import models
from maskhub.entities.cell import affine, label_finder

DEGREE = np.pi * 2 / 360.0
CELL_MAX_RECURSION_DEPTH = 3
CELL_MAX_RECURSION_COUNT = 1000


def init_app(app):
    """Initialize the app"""
    keys = KeyTable(redis=app.redis)
    metadata = MetadataHandler(app, keys)
    app.keys = keys
    app.metadata = metadata
    app.add_template_global(app.metadata, "metadata")


class MetadataHandler(object):
    """Handles metadata"""

    def __init__(self, app, keys):
        self.app = app
        self.keys = keys

    def cells_recursive(self, cell, columns=None, max_recursion_depth=None):
        """Get all children of a cell, recursively"""
        if max_recursion_depth is None:
            max_recursion_depth = CELL_MAX_RECURSION_DEPTH

        column_names = columns if columns else models.Cell.__table__.c.keys()
        selected_cols = [models.Cell.__table__.c[c] for c in column_names]

        # Make the top-level query
        cte1 = models.db.session.query(*selected_cols, literal(0).label("level"))
        cte1 = cte1.filter(models.Cell.id == cell.id)
        cte1 = cte1.cte(name="children", recursive=True)

        # Make the recursive query
        level = (cte1.c.level + 1).label("level")
        cte2 = models.db.session.query(*selected_cols, level)
        cond = models.Cell.id == models.CellReference.cell_id
        cte2 = cte2.join(models.CellReference, cond)
        cte2 = cte2.filter(models.CellReference.parent_id == cte1.c.id)
        cte2 = cte2.filter(level <= max_recursion_depth)

        # Fetch the cells
        query = models.db.session.query(cte1.union_all(cte2))
        query = query.limit(CELL_MAX_RECURSION_COUNT)

        # Make them unique in Python, this is a hack
        seen = set()
        for cell in query.all():
            if cell.id not in seen:
                yield cell
            seen.add(cell.id)

    def flat_metadata(self, cell, visible=True):
        """Recursively assemble flat JSON from a cell"""
        output = defaultdict(set)
        cols = ["id", "name", "meta", "klass"]
        for child in self.cells_recursive(cell, cols):
            if child.meta:
                for key, value in child.meta.items():
                    newkey = f"{child.klass}.{key}" if child.klass else key
                    if isinstance(value, str):
                        output[newkey].add(value)
                    elif isinstance(value, Iterable):
                        for v in value:
                            output[newkey].add(v.__str__())
                    else:
                        output[newkey].add(value)

        # Filter for visibility
        visible_keys = self.keys.get_visible_keys(output.keys(), visible=visible)
        output = {key: value for key, value in output.items() if key in visible_keys}
        return output

    def flat_io(self, device, max_recursion_depth=None):
        """Recursively find all child devices and dig up the I/O"""
        finder = label_finder.LabelFinder(device.id)
        label_cols = "id", "text", "x", "y", "meta", "type", "is_input"
        for label, transform in finder.find_labels():
            modlabel = {c: getattr(label, c) for c in label_cols}
            point = transform.transform_point(label.x, label.y)
            modlabel["x"], modlabel["y"] = point
            yield modlabel

    def find_bounding_box(self, target, x, y, cell, transform=None, depth=0):
        """Find a bounding box for a specific device of a cell
        given only X and Y coordinates that should be within the bbox"""
        print(f"Finding bbox for {target.name}, x={x}, y={y}, depth={depth}")
        print(f"  cell={cell.name}, transform={transform.matrix}")

        if cell.name == target.name:
            return cell, transform

        for ref in cell.children:
            new_transform = affine.AffineTransform(transform.matrix)
            new_transform = new_transform.translate(ref.x, ref.y)
            new_transform = new_transform.rotate(ref.rotation * DEGREE)
            if ref.x_reflection:
                new_transform = new_transform.scale(-1, 1)
            bbox = new_transform.transform_bounding_box(ref.cell.bbox)
            if affine.bounding_box_contains(bbox, x, y):
                match = self.find_bounding_box(
                    target, x, y, ref.cell, new_transform, depth + 1
                )
                if match:
                    return match
        return None


class KeyTable(object):
    """A table of keys that is backed by Postgres but fronted by Redis"""

    def __init__(self, redis):
        self.redis = redis

    def get(self, name):
        """Load a key"""
        visible = self.redis.get(f"maskhub:key:{name}:visible")
        doc = self.redis.get(f"maskhub:key:{name}:doc")
        return dict(name=name, visible=visible, doc=doc)

    def get_visible(self, name):
        """Load a key"""
        return self.redis.get(f"maskhub:key:{name}:visible")

    def get_doc(self, name):
        """Load a key"""
        return self.redis.get(f"maskhub:key:{name}:doc")

    def get_visible_keys(self, names, visible=True):
        """Get visibilities for many keys"""
        keys = [f"maskhub:key:{name}:visible" for name in names]
        visibilities = self.redis.mget(keys)
        visibilities = [v in (b"true", None) for v in visibilities]
        return {name for name, viz in zip(names, visibilities) if viz == visible}

    def set(self, name, visible=True, doc=None):
        """Set a key"""
        self.redis.set(f"maskhub:key:{name}:visible", str(visible).lower())
        if doc:
            self.redis.set(f"maskhub:key:{name}:doc", doc)
