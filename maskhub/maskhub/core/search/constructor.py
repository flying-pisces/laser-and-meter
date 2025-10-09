"""
Code for constructing queries for search.
Starts from a string which has been parsed by the CFG defined in grammar.py
Figures out things like matching on name/id by default, filtering on JSONB etc.
To see some examples of what this code is doing, take a look at grammar.py

TODO: Normalize arg ordering: filt -> model -> other stuff
"""

from flask import current_app
import sqlalchemy
from sqlalchemy.orm import raiseload
from maskhub.core.search import grammar
from maskhub import models
from datetime import datetime, timedelta
import operator
from sqlalchemy import String


AUTO_FIELD = {int: "id", str: "name", datetime: "timestamp"}
IGNORE_ARGS = {
    "search",
}
OPERATORS = {
    "=": operator.eq,
    "<": operator.lt,
    ">": operator.gt,
    "!=": operator.ne,
    ">=": operator.ge,
    "<=": operator.le,
}


class QueryError(Exception):
    pass


def parse_search_query(search_string):
    """Gets the parsed search query"""
    return grammar.parse(search_string)


def get_condition(filt, model, default_filters):
    """Constructs a condition for a particular model and search term"""
    field = get_target_field(filt, model, default_filters)
    operator = OPERATORS.get(filt.operator)
    value = normalize_value(filt.value, field)
    condition = operator(field, value) if operator else auto_operator(value, field)
    return sqlalchemy.not_(condition) if filt.negated else condition


def get_target_field(filt, model, default_filters, include_json=True):
    """Figures out which field a path is targetting"""
    if filt.path is None:
        return default_filters.get(type(filt.value)) or auto_field(filt, model)

    column = get_target_column(filt, model)
    return apply_json_keys(filt, column) if include_json else column


def normalize_value(value, field=None):
    if field is not None and not isinstance(field, property) and isinstance(field.type, String):
        return str(value)

    return value.strftime("%Y-%m-%d") if isinstance(value, datetime) else value


def get_target_model(filt, model):
    """Figures out which model a path is targetting"""
    return (models.lookup(filt.path[0][0]) or model) if filt.path else model


def get_model_attribute(model, attribute):
    """Just getattr wrapped with error handling"""
    if not hasattr(model, attribute):
        raise QueryError(f"{model.model_name.title()} doesn't have property '{attribute}'")
    return getattr(model, attribute)


def apply_json_keys(filt, target_column):
    """Applies any JSON keys, e.g. measurement.meta["foo"]=bar"""
    if not filt.path[1]:
        return target_column
    if not current_app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
        raise QueryError("Filtering on JSON fields is only supported on PostgreSQL")

    if target_column.type.__class__.__name__ not in {"JSON", "JSONB"}:
        raise QueryError(f"{target_column} is not a JSON/JSONB field")

    target_field = target_column[tuple(filt.path[1])].astext
    if isinstance(filt.value, bool):
        return target_field.cast(models.db.Boolean)
    elif isinstance(filt.value, int):
        return target_field.cast(models.db.Integer)
    elif isinstance(filt.value, float):
        return target_field.cast(models.db.Float)
    return target_field


def get_target_column(filt, model):
    """Figures out which column a path is targetting"""
    # The path can contain up to two terms (foo=value or foo.bar=value)
    left = filt.path[0][0]
    right = filt.path[0][1] if len(filt.path[0]) == 2 else None
    left_model = models.lookup(left)
    right_model = models.lookup(right) if right else None

    if left and not right and left_model:  # model = x
        return auto_field(filt, left_model)
    elif left and not right and not left_model:  # column = x
        return get_model_attribute(model, left)
    elif left and right and left_model and not right_model:  # model.column = x
        return get_model_attribute(left_model, right)
    elif left and right and left_model and right_model:  # model.relation = x
        get_model_attribute(left_model, right)  # Test correctness
        return auto_field(filt, right_model)
    else:
        raise QueryError("Could not interpret query")


def auto_field(filt, target_model):
    """Automatically picks the right field to target, based on value type"""
    return get_model_attribute(target_model, AUTO_FIELD.get(type(filt.value), "name"))


def auto_operator(value, target_field):
    if isinstance(value, str) and not isinstance(target_field, property):  # Look for substring, case-insensitive
        return target_field.ilike(f"%{value}%")
    elif isinstance(value, datetime):  # Same day
        low = target_field >= value.strftime("%Y-%m-%d")
        high = target_field <= (value + timedelta(days=1)).strftime("%Y-%m-%d")
        return sqlalchemy.and_(low, high)
    elif isinstance(value, float):  # Within 1% error
        low = target_field >= value * 0.99
        high = target_field <= value * 1.01
        return sqlalchemy.and_(low, high)
    return target_field == value


def get_raw_sql(query):
    """Get the raw SQL - useful for debugging"""
    query = query.options(raiseload("*"))
    return query.statement.compile(
        dialect=sqlalchemy.dialects.postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    )


def parse_url_value(value):
    """Intelligently Parse a URL encoded value"""
    filters, order_by = grammar.parse(value)  # TODO: this is massive overkill
    return normalize_value(filters[0].value)
