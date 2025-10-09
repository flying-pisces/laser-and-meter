import json
from flask import request, url_for, redirect, flash
from sqlalchemy.sql import func
from sqlalchemy.orm.attributes import flag_modified

from maskhub import models
from maskhub.core.auth.startup import get_current_user


def create_chip() -> models.Chip:
    form = request.form

    description = form.get("description")
    subdie_id = form.get("subdie_id")
    subdie = models.Subdie.query.get_or_404(subdie_id)
    die_id = form.get("die_id")
    die = models.Die.query.get_or_404(die_id)
    subassembly_id = form.get("subassembly_id") or None
    meta = json.loads(form.get("meta") or "{}")
    maskhub_user_id = get_current_user().id
    updated_maskhub_user_id = get_current_user().id
    name = f"{die.wafer.name}.{die.x}.{die.y}.{subdie.mes_id}"
    status = form.get("status")
    chip = models.Chip(
        name=name,
        description=description,
        meta=meta,
        subdie_id=subdie_id,
        die_id=die_id,
        subassembly_id=subassembly_id,
        maskhub_user_id=maskhub_user_id,
        updated_maskhub_user_id=updated_maskhub_user_id,
        updated_date=func.now(),
        status=status,
    )

    models.db.session.add(chip)
    models.db.session.commit()

    return chip


def edit_chip(chip_id: int) -> models.Chip:
    form = request.form

    chip = models.Chip.query.get_or_404(chip_id)

    if form.get("description"):
        chip.description = form.get("description")

    if form.get("meta"):
        chip.meta = json.loads(form.get("meta") or "{}")
        flag_modified(chip, "meta")

    if form.get("subdie_id"):
        chip.subdie_id = form.get("subdie_id")

    if form.get("die_id"):
        chip.die_id = form.get("die_id")

    if form.get("subassembly_id"):
        chip.subassembly_id = form.get("subassembly_id")

    if form.get("die_id") or form.get("subdie_id"):
        die = models.Die.query.get_or_404(chip.die_id)
        subdie = models.Subdie.query.get_or_404(chip.subdie_id)
        chip.name = f"{die.wafer.name}.{die.x}.{die.y}.{subdie.mes_id}"

    chip.updated_maskhub_user_id = get_current_user().id
    chip.updated_date = func.now()

    models.db.session.add(chip)
    models.db.session.commit()

    return chip


def delete_chip(chip_id: int):
    chip = models.Chip.query.get_or_404(chip_id)
    models.db.session.delete(chip)
    models.db.session.commit()
    if request.referrer and "api" not in request.referrer:
        flash(f"Deleted chip #{chip.id}.")
        return redirect(url_for("frontend.chip_search"))
