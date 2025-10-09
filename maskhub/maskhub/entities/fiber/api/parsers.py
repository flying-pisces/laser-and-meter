from flask_restx import reqparse

fiber = reqparse.RequestParser()
fiber.add_argument("channel", help="Position of the fiber in the FAU", required=True)
fiber.add_argument("connector_index", help="Optical index of the connector", required=True)
fiber.add_argument("connector_type", help="Optical type of the connector", required=False)
fiber.add_argument("fiber_in_connector_index", help="Index of fiber inside connector", required=True)
fiber.add_argument("ribbon_index", help="Optical index of the ribbon", required=False)
fiber.add_argument("fiber_in_ribbon_index", help="Index of fiber inside ribbon", required=False)
fiber.add_argument("fau_id", type=int, help="ID of the parent FAU", required=True)

order = reqparse.RequestParser()
order.add_argument("order", type=int, help="Order of the port in the optical path (Low to High)", required=True)
order.add_argument("meta", help="JSON metadata")
