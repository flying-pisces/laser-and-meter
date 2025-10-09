"""
Captures PsiQ-specific naming conventions for tagging I/O etc
"""

import re
import sys


def init_app(app):
    """Initialize on an app context"""
    app.add_template_global(sys.modules[__name__], "naming")


def is_optical_io(s):
    """Determines whether a label is optical IO or not"""
    return s.lower().startswith("opt")


def is_electrical_io(s):
    """Determines whether a label is electrical IO or not"""
    return s.lower().startswith("elec")


def is_interesting(s):
    """Used to automatically set cell visibility"""
    return is_optical_io(s) or is_electrical_io(s)


def classify(s):
    """Classify a string"""
    if is_optical_io(s):
        return "optical"
    elif is_electrical_io(s):
        return "electrical"
    else:
        return None


def parse_lot_id(s):
    """Parses a PsiQ lot ID"""
    pattern = r"(\d\d)(\d\d)(\w)(\w)(\w\w)(\d\d)\.?(\d\d)?"
    keys = "year", "week", "department", "fab", "tech", "lot_number", "child_number"
    match = re.match(pattern, s)
    if not match:
        return {}
    groups = dict(zip(keys, match.groups()))
    return groups


if __name__ == "__main__":
    for name in ["2150FFDV03.00", "2150FFDV03"]:
        print(parse_lot_id(name))
