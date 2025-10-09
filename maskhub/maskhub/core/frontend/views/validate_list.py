import collections
from flask import request
from pydoc import locate


def init(bp):
    bp.add_url_rule(
        "/validate_list",
        endpoint="validate_list",
        view_func=validate_list_endpoint,
        methods=["POST"],
    )


def validate_list_endpoint():
    """Validates that field can be tranformed into list of objects with type `astype`"""
    field_name = request.args.get("field")
    serialized_list = request.form.get(field_name)
    astype = request.args.get("astype", str)
    unique = request.args.get("unique", False)

    return validate_list(serialized_list, astype, unique)


def validate_list(serialized_list, astype, must_be_unique=False):
    if serialized_list is None:
        return ""

    try:
        cast_type = locate(astype)
        new_list = [
            cast_type(x)
            for x in serialized_list.strip().split(',')
            if len(x)
        ]

        if must_be_unique:
            _raise_error_on_duplicate(new_list)

        return ""

    except Exception as e:
        return str(e)


def _raise_error_on_duplicate(list_):
    if not len(list_):
        return

    if hasattr(list_[0], 'value'):
        list_ = [
            item.value
            for item in list_
        ]

    if len(list_) != len(set(list_)):
        duplicates = [
            str(item)
            for item, count in collections.Counter(list_).items()
            if count > 1
        ]
        raise RuntimeError(f"Duplicate item(s) detected: {', '.join(duplicates)}")
