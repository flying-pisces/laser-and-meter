from flask_restx import Namespace, Resource, abort
from flask import request
from sqlalchemy.sql import func

from maskhub.core.auth.access import roles
from maskhub.core.auth.startup import require_api_token
from maskhub.entities.chip.crud import create_chip, delete_chip, edit_chip
from maskhub.entities.chip.api import schemas, parsers
from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.core.upsert import upsert

chips_api = Namespace("chips", "Chips definition.")


@chips_api.route("/<id>", endpoint="chip")
class ChipResource(Resource):
    def get(self, id):
        chip = models.Chip.query.get_or_404(id)
        return schemas.Chip().dump(chip)

    @chips_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def delete(self, id):
        chip = models.Chip.query.get_or_404(id)
        delete_chip(chip.id)
        return {"success": 200}

    @chips_api.expect(parsers.chip)
    @chips_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def put(self, id):
        chip = models.Chip.query.get_or_404(id)
        try:
            chip = edit_chip(chip.id)
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.Chip().dump(chip)


@chips_api.route("/", endpoint="chips")
class ChipsResource(Resource):
    @chips_api.expect(parsers.chip)
    @chips_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def post(self):
        try:
            chip = create_chip()
        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(400, description=f"{exception_type}: {exception_message}")
        return schemas.Chip().dump(chip)


@chips_api.route("/mes_sync", endpoint="chip_mes_sync")
class ChipMESResource(Resource):
    @chips_api.expect(parsers.chip_mes_sync)
    @chips_api.doc(security="apikey")
    @require_api_token(roles=[roles.ADMIN])
    def post(self):
        try:
            form_data = parsers.chip_mes_sync.parse_args()
            chip = (
                models.Chip.query.join(models.Die)
                .join(models.Wafer)
                .join(models.Subdie)
                .filter(models.Wafer.name == form_data["wafer_id"])
                .filter(models.Die.x == form_data["die_x"])
                .filter(models.Die.y == form_data["die_y"])
                .filter(models.Die.wafer_id == models.Wafer.id)
                .filter(models.Subdie.mask_id == form_data["mh_mask_id"])
                .filter(models.Subdie.mes_id == form_data["subdie_mes_id"])
            ).all()

            if chip == []:
                chip = _create_new_chip(form_data)
            else:
                chip = _update_chip(chip[0])
            if not chip:
                abort(400, "Empty Chip")

        except Exception as e:
            exception_type = type(e).__name__
            exception_message = str(e)
            abort(428, description=f"{exception_type}: {exception_message}")
        return schemas.Chip().dump(chip)


def _create_new_chip(form_data):
    chips_to_add = []

    wafers = models.Wafer.query.filter(models.Wafer.name == form_data["wafer_id"]).all()
    if wafers:
        for wafer in wafers:
            args = {
                "name": f"Die_{form_data['die_x']}_{form_data['die_y']}",
                "x": form_data["die_x"],
                "y": form_data["die_y"],
                "wafer_id": wafer.id,
            }
            die = upsert(models.Die, args, "x", "y", "wafer_id")
            subdie = (
                models.Subdie.query.filter(models.Subdie.mask_id == form_data["mh_mask_id"])
                .filter(models.Subdie.mes_id == form_data["subdie_mes_id"])
                .one()
            )
            status = form_data["chip_status"]
            subassembly_id = None
            if status == "Issued":
                subassembly_id = (
                    models.Subassembly.query.filter(models.Subassembly.container_name == form_data.get("subassembly_name")).one().id
                )
            maskhub_user_id = get_current_user().id
            updated_maskhub_user_id = get_current_user().id
            name = f"{die.wafer.name}.{die.x}.{die.y}.{subdie.mes_id}"

            chip = models.Chip(
                name=name,
                subdie_id=subdie.id,
                die_id=die.id,
                subassembly_id=subassembly_id,
                maskhub_user_id=maskhub_user_id,
                updated_maskhub_user_id=updated_maskhub_user_id,
                updated_date=func.now(),
                status=status,
            )
            chips_to_add.append(chip)

        models.db.session.add_all(list(set(chips_to_add)))
        models.db.session.commit()
        return chip


def _update_chip(chip: models.Chip):
    form = request.form
    changed_flag = False
    form_chip_status = form.get("chip_status")

    if chip.status != form_chip_status:
        chip.status = form_chip_status
        changed_flag = True
    if form_chip_status == "Issued":
        chip.subassembly_id = models.Subassembly.query.filter(models.Subassembly.container_name == form.get("subassembly_name")).one().id
        changed_flag = True

    if changed_flag is True:
        chip.updated_maskhub_user_id = get_current_user().id
        chip.updated_date = func.now()
    models.db.session.add(chip)
    models.db.session.commit()

    return chip
