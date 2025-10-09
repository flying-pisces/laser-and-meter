import xml
import re

INTERESTING = (
    "fill-color",
    "frame-color",
    "transparent",
    "visible",
    "name",
    "source",
    "dither-pattern",
)


def import_xml(data):
    """Imports some XML"""
    # Receptacle for data
    output = {}

    # Parse the XML
    tree = xml.etree.ElementTree.fromstring(data)
    root = tree.getroot() if type(tree) is xml.etree.ElementTree else tree
    for child in root.findall("properties"):
        layer = {}
        for prop in child:
            if prop.tag in INTERESTING:
                layer[prop.tag] = prop.text

        # TODO: Use a simplified key for now
        key = re.sub("@.*", "", layer["source"])
        output[key] = layer
    return output
