"""
Implements zipped, streaming downloads of arbitrary object hierarchies and search results
"""

from uuid import uuid4
import json
import tempfile
import zipfile

from werkzeug import exceptions
from flask import (
    request,
    render_template,
    abort,
    url_for,
    Response,
    current_app,
    stream_with_context,
)
from maskhub import models
from maskhub.core import topology
from maskhub import joins
from maskhub import serialize
from maskhub import counting
from maskhub.entities.measurement.load import get_raw_measurement_data_from_s3
from datetime import datetime

CHUNK_SIZE = 128 * 1024  # 128 KiB chunks for response streaming
SPOOL_MAX = 256 * 1024 * 1024  # 256 MiB in-RAM before spilling to disk

# TODO - make IGNORE model-specific
IGNORE = [
    models.CellReference,
    models.Heartbeat,
    models.HeuristicResult,
]
FORCE = {models.DataSet: [models.Measurement]}
README = """Copyright 2023 PsiQuantum. Do not distribute.
Timestamp: {timestamp}"""

# Use this to load stuff that is not covered by the ORM model, e.g. S3 data
ATTACHMENTS = {models.Measurement: dict(name="data", call=get_raw_measurement_data_from_s3)}


class StopPollingException(exceptions.HTTPException):
    code = 200
    name = "Download complete"
    description = "Thank you for downloading things from Maskhub. I hope it was a good experience."


def init(bp):
    """Add my URL rules to a blueprint"""
    bp.add_url_rule(
        "/download/<string:model>",
        endpoint="download",
        view_func=download,
    )

    bp.add_url_rule(
        "/download/<string:model>/stream",
        endpoint="download_stream",
        view_func=download_stream,
    )

    bp.add_url_rule(
        "/download/status",
        endpoint="download_status",
        view_func=download_status,
    )


def download(model):
    """Download manager"""
    model = models.lookup(model)
    obj_id = request.args.get("obj_id")
    uid = uuid4()
    download_url = url_for("frontend.download_stream", model=model.model_name, obj_id=obj_id, uid=uid)
    if not model:
        abort(404)
    return render_template(
        "download/manager.html",
        model=model,
        obj_id=obj_id,
        download_url=download_url,
        uid=uid,
    )


def _bytes_iter(data_iter):
    if data_iter is None:
        return iter(())
    if isinstance(data_iter, (bytes, bytearray)):

        def _once():
            yield bytes(data_iter)

        return _once()

    read = getattr(data_iter, "read", None)
    if callable(read):

        def _reader():
            while True:
                chunk = data_iter.read(CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk if isinstance(chunk, (bytes, bytearray)) else str(chunk).encode("utf-8")

        return _reader()

    def _iter():
        for chunk in data_iter:
            yield chunk if isinstance(chunk, (bytes, bytearray)) else str(chunk).encode("utf-8")

    return _iter()


def make_zip_stream(items):
    spooled = tempfile.SpooledTemporaryFile(max_size=SPOOL_MAX, mode="w+b")

    # Build the ZIP into the spooled file (RAM, spills to disk if large)
    with zipfile.ZipFile(spooled, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for filename, data_iter in items:
            # Stream each file into the archive without buffering the whole file
            with zf.open(filename, mode="w") as zentry:
                for chunk in _bytes_iter(data_iter):
                    zentry.write(chunk)

    # Rewind so we can stream it out
    spooled.seek(0)

    # Return a generator that yields the zip bytes in chunks
    def gen():
        with spooled:
            while True:
                chunk = spooled.read(CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk

    return gen()


def download_stream(model):
    log("Downloading")
    obj_id = request.args.get("obj_id")
    items = fetch_all_items(model, obj_id)
    zip_stream = make_zip_stream(items)

    filename = f"maskhub_{model}_{obj_id}.zip"
    response = Response(stream_with_context(zip_stream), mimetype="application/zip")
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response


def get_paths_to_download(obj):
    """Gets all the paths to download"""
    paths = topology.get_paths(obj.model)
    return topology.implicit_order_merge(*paths)


def fetch_all_items(model, obj_id):
    """Stream all the items. Zipping happens elsewhere"""
    model = models.lookup(model)
    obj = model.query.get_or_404(obj_id)
    strategy = get_paths_to_download(obj)

    seen = set()
    for child_model in strategy:
        if child_model not in IGNORE and child_model is not obj.model:
            path = joins.path(obj.model, child_model)
            for filename, data in fetch_all_items_for_path(path, child_model, obj):
                if filename not in seen:
                    seen.add(filename)
                    yield filename, data

    yield "README.txt", readme()


def log(message):
    """Send a message to the log"""
    uid = request.args.get("uid")
    key = f"download/{uid}"
    old = current_app.redis.get(key) or b""
    old = old.decode("utf-8")
    current_app.redis.set(key, message + "\n" + old)


def stop_polling():
    """Stops polling on the client"""
    uid = request.args.get("uid")
    key = f"download/{uid}/finished"
    current_app.redis.set(key, "finished")


def download_status():
    """Get download status"""
    uid = request.args.get("uid")

    # Stop polling if download is finished
    key = f"download/{uid}/finished"
    if current_app.redis.exists(key):
        raise StopPollingException("Download complete")

    # Retrieve log information
    key = f"download/{uid}"
    message = current_app.redis.get(key)
    current_app.redis.set(key, "")
    return message.decode("utf-8") if message else ""


def fetch_all_items_for_path(path, child_model, obj):
    """Fetch all the items for a given path"""
    # Yield the parent model. TODO: this can go once we refactor to a search
    filename = f"{obj.model_name}/{obj.id}.json"
    data_iterator = get_data_iterator(obj, 1, 1)
    yield filename, data_iterator

    # Lookup the object
    query = child_model.query
    for relationship in path:
        query = query.join(relationship)
    query = query.filter(obj.model.id == obj.id)
    item_count = counting.compute_count_query(query, child_model)
    results = query.all()

    # Yield all the children
    for item_index, item in enumerate(results):
        filename = f"{item.model_name}/{item.id}.json"
        yield filename, get_data_iterator(item, item_index, item_count)
        attach = ATTACHMENTS.get(item.model)
        if attach:
            filename = f"{item.model_name}/{item.id}_{attach['name']}.json"
            data = attach["call"](item)
            yield (
                filename,
                get_attachment_iterator(item, attach["name"], data.read(), item_index, item_count),
            )


def get_data_iterator(item, item_index, item_count):
    """Renders an object as JSON, deferred"""
    data = json.dumps(serialize.serialize_model(item), indent=2)
    rep = f"{item.model_name} #{item.id}"
    rep = f"{rep} ({item.name})" if hasattr(item, "name") else rep
    log(f"+ {rep} ({item_index + 1}/{item_count}, {len(data) / (1024 * 1024):.2f} MB)")
    yield data.encode("utf-8")


def get_attachment_iterator(item, name, data, item_index, item_count):
    """Renders an attachment, deferred"""
    rep = f"{item.model_name} #{item.id} [{name}]"
    rep = f"{rep} ({item.name})" if hasattr(item, "name") else rep
    log(f"+ {rep} ({item_index + 1}/{item_count}, {len(data) / (1024 * 1024):.2f} MB)")
    yield data


def readme():
    """Marks end of file and also makes sure that polling gets stopped"""
    log("Download completed successfully")
    stop_polling()
    timestamp = datetime.strftime(datetime.now(), "%H:%M %m/%d/%Y")
    yield README.format(timestamp=timestamp).encode("utf-8")
