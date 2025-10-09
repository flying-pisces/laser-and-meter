import pytest
from copy import deepcopy
from datetime import datetime, timedelta
from flask import current_app, url_for
from maskhub import models
from maskhub.entities.subassembly.cloud_jobs.update_subassemblies import (
    get_db_subassembly_request_id,
    lambda_handler,
)


@pytest.fixture
def subassembly_records_to_ingest():
    return [
        dict(
            container_id="dummy1",
            container_name="BR-1",
            mes_last_changed_date=datetime(2024, 6, 6, 15, 56, 4, 380373),
            mfg_order_name="SAR-1"
        ),
        dict(
            container_id="dummy2",
            container_name="BR-2",
            mes_last_changed_date=datetime(2024, 6, 6, 15, 56, 4, 380373),
            mfg_order_name="SAR-1"
        ),
        dict(
            container_id="dummy3",
            container_name="SA-SAR-1-1",
            mes_last_changed_date=datetime(2024, 6, 6, 15, 56, 4, 380373),
            mfg_order_name="SAR-1"
        ),
    ]


def test_subassembly_record_uploads(
    mocker,
    database,
    aclient,
    subassembly_request,
    subassembly_records_to_ingest
):
    assert not models.Subassembly.query.count()
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassembly_items_to_update",
        return_value=subassembly_records_to_ingest,
    )
    mocker.patch("maskhub.entities.subassembly.cloud_jobs.update_subassemblies.requests", aclient)
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassemblies_url",
        return_value=url_for("apiv2.subassemblies"),
    )
    mocked_update_request = mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.edit_subassembly"
    )
    lambda_handler(None, None)
    assert (
        models.Subassembly.query.count()
        == len(subassembly_records_to_ingest)
        == len(models.SubassemblyRequest.query.one().subassemblies)
    )
    mocked_update_request.assert_not_called()


def test_subassembly_records_updates(
    mocker,
    database,
    aclient,
    subassembly_request,
    subassembly_records_to_ingest
):
    assert not models.Subassembly.query.count()
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassembly_items_to_update",
        return_value=subassembly_records_to_ingest,
    )
    mocker.patch("maskhub.entities.subassembly.cloud_jobs.update_subassemblies.requests", aclient)
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassemblies_url",
        return_value=url_for("apiv2.subassemblies"),
    )
    mocked_post_request = mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.post_subassembly"
    )
    modified_last_changed_date = datetime(2024, 6, 6, 15, 56, 4, 380373) - timedelta(hours=2)

    for record in subassembly_records_to_ingest:
        data = deepcopy(record)
        mfg_order_name = data.pop("mfg_order_name")
        data["subassembly_request_id"] = get_db_subassembly_request_id(mfg_order_name)
        subassembly_record = models.Subassembly(**data)
        models.db.session.add(subassembly_record)
        models.db.session.commit()
        record["mes_last_changed_date"] = modified_last_changed_date

    assert models.Subassembly.query.count() == 3
    lambda_handler(None, None)
    mocked_post_request.assert_not_called

    mes_last_changed_date = list(
        set(
            models.db.session.query(
                models.Subassembly.mes_last_changed_date
            ).all()
        )
    )
    assert len(mes_last_changed_date) == 1
    assert mes_last_changed_date[0][0] == modified_last_changed_date
    mocked_post_request.assert_not_called()


def test_subassembly_records_combination(
    mocker,
    database,
    aclient,
    subassembly_request,
    subassembly_records_to_ingest
):
    assert not models.Subassembly.query.count()
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassembly_items_to_update",
        return_value=subassembly_records_to_ingest[:-1],
    )
    mocker.patch("maskhub.entities.subassembly.cloud_jobs.update_subassemblies.requests", aclient)
    mocker.patch(
        "maskhub.entities.subassembly.cloud_jobs.update_subassemblies.get_subassemblies_url",
        return_value=url_for("apiv2.subassemblies"),
    )
    modified_last_changed_date = datetime.now() - timedelta(hours=2)

    record_to_update = subassembly_records_to_ingest[0]

    data = deepcopy(record_to_update)
    mfg_order_name = data.pop("mfg_order_name")
    data["subassembly_request_id"] = get_db_subassembly_request_id(mfg_order_name)
    subassembly = models.Subassembly(**data)
    models.db.session.add(subassembly)
    models.db.session.commit()
    record_to_update["mes_last_changed_date"] = modified_last_changed_date

    models.db.session.add(subassembly)
    models.db.session.commit()
    record_to_update["mes_last_changed_date"] = modified_last_changed_date

    assert models.Subassembly.query.count() == 1
    lambda_handler(None, None)

    assert models.Subassembly.query.count() == 2
    assert models.Subassembly.query.get(subassembly.id).mes_last_changed_date == modified_last_changed_date
