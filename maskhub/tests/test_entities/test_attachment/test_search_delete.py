import pytest
from flask import url_for
from maskhub import models
from maskhub.entities.attachment.search_delete import (
    search_lookup,
    bulk_delete,
)
from urllib.parse import parse_qs, urlparse


@pytest.mark.parametrize(
    "search_string, num_query_items",
    [
        pytest.param("target_model_name=project", 1, id="one_attachment_single_search_criteria"),
        pytest.param("target_model_name=mask target_model_id=1", 1, id="one_attachment_multi_search_criteria"),
        pytest.param("target_model_id=1", 2, id="multiple_attachments_single_search_criteria"),
    ],
)
def test_successful_delete_attachments_by_search_query(mocker, search_string, num_query_items, project_attachment, mask_attachment):
    initial_num_attachments = models.Attachment.query.count()
    manifest_num_attachments = models.Attachment.query.filter(models.Attachment.name.like("%_manifest_%")).count()
    analysis_config_num_attachments = models.Attachment.query.filter(models.Attachment.name.like("%_analysis_config_%")).count()
    # TODO see if this hack can get better
    if "target_model_id=1" in search_string:
        num_query_items += manifest_num_attachments
        num_query_items += analysis_config_num_attachments
    test_referrer_url = urlparse(url_for("frontend.attachment_search", search=search_string))
    mocker.patch(
        "maskhub.entities.attachment.search_delete.parse_qs",
        return_value=parse_qs(test_referrer_url.query),
    )
    ids_to_delete = search_lookup()
    assert len(ids_to_delete) == num_query_items
    mocker.patch(
        "maskhub.entities.attachment.search_delete.request.form.getlist",
        return_value=ids_to_delete,
    )
    bulk_delete()
    assert models.Attachment.query.count() == (initial_num_attachments - num_query_items)


@pytest.mark.parametrize(
    "search_string",
    [
        pytest.param("", id="no_search_criteria_provided"),
        pytest.param("target_model_id=31 target_model_name=mask", id="no_attachments_found_for_search_criteria"),
        pytest.param("target_model_id=1", id="violated_max_attachments_per_bulk_delete"),
    ],
)
def test_unsuccessful_delete_attachments_by_search_query(mocker, search_string, project_attachment, mask_attachment):
    initial_num_attachments = models.Attachment.query.count()
    test_referrer_url = urlparse(url_for("frontend.attachment_search", search=search_string))
    mocker.patch(
        "maskhub.entities.attachment.search_delete.parse_qs",
        return_value=parse_qs(test_referrer_url.query),
    )
    mocker.patch("maskhub.entities.attachment.search_delete.MAX_ATTACHMENTS_PER_BULK_DELETE", new=1)
    response = search_lookup()
    assert not isinstance(response, list)
    assert response.status_code == 302
    assert models.Attachment.query.count() == initial_num_attachments
