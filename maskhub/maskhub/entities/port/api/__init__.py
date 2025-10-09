import json

from maskhub import counting, models
from maskhub.entities.port.api import parsers, schemas
from flask_restx import Resource, Namespace, abort
from maskhub.core.auth.startup import require_api_token
from sqlalchemy import insert, delete

port_api = Namespace("ports", "Optical Ports on chips")


@port_api.expect(parsers.order)
@port_api.route("/<id>/opticalpath/<optical_path_id>", endpoint="port_paths")
class PortResource(Resource):
    """Add or remove a port from an existing optical path"""

    @port_api.doc(security="apikey")
    @require_api_token()
    def post(self, id, optical_path_id):
        """Add port to optical path"""
        port = models.Port.query.get_or_404(id)
        _ = models.OpticalPath.query.get_or_404(optical_path_id)
        args = parsers.order.parse_args()

        meta = args.get("meta") or "{}"

        try:
            meta = json.loads(meta)
        except json.JSONDecodeError as e:
            abort(400, f"Could not parse segment metadata as JSON: {str(e)}.")

        insert_row = [
            {
                "port_id": port.id,
                "optical_path_id": optical_path_id,
                "order": args["order"],
                "meta": meta
            }
        ]
        insert_statement = insert(models.optical_path_segment_association).values(
            insert_row
        )
        try:
            models.db.session.execute(insert_statement)
            counting.delete_cached(
                models.OpticalPath, optical_path_id, models.Port
            )
            models.db.session.commit()
        except Exception as e:
            abort(400, str(e))
        return schemas.Port().dump(port)

    @port_api.doc(security="apikey")
    @require_api_token()
    def delete(self, id, optical_path_id):
        """Remove port from optical path"""
        port = models.Port.query.get_or_404(id)
        _ = models.OpticalPath.query.get_or_404(optical_path_id)
        args = parsers.order.parse_args()

        try:
            models.db.session.execute(
                delete(models.optical_path_segment_association)
                .where(models.optical_path_segment_association.c.port_id == port.id)
                .where(
                    models.optical_path_segment_association.c.optical_path_id
                    == optical_path_id
                )
                .where(models.optical_path_segment_association.c.order == args["order"])
            )
            models.db.session.commit()
        except Exception as e:
            abort(400, str(e))

        return {"delete": "ok"}
