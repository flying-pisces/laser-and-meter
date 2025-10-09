import json
from flask import abort
from flask_restx import Namespace, Resource

from maskhub import models
from maskhub.entities.circuit.api import parsers, schemas
from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.circuit.types import CircuitTypes
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import flag_modified


circuits_api = Namespace("circuits", "Circuits data")


@circuits_api.route("/", endpoint="circuits")
class CircuitsResource(Resource):
    def get(self):
        circuits = models.Circuit.query.all()
        return schemas.Circuit(many=True).dump(circuits)

    @circuits_api.expect(parsers.circuits)
    @circuits_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def post(self):
        form_data = parsers.circuits.parse_args()

        mask_id = self._get_mask_id(form_data["mask_id"])
        circuit_type = _get_circuit_type(form_data["circuit_type"])

        subdie_id = self._get_subdie_id_associated_with_mask_id_and_subdie_name(
            mask_id=mask_id, subdie_name=form_data["subdie_name"]
        )
        meta = form_data.get("meta") or "{}"

        try:
            meta = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse circuits metadata as JSON: {str(e)}.")

        circuit = models.Circuit(
            name=form_data["name"],
            subdie_id=subdie_id,
            meta=meta,
            circuit_type=circuit_type,
        )
        try:
            models.db.session.add(circuit)
            models.db.session.commit()
        except IntegrityError as e:
            abort(400, str(e))
        return schemas.Circuit().dump(circuit)

    @staticmethod
    def _get_mask_id(mask_id: int) -> int:
        mask = models.Mask.query.get(mask_id)
        if not mask:
            abort(404, f"Could not find mask #{mask_id} in the database.")
        return mask.id

    @staticmethod
    def _get_subdie_id_associated_with_mask_id_and_subdie_name(
        mask_id: int, subdie_name: str
    ):
        subdie = (
            models.Subdie.query.filter(models.Subdie.mask_id == mask_id)
            .filter(models.Subdie.name == subdie_name)
            .one_or_none()
        )
        if not subdie:
            abort(
                404,
                (
                    f"""Could not find subdie id associated with mask_id #{mask_id} """
                    """and subdie_name {subdie_name} in the database."""
                ),
            )
        return subdie.id


@circuits_api.route("/<id>", endpoint="circuit")
class CircuitResource(Resource):
    """Get a single circuit"""

    def get(self, id):
        circuit = models.Circuit.query.get_or_404(id)
        return schemas.Circuit().dump(circuit)

    @circuits_api.expect(parsers.circuit_put)
    @circuits_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def put(self, id):
        form_data = parsers.circuit_put.parse_args()
        circuit = models.Circuit.query.get_or_404(id)

        self._get_subdie_id(subdie_id=form_data["subdie_id"])
        meta = form_data.get("meta") or "{}"
        _get_circuit_type(form_data["circuit_type"])

        try:
            meta = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse circuits metadata as JSON: {str(e)}.")

        for key, value in form_data.items():
            setattr(circuit, key, value)
            if key == "meta":
                flag_modified(circuit, "meta")

        try:
            models.db.session.add(circuit)
            models.db.session.commit()
        except IntegrityError as e:
            abort(400, str(e))
        return schemas.Circuit().dump(circuit)

    @staticmethod
    def _get_subdie_id(subdie_id: int) -> int:
        subdie = models.Subdie.query.get(subdie_id)
        if not subdie:
            abort(404, f"Could not find subdie #{subdie_id} in the database.")
        return subdie.id

    @circuits_api.doc(security="apikey")
    @require_api_token([roles.ADMIN])
    def delete(self, id):
        """Delete a Circuit"""
        circuit = models.Circuit.query.get_or_404(id)
        models.db.session.delete(circuit)
        models.db.session.commit()
        return {"delete": "ok"}


def _get_circuit_type(circuit_type: str) -> str:
    if circuit_type not in iter(CircuitTypes):
        abort(
            404,
            f"Could not find Circuit Type #{circuit_type} in the Circuit Types.",
        )
    return circuit_type
