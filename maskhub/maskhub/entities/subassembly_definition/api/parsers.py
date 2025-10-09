from flask_restx import inputs, reqparse

subassemblydefinition = reqparse.RequestParser()
subassemblydefinition.add_argument(
    "name",
    help="subassembly definition name",
    required=True,
)
subassemblydefinition.add_argument(
    "mes_last_changed_date",
    type=inputs.datetime_from_iso8601,
    help="Last time the manufacturing order ID for the subassembly definition was changed in MES",
    required=False,
)
subassemblydefinition.add_argument(
    "last_changed_date",
    type=inputs.datetime_from_iso8601,
    help="Last time the manufacturing order ID for the subassembly definition was changed in TMDB",
    required=True,
)
subassemblydefinition.add_argument("description", help="subassembly definition description")
subassemblydefinition.add_argument(
    "purpose",
    required=True,
    help="Subassembly definition purpose",
)
subassemblydefinition.add_argument(
    "bom_name",
    required=False,
    help="BOM associated with the subassembly definition",
)
subassemblydefinition.add_argument(
    "workflow_name",
    required=False,
    help="Workflow associated with the subassembly definition",
)
subassemblydefinition.add_argument("priority", required=False, help="Priority of the subassembly definition")

subassemblydefinition_opticalpath_association = reqparse.RequestParser()
subassemblydefinition_opticalpath_association.add_argument(
    "optical_path_ids",
    help="Optical path ID to associate to the subassembly definition",
    location="form",
    type=int,
    action="append",
    required=True,
)

subassemblydefinition_subdie_association = reqparse.RequestParser()
subassemblydefinition_subdie_association.add_argument(
    "subdie_ids",
    help="Subdie IDs to associate to the subassembly definition",
    location="form",
    type=int,
    action="append",
    required=True,
)

subassemblydefinition_fiber_array_unit_association = reqparse.RequestParser()
subassemblydefinition_fiber_array_unit_association.add_argument(
    "fiber_array_unit_ids",
    help="FAU IDs to associate to the subassembly definition",
    location="form",
    type=int,
    action="append",
    required=True,
)
