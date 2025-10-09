import json
import simplejson
import pandas as pd
from marshmallow import post_dump


class SkipNullMixin:
    """Mixin to add skip null post_dump"""

    @post_dump
    def remove_skip_values(self, data, many):
        return {key: value for key, value in data.items() if value is not None}


class NaNEncoder(simplejson.JSONEncoder):
    def default(self, obj):
        if pd.isna(obj):
            return None
        return super().default(obj)


def json_string(value):
    """Allows parsing JSON as input"""
    return json.loads(value)


def json_string_no_nan(value):
    """Allows parsing JSON as input while removing NaN"""
    return json.loads(simplejson.dumps(json.loads(value), ignore_nan=True, cls=NaNEncoder))
