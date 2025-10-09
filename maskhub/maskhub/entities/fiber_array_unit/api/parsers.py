from flask_restx import reqparse

fiberarrayunit = reqparse.RequestParser()
fiberarrayunit.add_argument("fau_model", help="Model name of the FAU", required=True)
fiberarrayunit.add_argument("part_number", help="Arena part number", required=True)
fiberarrayunit.add_argument("description", help="Description for the FAU", required=False)
fiberarrayunit.add_argument("pitch", help="Pitch of the fibers in the array in um")
fiberarrayunit.add_argument("core_diameter", help="Diameter of the fiber core in um")
fiberarrayunit.add_argument("cladding_diameter", help="Diameter of the fiber cladding in um")
fiberarrayunit.add_argument("vendor_part_number", help="Manufacturing part number of the FAU")
