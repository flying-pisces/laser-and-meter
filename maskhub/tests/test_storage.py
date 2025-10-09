import tempfile
from io import BytesIO
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from botocore.errorfactory import ClientError
from botocore.response import StreamingBody
from maskhub.analysis_functions.utils.plotting import matplotlib_fig_to_png
from maskhub.models import Analysis, Mask, Run, TestRequest as Request, Testsite
from maskhub.storage import (
    get_analysis_file,
    store_analysis_file,
    get_run_file,
    store_run_file,
    get_gds_file,
    store_gds_file,
    get_manifest_file,
    store_manifest_file,
    get_json_file,
    store_json_file,
    get_wafer_map,
    store_wafer_map,
    get_request_runfile,
    store_request_runfile,
    get_version_file,
    get_metrology_data_json,
    store_metrology_data_json,
    get_metrology_data_jpg_filename,
    get_metrology_data_jpg,
    store_metrology_data_jpg,
    get_measurement_file_data,
    store_measurement_data,
)
from maskhub.entities.measurement.save import delete_measurement_file
from matplotlib import pyplot as plt


bucket_name = "psi-tmdb"


@pytest.fixture
def s3_storage_bucket(app):
    app.config["STORAGE"] = f"s3://{bucket_name}"
    return bucket_name


@pytest.fixture
def local_storage_directory(app):
    with tempfile.TemporaryDirectory() as temp_directory:
        app.config["STORAGE"] = temp_directory
        yield Path(temp_directory)


@pytest.fixture(autouse=True)
def fake_metadata_s3(app):
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=bucket_name)
        app.s3_client = s3
        yield s3


@pytest.fixture(autouse=True)
def fake_measurement_s3(app):
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=bucket_name)
        app.config["STORAGE"] = f"s3://{bucket_name}"
        app.s3_client = s3
        yield s3


@pytest.fixture
def any_mask():
    mask = Mask()
    mask.id = 787878
    return mask


@pytest.fixture
def any_testsite():
    testsite = Testsite()
    testsite.id = 787878
    return testsite


@pytest.fixture
def any_test_run():
    test_run = Run()
    test_run.id = 787878
    return test_run


@pytest.fixture
def any_test_request():
    test_request = Request()
    test_request.id = 787878
    return test_request


@pytest.fixture
def any_analysis():
    analysis = Analysis()
    analysis.id = 3131
    return analysis


@pytest.fixture
def any_analysis_plot():
    fig = plt.figure()
    plt.plot([1, 2, 3, 4, 5])
    plt.close()
    return matplotlib_fig_to_png(fig).read()


@pytest.fixture
def given_s3_metadata_file(s3_storage_bucket, fake_metadata_s3):
    def make_s3_file(key: str, content: bytes):
        fake_metadata_s3.upload_fileobj(BytesIO(content), s3_storage_bucket, key)

    return make_s3_file


@pytest.fixture
def given_s3_measurement_file(s3_storage_bucket, fake_measurement_s3):
    def make_s3_file(key: str, content: bytes):
        fake_measurement_s3.upload_fileobj(BytesIO(content), s3_storage_bucket, key)

    return make_s3_file


@pytest.fixture
def given_local_file(local_storage_directory):
    def make_local_file(path: str, content: bytes):
        full_path = local_storage_directory.joinpath(path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(content)

    return make_local_file


def test_get_s3_gds_file(any_mask, given_s3_metadata_file):
    content = bytes("This is a GDS File", encoding="utf-8")
    given_s3_metadata_file(f"masks/{any_mask.id}/mask.gds", content)

    actual_content = get_gds_file(any_mask).read()

    assert actual_content == content


def test_get_local_gds_file(any_mask, given_local_file):
    content = bytes("This is a GDS File", encoding="utf-8")
    given_local_file(f"masks/{any_mask.id}/mask.gds", content)

    actual_content = get_gds_file(any_mask).read()

    assert actual_content == content


def test_save_s3_gds_file(any_mask, s3_storage_bucket, fake_metadata_s3):
    content = bytes("This is a GDS File", encoding="utf-8")

    store_gds_file(any_mask, BytesIO(content))
    actual_content = fake_metadata_s3.get_object(
        Bucket=s3_storage_bucket, Key=f"masks/{any_mask.id}/mask.gds"
    )["Body"].read()

    assert actual_content == content


def test_save_local_gds_file(any_mask, local_storage_directory):
    content = bytes("This is a GDS File", encoding="utf-8")

    store_gds_file(any_mask, BytesIO(content))

    assert (
        local_storage_directory.joinpath(f"masks/{any_mask.id}/mask.gds").read_bytes()
        == content
    )


def test_get_s3_manifest_file(any_mask, given_s3_metadata_file):
    content = bytes("This is a Manifest File", encoding="utf-8")
    given_s3_metadata_file(f"masks/{any_mask.id}/manifest.xlsx", content)

    actual_content = get_manifest_file(any_mask).read()

    assert actual_content == content


def test_get_local_manifest_file(any_mask, given_local_file):
    content = bytes("This is a Manifest File", encoding="utf-8")
    given_local_file(f"masks/{any_mask.id}/manifest.xlsx", content)

    actual_content = get_manifest_file(any_mask).read()

    assert actual_content == content


def test_save_s3_manifest_file(any_mask, s3_storage_bucket, fake_metadata_s3):
    content = bytes("This is a Manifest File", encoding="utf-8")
    path = f"masks/{any_mask.id}/manifest.xlsx"

    store_manifest_file(any_mask, BytesIO(content))
    actual_content = fake_metadata_s3.get_object(Bucket=s3_storage_bucket, Key=path)[
        "Body"
    ].read()

    assert actual_content == content


def test_save_local_manifest_file(any_mask, local_storage_directory):
    content = bytes("This is a Manifest File", encoding="utf-8")

    store_manifest_file(any_mask, BytesIO(content))

    assert (
        local_storage_directory.joinpath(
            f"masks/{any_mask.id}/manifest.xlsx"
        ).read_bytes()
        == content
    )


def test_get_s3_json_file(any_mask, given_s3_metadata_file):
    content = bytes("This is a Manifest File", encoding="utf-8")
    given_s3_metadata_file(f"masks/{any_mask.id}/metadata.json", content)

    actual_content = get_json_file(any_mask).read()

    assert actual_content == content


def test_get_local_json_file(any_mask, given_local_file):
    content = bytes("This is a JSON File", encoding="utf-8")
    given_local_file(f"masks/{any_mask.id}/metadata.json", content)

    actual_content = get_json_file(any_mask).read()

    assert actual_content == content


def test_save_s3_json_file(any_mask, s3_storage_bucket, fake_metadata_s3):
    path = f"masks/{any_mask.id}/metadata.json"
    content = bytes("This is a JSON File", encoding="utf-8")

    store_json_file(any_mask, BytesIO(content))
    actual_content = fake_metadata_s3.get_object(Bucket=s3_storage_bucket, Key=path)[
        "Body"
    ].read()

    assert actual_content == content


def test_save_local_json_file(any_mask, local_storage_directory):
    content = bytes("This is a JSON File", encoding="utf-8")

    store_json_file(any_mask, BytesIO(content))

    assert (
        local_storage_directory.joinpath(
            f"masks/{any_mask.id}/metadata.json"
        ).read_bytes()
        == content
    )


def test_save_multiple_local_mask_files(any_mask, local_storage_directory):
    content = bytes("This is a JSON File", encoding="utf-8")

    store_gds_file(any_mask, BytesIO(content))
    store_manifest_file(any_mask, BytesIO(content))
    store_json_file(any_mask, BytesIO(content))


def test_local_request_runfile(any_test_request, local_storage_directory):
    content = bytes("This is a Test Request File", encoding="utf-8")

    store_request_runfile(any_test_request, BytesIO(content))
    actual_content = get_request_runfile(any_test_request).read()

    assert actual_content == content


def test_s3_request_runfile(any_test_request, s3_storage_bucket):
    content = bytes("This is a Test Request File", encoding="utf-8")

    store_request_runfile(any_test_request, BytesIO(content))
    actual_content = get_request_runfile(any_test_request).read()

    assert actual_content == content


def test_get_s3_run_file(any_test_run, given_s3_metadata_file):
    content = bytes("This is a Test Run File", encoding="utf-8")
    given_s3_metadata_file(f"runs/{any_test_run.id}/runfile.xlsx", content)

    actual_content = get_run_file(any_test_run).read()

    assert actual_content == content


def test_get_local_run_file(any_test_run, given_local_file):
    content = bytes("This is a Test Run File", encoding="utf-8")
    given_local_file(f"runs/{any_test_run.id}/runfile.xlsx", content)

    actual_content = get_run_file(any_test_run).read()

    assert actual_content == content


def test_save_s3_run_file(any_test_run, s3_storage_bucket, fake_metadata_s3):
    content = bytes("This is a Test Run File", encoding="utf-8")
    key = f"runs/{any_test_run.id}/runfile.xlsx"

    store_run_file(any_test_run, BytesIO(content))
    actual_content = fake_metadata_s3.get_object(Bucket=s3_storage_bucket, Key=key)[
        "Body"
    ].read()

    assert actual_content == content


def test_save_local_run_file(any_test_run, local_storage_directory):
    content = bytes("This is a Test Run File", encoding="utf-8")
    key = f"runs/{any_test_run.id}/runfile.xlsx"

    store_run_file(any_test_run, BytesIO(content))

    assert local_storage_directory.joinpath(key).read_bytes() == content


def test_get_s3_wafer_map(any_testsite, given_s3_metadata_file):
    content = bytes("This is a PNG File", encoding="utf-8")
    given_s3_metadata_file(f"testsites/{any_testsite.id}/wafer_map.png", content)

    actual_content = get_wafer_map(any_testsite).read()

    assert actual_content == content


def test_get_local_wafer_map(any_testsite, given_local_file):
    content = bytes("This is a PNG File", encoding="utf-8")
    given_local_file(f"testsites/{any_testsite.id}/wafer_map.png", content)

    actual_content = get_wafer_map(any_testsite).read()

    assert actual_content == content


def test_save_s3_wafer_map(any_testsite, s3_storage_bucket, fake_metadata_s3):
    content = bytes("This is a PNG File", encoding="utf-8")

    store_wafer_map(any_testsite, BytesIO(content))

    actual_content = fake_metadata_s3.get_object(
        Bucket=s3_storage_bucket, Key=f"testsites/{any_testsite.id}/wafer_map.png"
    )["Body"].read()
    assert actual_content == content


def test_save_local_wafer_map(any_testsite, local_storage_directory):
    content = bytes("This is a PNG File", encoding="utf-8")

    store_wafer_map(any_testsite, BytesIO(content))

    assert (
        local_storage_directory.joinpath(
            f"testsites/{any_testsite.id}/wafer_map.png"
        ).read_bytes()
        == content
    )


def test_get_s3_analysis_plot(any_analysis, any_analysis_plot, given_s3_metadata_file):
    given_s3_metadata_file(f"analysis/{any_analysis.id}/summary.png", any_analysis_plot)

    actual_content = get_analysis_file(any_analysis, "summary.png").read()

    assert actual_content == any_analysis_plot


def test_get_local_analysis_plot(any_analysis, any_analysis_plot, given_local_file):
    given_local_file(
        f"analysis/{any_analysis.id}/supplementary_plots/title.png", any_analysis_plot
    )

    actual_content = get_analysis_file(
        any_analysis, "supplementary_plots/title.png"
    ).read()

    assert actual_content == any_analysis_plot


def test_save_s3_analysis_plot(
    any_analysis, any_analysis_plot, s3_storage_bucket, fake_metadata_s3
):
    key = f"analysis/{any_analysis.id}/summary.png"

    store_analysis_file(any_analysis, "summary.png", BytesIO(any_analysis_plot))

    actual_content = fake_metadata_s3.get_object(Bucket=s3_storage_bucket, Key=key)[
        "Body"
    ].read()

    assert actual_content == any_analysis_plot


def test_save_local_analysis_plot(
    any_analysis, any_analysis_plot, local_storage_directory
):
    store_analysis_file(
        any_analysis, "supplementary_plots/title.png", BytesIO(any_analysis_plot)
    )

    assert (
        local_storage_directory.joinpath(
            f"analysis/{any_analysis.id}/supplementary_plots/title.png"
        ).read_bytes()
        == any_analysis_plot
    )


def test_get_s3_version_file(given_s3_metadata_file):
    content = bytes("This is a Version File", encoding="utf-8")
    version = "1.0.0"
    form = "env"

    given_s3_metadata_file(f"versions/{version}/{form}.txt", content)
    actual_content = get_version_file(version, form).read()

    assert actual_content == content


def test_get_local_version_file(given_local_file):
    content = bytes("This is a Version File", encoding="utf-8")
    version = "1.0.0"
    form = "hash"

    given_local_file(f"versions/{version}/{form}.txt", content)
    actual_content = get_version_file(version, form).read()

    assert actual_content == content


def test_get_metrology_data_json(given_local_file):
    content = bytes("{'a': 1, 'b': 2}", encoding="utf-8")
    metrology_data_id = 200

    given_local_file(f"metrology_data/{metrology_data_id}/data.json", content)
    actual_content = get_metrology_data_json(metrology_data_id).read()

    assert actual_content == content


def test_save_metrology_data_json(given_local_file, local_storage_directory):
    metrology_data_id = 1
    content = BytesIO(bytes("{'a': 1, 'b': 2}", encoding="utf-8"))

    store_metrology_data_json(metrology_data_id, content, str(local_storage_directory))
    actual_content = get_metrology_data_json(metrology_data_id).read()

    assert actual_content == content.getvalue()


def test_metrology_data_image_jpg_filename():
    metrology_data_id = 1
    expected_filename = (
        f"metrology_data/{metrology_data_id}/img_{metrology_data_id}.jpg"
    )

    assert expected_filename == get_metrology_data_jpg_filename(metrology_data_id)


def test_get_metrology_data_jpg(given_local_file, local_storage_directory):
    metrology_data_id = 1
    content = bytes("imageimageimageimage", encoding="utf-8")

    jpg_filename = get_metrology_data_jpg_filename(metrology_data_id)
    given_local_file(jpg_filename, content)
    actual_content = get_metrology_data_jpg(metrology_data_id).read()

    assert actual_content == content


def test_save_metrology_data_jpg(given_local_file, local_storage_directory):
    metrology_data_id = 1
    content = BytesIO(bytes("imageimageimageimage", encoding="utf-8"))

    store_metrology_data_jpg(metrology_data_id, content)
    actual_content = get_metrology_data_jpg(metrology_data_id).read()

    assert actual_content == content.getvalue()


def test_get_and_store_measurement_data_local(local_storage_directory, measurement):
    content = BytesIO(bytes("{'index': [0, 1], 'columns': ['wavelength', 'output_power'], 'data': [[1, 3], [2, 4]]}",
                            encoding="utf-8"))
    store_measurement_data(measurement.filename, content)
    actual_content = get_measurement_file_data(measurement.filename).read()
    assert actual_content == content.getvalue()


def test_get_and_store_measurement_data_s3(fake_measurement_s3, measurement):
    content = bytes("{'index': [0, 1], 'columns': ['wavelength', 'output_power'], 'data': [[1, 3], [2, 4]]}",
                    encoding="utf-8")
    store_measurement_data(measurement.filename, BytesIO(content))
    actual_content = get_measurement_file_data(measurement.filename)

    assert isinstance(actual_content, StreamingBody)
    assert actual_content.read() == content


def test_measurement_file_deletion(local_storage_directory, measurement):
    get_measurement_file_data(measurement.filename)
    delete_measurement_file(measurement)
    with pytest.raises(FileNotFoundError):
        get_measurement_file_data(measurement.filename)


def test_s3_measurement_file_deletion(fake_measurement_s3, measurement):
    get_measurement_file_data(measurement.filename)
    delete_measurement_file(measurement)
    with pytest.raises(ClientError):
        get_measurement_file_data(measurement.filename)
