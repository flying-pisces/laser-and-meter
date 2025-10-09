import numpy as np


class AffineTransform(object):
    """Defines a simple affine transform"""

    def __init__(self, matrix=[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]):
        self.matrix = matrix

    def translate(self, tx, ty):
        """Translate"""
        xx, yx, xy, yy, x0, y0 = self.matrix
        ntx = xx * tx + xy * ty
        nty = yx * tx + yy * ty
        self.matrix = [xx, yx, xy, yy, x0 + ntx, y0 + nty]
        return self

    def rotate(self, angle):
        """
        Rotate (radians)
        [[xx, yx], = [[c, s], dot [[xx, yx],
        [xy, yy]]     [-s, c]]     [xy, yy]
        """
        xx, yx, xy, yy, x0, y0 = self.matrix
        c = np.cos(angle)
        s = np.sin(angle)
        self.matrix = [
            c * xx + s * xy,
            c * yx + s * yy,
            -s * xx + c * xy,
            -s * yx + c * yy,
            x0,
            y0,
        ]
        return self

    def scale(self, sx, sy):
        """Scale"""
        xx, yx, xy, yy, x0, y0 = self.matrix
        self.matrix = [xx * sx, yx * sx, xy * sy, yy * sy, x0, y0]
        return self

    def transform_point(self, x, y):
        """Transform a point"""
        xx, yx, xy, yy, x0, y0 = self.matrix
        x_new = xx * x + xy * y + x0
        y_new = yx * x + yy * y + y0
        return x_new, y_new

    def transform_bounding_box(self, bbox):
        """Transforms a bounding box"""
        a = self.transform_point(*bbox[0])
        b = self.transform_point(*bbox[1])
        return [[min(a[0], b[0]), min(a[1], b[1])], [max(a[0], b[0]), max(a[1], b[1])]]

    def __repr__(self):
        """Represent as string"""
        m = np.round(self.matrix, 2)
        return f"AffineTransform({m})"

    def __mul__(self, other):
        """Matrix muiltiplication"""
        xx, yx, xy, yy, x0, y0 = self.matrix
        a = np.array([[xx, xy, x0], [yx, yy, y0], [0, 0, 1]])
        xx, yx, xy, yy, x0, y0 = other.matrix
        b = np.array([[xx, xy, x0], [yx, yy, y0], [0, 0, 0]])  # NB : this is a zero!
        c = np.dot(b, a)
        c = [c[0, 0], c[1, 0], c[0, 1], c[1, 1], c[0, 2], c[1, 2]]
        return AffineTransform(c)

    def __iter__(self):
        """Allow iteration"""
        return self.matrix.__iter__()


def bounding_box_contains(bbox, x, y):
    """Check if a bounding box contains a point"""
    if x < bbox[0][0]:
        return False
    if x > bbox[1][0]:
        return False
    if y < bbox[0][1]:
        return False
    if y > bbox[1][1]:
        return False
    return True
