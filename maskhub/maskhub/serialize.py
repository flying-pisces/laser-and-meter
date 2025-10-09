"""
Code for serializing SQLAlchemy models to JSON
"""

from maskhub import joins
from sqlalchemy.orm import joinedload, selectinload
from datetime import datetime

IGNORE = {"jwt", "screenshot", "gds", "polygons"}


def serialize_value(value):
    """Serialize a value"""
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def serialize_model(obj, depth=0):
    """Serializes a SQLalchemy object"""
    data = {}
    for column in obj.model.__table__.columns:
        if not column.foreign_keys and column.key not in IGNORE:
            value = getattr(obj, column.key)
            data[column.key] = serialize_value(value)

    for relationships in joins.GRAPH[obj.model].values():
        for relationship in list(relationships):
            if relationship.direction.name == "MANYTOONE":
                value = getattr(obj, relationship.key)
                data[relationship.key] = (
                    serialize_model(value, depth + 1) if value else None
                )
            if (
                relationship.direction.name in ["ONETOMANY", "MANYTOMANY"]
                and depth == 0
            ):
                value = [x.id for x in getattr(obj, relationship.key)]
                data[relationship.key] = serialize_value(value)
    return data


def configure_loading(query, model):
    """Configure efficient loading on a query"""
    for relationships in joins.GRAPH[model].values():
        for relationship in relationships:
            if relationship.direction.name in ["ONETOMANY", "MANYTOMANY"]:
                opt = selectinload(relationship.key).load_only("id").lazyload("*")
                query = query.options(opt)

    return undefer_everything(query, model)


def undefer_everything(query, model, keys=[]):
    """Undefers things like obj.meta on parents"""
    for relationships in joins.GRAPH[model].values():
        for relationship in relationships:
            if (
                relationship.direction.name == "MANYTOONE"
                and relationship.lazy != "dynamic"
            ):
                # print(f"Undeferring {model}, {relationship}, {keys}")
                newkeys = keys + [relationship.key]
                query = query.options(joinedload(".".join(newkeys)).undefer("*"))
                query = undefer_everything(query, relationship.entity.class_, newkeys)
    return query
