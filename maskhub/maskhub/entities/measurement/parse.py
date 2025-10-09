import ujson
from pathlib import Path


def parse(file_obj):
    """Parse a file to an internal JSON representation"""
    if file_obj.filename.endswith(".json"):
        return _parse_json(file_obj)

    return {
        "data": None,
        "test_meta": None,
        "format": "".join(Path(file_obj.filename).suffixes),
    }


def _parse_json(file_obj):
    file_contents = _peek(file_obj)
    all_data = _get_json(file_contents)
    data = all_data.pop("data", None)

    return {
        "data": data,
        "test_meta": all_data,
        "format": "json",
    }


def _peek(file_obj):
    file_data = file_obj.read().decode()
    file_obj.seek(0)
    return file_data


def _get_json(file_data):
    cleaned = _remove_nan(file_data)

    return ujson.loads(cleaned)


def _remove_nan(file_data):
    return file_data.replace(" NaN", " null")
