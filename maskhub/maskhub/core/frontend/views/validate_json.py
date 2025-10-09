import json
from flask import request
from maskhub.frontend.formats import convert_to_json_compatible


def init(bp):
    """Add my URL rules to a blueprint"""
    bp.add_url_rule(
        "/validate_json",
        endpoint="validate_json",
        view_func=validate_json,
        methods=["POST"],
    )


def validate_json():
    """Validates some JSON"""
    data = request.form.get(request.args.get("field"))
    data = convert_to_json_compatible(data)

    if not data:
        return ""
    try:
        json.loads(data)
        return ""
    except Exception as e:
        return str(e)
