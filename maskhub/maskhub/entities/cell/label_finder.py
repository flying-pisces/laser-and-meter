from maskhub import models
from sqlalchemy import literal
from collections import defaultdict
from maskhub.entities.cell.affine import AffineTransform
import numpy as np

DEGREE = np.pi * 2 / 360.0
DEFAULTS = dict(cell=[models.Cell.id, models.Cell.name])


class LabelFinder(object):
    """Object to find labels"""

    def __init__(self, device_id, max_recursion_depth=5, max_recursion_count=1000):
        self.max_recursion_depth = max_recursion_depth
        self.max_recursion_count = max_recursion_count
        self.device = models.Device.query.get(device_id)
        self.build_lookup_tables()

    def find_labels(self):
        """Finds the labels"""
        if self.device.transform_global is None:
            return []
        device_transform = AffineTransform(self.device.transform_global)
        return self.find_labels_recursive(self.device.cell_id, device_transform)

    def find_labels_recursive(self, cell_id, transform, depth=0):
        """Recursively find labels"""
        for label in self.labels[cell_id]:
            yield label, transform

        for reference in self.references[cell_id]:
            new_transform = AffineTransform()
            new_transform.translate(reference.x, reference.y)
            if reference.rotation:
                new_transform.rotate(reference.rotation * DEGREE)
            if reference.x_reflection:
                new_transform.scale(1, -1)

            new_transform = new_transform * transform
            children = self.find_labels_recursive(
                reference.cell_id, new_transform, depth + 1
            )
            for child in children:
                yield child

    def build_lookup_tables(self):
        """Build the lookup tables"""
        references = self.get_references_recursive()

        self.labels = defaultdict(list)
        cell_ids = set(r.parent_id for r in references)
        cell_ids |= set(r.cell_id for r in references)
        for label in self.get_labels(cell_ids):
            self.labels[label.cell_id].append(label)

        self.references = defaultdict(list)
        for row in self.get_references_recursive():
            self.references[row.parent_id].append(row)

    def get_references_recursive(self):
        """Do the SQL query to find references"""
        # Make the top-level query
        level = literal(0).label("level")
        cte1 = models.db.session.query(models.CellReference, level)
        cond = models.CellReference.parent_id == self.device.cell_id
        cte1 = cte1.filter(cond)
        cte1 = cte1.cte(name="children", recursive=True)

        # Make the recursive query
        level = (cte1.c.level + 1).label("level")
        cte2 = models.db.session.query(models.CellReference, level)
        cte2 = cte2.filter(models.CellReference.parent_id == cte1.c.cell_id)
        cte2 = cte2.filter(level <= self.max_recursion_depth)
        cte2 = cte2.distinct()

        # Make the actual query
        query = models.db.session.query(cte1.union_all(cte2))
        query = query.distinct()
        query = query.limit(self.max_recursion_count)
        return query.all()

    def get_labels(self, cell_ids):
        """Do the SQL query to find labels"""
        query = models.Label.query
        query = query.filter(models.Label.cell_id.in_(cell_ids))
        return query.all()


if __name__ == "__main__":
    from maskhub import create_app

    with create_app().app_context():
        import time

        t = time.time()
        finder = LabelFinder(2)
        for label, transform in finder.find_labels():
            print(label.text, transform.transform_point(label.x, label.y))
        print(time.time() - t)
