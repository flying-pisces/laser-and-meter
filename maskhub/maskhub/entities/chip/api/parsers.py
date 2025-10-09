from flask_restx import reqparse


chip = reqparse.RequestParser()
chip.add_argument(
    "description", help="Description of the chip", location="form", required=False
)
chip.add_argument(
    "die_id", type=int, help="ID of the die", location="form", required=True
)
chip.add_argument(
    "subdie_id", type=int, help="ID of the subdie", location="form", required=True
)
chip.add_argument(
    "subassembly_id", type=int, help="ID of the subassembly", location="form", required=False
)
chip.add_argument("meta", location="form", help="JSON metadata")
chip.add_argument(
    "status", help="Status of the chip", location="form", required=True
)


chip_mes_sync = reqparse.RequestParser()
chip_mes_sync.add_argument("wafer_id", help="ID of the wafer", location="form", required=True)
chip_mes_sync.add_argument(
    "die_x", type=int, help="X position of the die", location="form", required=True
)
chip_mes_sync.add_argument(
    "die_y", type=int, help="y position of the die", location="form", required=True
)
chip_mes_sync.add_argument(
    "subdie_mes_id", help="MES ID of the subdie", location="form", required=True
)
chip_mes_sync.add_argument(
    "mh_mask_id", type=int, help="ID of the mask", location="form", required=True
)
chip_mes_sync.add_argument(
    "chip_status", help="Status of the chip", location="form", required=True
)
chip_mes_sync.add_argument(
    "subassembly_name", help="Name of the Subassembly", location="form", required=False
)
