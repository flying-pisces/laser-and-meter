from flask import url_for

from maskhub import models
from maskhub.entities.mask.manifest import mask_analysis_count
from tests import TEST_DATA_PATH


def test_add_analysis_config(mask_empty, aclient, filenames):
    # Post the manifest
    data = dict(manifest=(open(filenames["manifest"], "rb"), filenames["manifest"]))
    aclient.post(url_for("api.mask_manifest", id=mask_empty.id), data=data)
    assert models.Device.query.count() > 0

    # Post the analysis
    data = dict(analysis_config=(open(filenames["analysis_config"], "rb"), filenames["analysis_config"]))
    aclient.post(url_for("api.analysis_config", id=mask_empty.id), data=data)
    assert mask_analysis_count(mask_empty) > 0


def test_update_analysis_config(mask_empty, aclient, filenames):
    # Post the manifest
    data = dict(manifest=(open(filenames["manifest"], "rb"), filenames["manifest"]))
    aclient.post(url_for("api.mask_manifest", id=mask_empty.id), data=data)
    assert models.Device.query.count() > 0

    # Post the analysis
    data = dict(analysis_config=(open(filenames["analysis_config"], "rb"), filenames["analysis_config"]))
    aclient.post(url_for("api.analysis_config", id=mask_empty.id), data=data)
    assert mask_analysis_count(mask_empty) == 2

    # Post an analysis with ProcessMonitor_97 with 0 analysis
    reduced_anlaysis_filename = TEST_DATA_PATH.joinpath("manifests/updated_and_deleted.csv")
    data = dict(analysis_config=(open(reduced_anlaysis_filename, "rb"), reduced_anlaysis_filename))
    aclient.post(url_for("api.analysis_config", id=mask_empty.id), data=data)
    assert mask_analysis_count(mask_empty) == 1

    # Post the initial analysis with ProcessMonitor_97 and TaperLinear_wdStripStripw1000w1000_wdStripStripw500w500_l10_113 analysis
    data = dict(analysis_config=(open(filenames["analysis_config"], "rb"), filenames["analysis_config"]))
    aclient.post(url_for("api.analysis_config", id=mask_empty.id), data=data)
    assert mask_analysis_count(mask_empty) == 2


def test_update_manifest_analysis_config(mask_empty, aclient, filenames):
    # Post the manifest
    data = dict(manifest=(open(filenames["manifest"], "rb"), filenames["manifest"]))
    aclient.post(url_for("api.mask_manifest", id=mask_empty.id), data=data)
    assert models.Device.query.count() > 0

    # Post the analysis
    assert mask_analysis_count(mask_empty) == 0
    analysis_file_name = TEST_DATA_PATH.joinpath("manifests/analysis_updated_original.csv")
    data = dict(analysis_config=(open(analysis_file_name, "rb"), analysis_file_name))
    aclient.post(url_for("api.analysis_config", id=mask_empty.id), data=data)
    assert mask_analysis_count(mask_empty) == 1

    # Update the manifest
    updated_manifest = TEST_DATA_PATH.joinpath("manifests/updated_original.csv").open("rb")
    aclient.post(
        url_for("api.mask_manifest", id=mask_empty.id),
        data=dict(manifest=updated_manifest),
    )
    # Check if the analysis is still defined
    assert mask_analysis_count(mask_empty) == 1
