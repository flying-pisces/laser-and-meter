from flask import flash, redirect, request, url_for
from maskhub import counting, models


def commit_and_clear_cache(dataset: models.DataSet):
    models.db.session.add(dataset)
    models.db.session.commit()
    counting.delete_cached(models.DataSet, dataset.id, None)
    counting.delete_cached(None, None, models.DataSet)


def get_dataset_study_meta_key(dataset: models.DataSet, key: str) -> list[str]:
    if isinstance(dataset.study_meta, dict):
        key_value = dataset.study_meta.get(key)
        if key_value:
            if not isinstance(key_value, list):
                key_value = [key_value]
            return key_value
    return []


def flash_and_redirect(message: str, dataset_id: int, category: str):
    flash(message=message, category=category)

    if request.referrer:
        return redirect(request.referrer)

    return redirect(url_for("frontend.dataset", dataset_id=dataset_id))
