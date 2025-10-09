from marshmallow import Schema, fields


class Device(Schema):
    """Marshmallow schema to represent an device"""

    id = fields.Int()
    cell_id = fields.Int()
    x = fields.Float()
    y = fields.Float()
    transform_relative = fields.Method("get_transform_relative")
    transform_global = fields.Method("get_transform_global")
    bbox = fields.Method("get_bbox")
    cell_name = fields.Method("get_cell_name")
    cell_description = fields.Method("get_cell_description")
    device_groups = fields.Method("get_device_groups")

    @staticmethod
    def get_cell_name(obj):
        return obj.cell.name if obj.cell else "unnamed"

    @staticmethod
    def get_cell_description(obj):
        return obj.cell.description if obj.cell else ""

    @staticmethod
    def get_device_groups(obj):
        return [x.name for x in obj.device_groups]

    @staticmethod
    def get_transform_relative(obj):
        return obj.transform_relative

    @staticmethod
    def get_transform_global(obj):
        return obj.transform_global

    @staticmethod
    def get_bbox(obj):
        return obj.bbox
