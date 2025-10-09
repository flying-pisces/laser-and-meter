def getattr_nested(obj, name):
    """Attribute getter that can handle nested names as well as JSON columns"""

    for name_segment in name.split("."):
        if isinstance(obj, dict):
            # This is for handling JSON columns on model objects.
            obj = obj.get(name_segment)
        else:
            obj = getattr(obj, name_segment, None)
        if obj is None:
            return None

    return obj
