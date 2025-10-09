from flask_restx import inputs, reqparse

subassemblyrequest = reqparse.RequestParser()
subassemblyrequest.add_argument(
    "name",
    help="Unique subassembly request name.",
    required=True,
)
subassemblyrequest.add_argument(
    "subassembly_definition_id",
    type=int,
    help="Subassembly definition from which to build the subassemblies.",
    required=True,
)
subassemblyrequest.add_argument(
    "quantity",
    type=int,
    help="How many subassemblies to build.",
    required=True,
)
subassemblyrequest.add_argument(
    "validation_lot_name",
    type=str,
    help="Validation lot name assigned to tapeout material on the PsiQ DOE validation sheet.",
    required=True,
)
subassemblyrequest.add_argument(
    "system",
    type=str,
    help="System the subassemblies will be used for.",
    required=True,
)
subassemblyrequest.add_argument(
    "subassembly_process",
    type=str,
    help="Temperature at which to build the subassemblies.",
    required=True,
)
subassemblyrequest.add_argument(
    "maskhub_user_id",
    type=int,
    help="User who created this subassembly request.",
    required=True,
)
subassemblyrequest.add_argument(
    "updated_maskhub_user_id",
    type=int,
    help="User who last updated this subassembly request.",
    required=True,
)
subassemblyrequest.add_argument(
    "chip_selector_id",
    type=int,
    help="User that will select the chips to use for the subassembly request.",
    required=True,
)
subassemblyrequest.add_argument("description", help="subassembly request description")
subassemblyrequest.add_argument(
    "post_fab_processing_requirements",
    help="Include specific details on how to build the subassemblies.",
)
subassemblyrequest.add_argument(
    "is_approved",
    type=inputs.boolean,
    help="True if the subassembly request has been approved by the design team.",
)
subassemblyrequest.add_argument(
    "die_selection_instructions",
    help="Include specific details on how to select the dies for this request.",
)
subassemblyrequest.add_argument("priority", required=False, help="Priority of the subassembly request")
