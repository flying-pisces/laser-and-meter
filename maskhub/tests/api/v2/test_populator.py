from maskhub import models
from flask import url_for


def test_populator(aclient, populated):
    """Tries to do some populating"""

    # Check the project
    response = aclient.get(url_for("api.project", id=1))
    assert response.status_code == 200
    assert response.json["name"] == "project"

    # Check that the mask was properly created
    response = aclient.get(url_for("api.mask", id=1))
    assert response.status_code == 200
    assert response.json["name"] == "mask_1"
    assert response.json["has_gds"]
    assert response.json["has_manifest"]

    # Check the teststation
    response = aclient.get(url_for("api.teststation", id=1))
    assert response.status_code == 200
    response = aclient.get(url_for("api.heartbeat", id=1))
    assert response.status_code == 200
    assert len(response.json) > 0

    # Check the run
    response = aclient.get(url_for("api.run", id=1))
    assert response.status_code == 200
    assert len(response.json) > 0
    assert models.Run.query.get(1).run_completed

    # Check the lot, wafer and die
    for model in "lot", "wafer", "die":
        response = aclient.get(url_for(f"api.{model}", id=1))
        assert response.status_code == 200
        assert len(response.json) > 0

    # Check the measurement and measurement data
    response = aclient.get(url_for("api.measurement", id=1))
    assert response.status_code == 200
    assert len(response.json) > 0
    response = aclient.get(url_for("api.measurement_data", id=1))
    assert response.status_code == 200
    assert len(response.json) > 0

    # Check dataset created by study refresh worked
    assert models.DataSet.query.count() == 2
    assert len(models.DataSet.query.first().measurements) == 2

    analyses_counts_by_fkey = {
        "measurement_id": 6,
        "die_id": 12,
        "wafer_id": 2,
        "subdie_id": 1,
        "subassembly_id": 2,
        "dataset_id": 1,
        "device_id": 2,
        "device_group_id": 3,
        "attachment_id": 2,
    }

    # Check analyses counts
    for field, expected_count in analyses_counts_by_fkey.items():
        assert models.Analysis.query.filter(getattr(models.Analysis, field) > 0).count() == expected_count

    # Dataset analysis triggered by the populator will add all other analyses as parents
    assert len(models.Analysis.query.filter(models.Analysis.dataset_id > 0).first().reference_analyses) == 29
    assert len(models.Analysis.query.filter(models.Analysis.dataset_id.is_(None)).first().dependent_analyses) == 1

    # Only ten marked as latest - one per measurement, device, device group, and attachment, one per permutation of run, die, device group, and two for subassemblies # noqa
    assert models.Analysis.query.filter(models.Analysis.is_latest.is_(True)).count() == 17
    assert models.Analysis.query.filter(models.Analysis.is_api_submission.is_(True)).count() == 1

    # Check metrology stations
    response = aclient.get(url_for("api.metrologystations"))
    assert response.status_code == 200
    assert len(response.json) == 3

    # Check metrology station updates
    response = aclient.get(url_for("api.metrologystationupdates"))
    assert response.status_code == 200
    assert len(response.json) == 3

    # Check metrology requests
    response = aclient.get(url_for("api.metrology_requests"))
    assert response.status_code == 200
    assert len(response.json) == 2

    # Check metrology steps
    response = aclient.get(url_for("api.metrologysteps"))
    assert response.status_code == 200
    assert len(response.json) == 2

    # Check attachments
    assert models.Attachment.query.count() == 4
