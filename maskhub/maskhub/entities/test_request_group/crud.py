import json
from sqlalchemy import func
from sqlalchemy.orm.attributes import flag_modified
from flask import request

from maskhub import models
from maskhub.core.auth.startup import get_current_user
from maskhub.frontend.formats import convert_to_json_compatible


def edit_test_request_group(test_request_group_id: int) -> models.TestRequestGroup:
    form = request.form

    test_request_group = models.TestRequestGroup.query.get_or_404(test_request_group_id)

    test_request_group.name = form.get("name") or test_request_group.name

    if form.get("description"):
        test_request_group.description = form.get("description")
    test_request_group.updated_user_id = get_current_user().id
    test_request_group.updated = func.now()

    if form.get("meta"):
        test_request_group.meta = json.loads(
            convert_to_json_compatible(form.get("meta"))
        )
        flag_modified(test_request_group, "meta")

    models.db.session.add(test_request_group)
    models.db.session.commit()

    return test_request_group
