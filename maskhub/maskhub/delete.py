from sqlalchemy.orm import load_only, lazyload
from flask import current_app, flash
from maskhub import joins
from maskhub import models
from maskhub import jobs
from maskhub import counting
from maskhub.core import topology


IGNORE_DELETE_KNOCKDOWN_PATHS = {
    models.TestRequestGroup: [models.TestRequest],
    models.TestRequest: [models.Run, models.DataSet],
    models.SubassemblyTestRequest: [models.Run],
    models.DataSet: [models.Analysis, models.TestRequest],
    models.StandardTest: [models.Subdie],
    models.Subdie: [models.StandardTest],
}


def get_delete_plan(obj):
    """
    Find a strategy to delete a given model. Proceeds by first finding all the paths to all the children of the model,
    where "children" means other models that are connected by a chain of one-to-many joins.
    Then these chains are merged together into a single self-consistent chain of delete operations,
    using the order-preserving merge operation given above.
    """
    paths = topology.get_paths(obj.model, IGNORE_MODEL_PATHS=IGNORE_DELETE_KNOCKDOWN_PATHS.get(obj.model))
    plan = topology.implicit_order_merge(*paths)
    return list(reversed(list(plan)))[:-1]


def delete_object(obj, job_id=None):
    """Delete an object"""
    jobs.set_progress(0, "Queuing deletion", job_id)
    strategy = get_delete_plan(obj)
    model_count = len(strategy)
    for model_index, model in enumerate(strategy):
        query = joins.query(model, obj.model, forbid={"MANYTOMANY", "ONETOMANY"})
        query = query.filter(obj.model.id == obj.id)
        query = query.options(lazyload("*"))
        query = query.options(load_only(model.id))
        item_count = counting.compute_count_query(query, model)
        results = query.all()  # TODO: page the results
        for item_index, item in enumerate(results):
            progress = 100 * ((model_index + item_index / item_count) / model_count)
            message = "Deleting {} {}/{}".format(model.model_name, item_index, item_count)
            jobs.set_progress(int(progress), message, job_id)
            models.db.session.delete(item)
            models.db.session.commit()

    models.db.session.expunge_all()
    models.db.session.delete(obj)
    models.db.session.commit()
    jobs.set_progress(100, "Done", job_id)


def trigger_delete_obj_job(obj):
    """Triggers the Lambda job to delete the object and all its children"""
    desc = obj.name if hasattr(obj, "name") else f"#{obj.id}"
    job_type = models.CloudJobType.storage.value
    message_body = {
        f"{obj.model.model_name}_id": obj.id,
        "job_type": job_type,
        "target_model": obj.model.model_name,
    }

    if "delete-object" not in current_app.config.get("ENABLED_LAMBDA_BACKGROUND_FUNCTIONS", []):
        id_key = next(k for k in message_body if "_id" in k)
        obj_id = message_body[id_key]
        obj = models.lookup(message_body["target_model"]).query.get(obj_id)
        delete_object(obj)
    else:
        jobs.enqueue_or_trigger(
            delete_object,
            name=f"Delete {desc}",
            message_body=message_body,
        )
        flash(f"Queued {desc} for deletion.")
