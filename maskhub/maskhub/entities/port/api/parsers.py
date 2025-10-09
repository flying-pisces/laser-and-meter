from flask_restx import reqparse

port = reqparse.RequestParser()

port.add_argument("x", type=float, help="X location on mask, microns")
port.add_argument("y", type=float, help="Y location on mask, microns")
port.add_argument("name", help="Name of the port", required=True)
port.add_argument("subdie_id", type=int, help="ID of the parent sbudie", required=True)
port.add_argument("port_group_name", help="Name of the group of ports", required=False)

order = reqparse.RequestParser()
order.add_argument("order", type=int, help="Order of the port in the optical path (Low to High)", required=True)
order.add_argument("meta", help="JSON metadata")
