from flask import flash, request
from werkzeug.utils import redirect

from maskhub import models
from maskhub.entities.metrology_request.metrology_data import trigger_measurement_data_parsing


def linked_files(step):
    all_data = (
        models.db.session.query(models.MetrologyData)
        .filter(models.MetrologyData.metrology_step == step)
        .all()
    )
    return {data.filename: data for data in all_data}


def _unlink_unselected_files(current_files: dict, updated_files: set):
    removed_files = []
    for filename, entry in current_files.items():
        if filename not in updated_files:
            removed_files.append(filename)
            models.db.session.delete(entry)

    return removed_files


def _link_selected_files(
    step: models.MetrologyStep, current_files: dict, updated_files: set
):
    new_files = []
    for filename in updated_files:
        if filename not in current_files:
            metrology_data = models.MetrologyData(
                filename=filename,
                metrology_step_id=step.id,
                metrology_step=step,
            )
            models.db.session.add(metrology_data)
            new_files.append(metrology_data)

    return new_files


def update_linked_files():
    try:
        step_id = request.args.get("step_id")
        step = models.db.session.query(models.MetrologyStep).get(step_id)
        current_files = linked_files(step)
        updated_files = set(request.get_json(force=True).values())

        removed_files = _unlink_unselected_files(current_files, updated_files)
        new_files = _link_selected_files(step, current_files, updated_files)
        models.db.session.commit()

        for new_file in new_files:
            trigger_measurement_data_parsing(new_file)

        flash(
            f"Linked {len(new_files)} files and unlinked {len(removed_files)} files to MetrologyStep #{step_id}"
        )

        if request.referrer:
            return redirect(request.referrer)
    except Exception as e:
        flash(str(e), category="danger")

    return ""


def relink_file():
    try:
        metrology_data_id = request.args.get("metrology_data_id")
        metrology_data = models.db.session.query(models.MetrologyData).get(
            metrology_data_id
        )
        trigger_measurement_data_parsing(metrology_data)

        flash(
            f"Relinked {metrology_data.filename} to MetrologyStep #{metrology_data.metrology_step_id}"
        )

        if request.referrer:
            return redirect(request.referrer)
    except Exception as e:
        flash(str(e), category="danger")

    return ""


def unlink_file():
    try:
        metrology_data_id = request.args.get("metrology_data_id")
        metrology_data = models.db.session.query(models.MetrologyData).get(
            metrology_data_id
        )
        filename = metrology_data.filename
        metrology_step_id = metrology_data.metrology_step_id

        models.db.session.delete(metrology_data)
        models.db.session.commit()

        flash(f"Unlinked {filename} from MetrologyStep #{metrology_step_id}")

        if request.referrer:
            return redirect(request.referrer)
    except Exception as e:
        flash(str(e), category="danger")

    return ""
