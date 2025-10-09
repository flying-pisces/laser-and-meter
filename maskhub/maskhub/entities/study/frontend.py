import io
import json
from flask import flash, redirect, request, send_file, url_for
from maskhub import counting, models, storage
from maskhub.core.frontend import cards, crud, tabs, ModelBlueprints
from sqlalchemy.orm.attributes import flag_modified


class Blueprints(ModelBlueprints):
    def init(bp):
        bp.add_crud_class(StudyCrud)


def get_study_file(mask_id: int):
    try:
        mask = models.Mask.query.get_or_404(mask_id)
        db_contents = (
            models.Study.query
            .join(models.Mask)
            .outerjoin(models.DataSet)
            .filter(models.Mask.id == mask_id)
            .filter(models.Study.name.isnot(None))
            .with_entities(
                models.Study.name,
                models.DataSet.name,
                models.DataSet.experiment_name,
                models.DataSet.study_meta
            )
            .all()
        )
        file_contents = {}
        for study, dataset, experiment, meta in db_contents:
            if study not in file_contents:
                file_contents[study] = {}

            if experiment not in file_contents[study]:
                file_contents[study][experiment] = {}

            if dataset not in file_contents[study][experiment]:
                file_contents[study][experiment][dataset] = {}

            file_contents[study][experiment][dataset] = meta

        return send_file(
            io.BytesIO(json.dumps(file_contents, indent=4).encode()),
            as_attachment=True,
            download_name=f"{mask.id}_study.json",
            mimetype="application/json",
        )
    except Exception as e:
        flash(f"Error constructing the file to download: {str(e)}", category="danger")
        return redirect(request.referrer)


def add_studies_to_mask(mask_id: int):
    mask = models.Mask.query.get_or_404(mask_id)
    storage.store_mask_study_file(mask, request.files["study_file"])
    json_data = _get_json_data(mask)
    _get_and_upload_studies_and_datasets(json_data, mask_id)

    if not mask.has_study_file:
        mask.has_study_file = True
        models.db.session.add(mask)
        models.db.session.commit()

    return redirect(url_for("frontend.mask", mask_id=mask_id))


class StudiesTab(tabs.Tab):
    title = "Studies"
    icon = "fas fa-graduation-cap"
    name = "studies_definition"
    allow_post = True

    def get_cards(
        self,
    ):
        yield cards.Card("study/file_updates.html")
        yield cards.InfiniteScrollCard(models.Study)

    def count(self, mask):
        return counting.get_cached(models.Mask, mask.id, models.Study, None) or len(mask.studies)


class StudyOverviewTab(tabs.OverviewTab):
    def get_cards(self):
        yield cards.Card(template="study/overview.html")
        yield cards.InfiniteScrollCard(models.DataSet, row_template="data_set/preview.html")


class StudyCrud(crud.Crud):
    model = models.Study
    downloadable = False

    def get_tabs(self):
        yield StudyOverviewTab()
        yield tabs.InfiniteScrollTab(models.DataSet, row_template="data_set/preview.html")
        yield tabs.EditTab()
        yield tabs.DeleteTab()


def _get_json_data(mask: models.Mask) -> dict:
    decoded_contents = storage.get_mask_study_file(mask).read().decode("utf-8")

    return json.loads(decoded_contents)


def _get_and_upload_studies_and_datasets(json_data: dict, mask_id: int):
    mask_studies = (
        models.Study.query.join(models.Mask).filter(models.Mask.id == mask_id).all()
    )
    mask_study_mapping = {study.name.strip(): study.id for study in mask_studies}
    studies_list, datasets_list = _form_study_and_dataset_lists(json_data, mask_id)
    _upload_studies_datasets(studies_list, mask_study_mapping, datasets_list)


def _form_study_and_dataset_lists(json_data: dict, mask_id: int) -> tuple:
    studies_list = []
    datasets_list = []
    project_id = models.Mask.query.filter(models.Mask.id == mask_id).one().project_id

    for study_name, experiments in json_data.items():
        studies_list.append({"name": study_name.strip(), "mask_id": mask_id})

        for experiment_name, datasets in experiments.items():
            for dataset_name, dataset_meta in datasets.items():
                datasets_list.append(
                    {
                        "name": dataset_name.strip(),
                        "study_name": study_name.strip(),
                        "experiment_name": experiment_name.strip(),
                        "project_id": project_id,
                        "study_meta": dict(dataset_meta.items()),
                    }
                )

    return studies_list, datasets_list


def _upload_studies_datasets(studies: list, mask_study_mapping: dict, datasets: list):
    study_name_id_mapping = {}
    for study in studies:
        if study.get("name") in mask_study_mapping:
            study_id = mask_study_mapping[study.get("name").strip()]
        else:
            study_id = _add_study_to_session_and_return_id(study)
        study_name_id_mapping[study["name"].strip()] = study_id

    for dataset in datasets:
        study_name = dataset.pop("study_name").strip()
        study_id = study_name_id_mapping[study_name]
        db_dataset = (
            models.DataSet.query.join(models.Study)
            .filter(models.Study.id == study_id)
            .filter(models.DataSet.experiment_name == dataset.get("experiment_name"))
            .filter(models.DataSet.name == dataset.get("name"))
            .one_or_none()
        )
        if db_dataset:
            db_dataset.study_meta = dataset.get("study_meta")
            flag_modified(db_dataset, "study_meta")
            models.db.session.add(db_dataset)
        else:
            dataset_obj = {"study_id": study_name_id_mapping[study_name], **dataset}
            _add_dataset_to_session(dataset_obj)

    models.db.session.commit()


def _add_study_to_session_and_return_id(study: dict):
    study_obj = models.Study(**study)
    models.db.session.add(study_obj)
    models.db.session.flush()

    return study_obj.id


def _add_dataset_to_session(dataset: dict):
    dataset_obj = models.DataSet(**dataset)
    models.db.session.add(dataset_obj)
    models.db.session.flush()
