import boto3
import tempfile
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from maskhub.core.configs import AWS_REGION
from maskhub.models import Testsite, Mask, Project, Subdie
from maskhub.entities.test_request.test_request_definition import (
    CountDieSelection,
    MesDie,
    WaferShape,
    TestRequestTestsite,
    TestRequestMask,
    InvalidMaskForTestRequestError,
)
from moto import mock_aws
from tests import TEST_DATA_PATH


example_image = TEST_DATA_PATH.joinpath("Hulk3.png")


@pytest.fixture(autouse=True)
def s3_client(app):
    with mock_aws():
        client = boto3.client("s3", region_name=AWS_REGION)

    return client


@pytest.fixture
def s3_storage_bucket(app):
    bucket = "maskhub-meta-storage-test"
    app.config["STORAGE"] = f"s3://{bucket}"
    return bucket


@pytest.fixture
def local_storage_directory(app):
    with tempfile.TemporaryDirectory() as temp_directory:
        app.config["STORAGE"] = temp_directory
        yield Path(temp_directory)


def test_wafer_shape_from_complete_testsite():
    dies = [
        MesDie(0, 0, 0),
        MesDie(1, 0, 1),
    ]
    testsite = Testsite(wafer_dies=[die.to_dict() for die in dies])

    assert WaferShape.from_testsite(testsite).dies == dies


def test_wafer_shape_from_testsite_with_empty_dies():
    testsite = Testsite(wafer_dies=[])

    assert WaferShape.from_testsite(testsite) is None


def test_wafer_shape_from_testsite_with_none_dies():
    testsite = Testsite(
        wafer_dies=None,
    )

    assert WaferShape.from_testsite(testsite) is None


def test_includes_image_if_available(mocker, testsite_with_wafer):
    get_wafer_map = mocker.patch(
        "maskhub.entities.test_request.test_request_definition.get_wafer_map",
        return_value=BytesIO(example_image.read_bytes()),
    )

    test_request_testsite = TestRequestTestsite.from_db_model(testsite_with_wafer)

    assert test_request_testsite.get_image_if_available() == Image.open(example_image)
    get_wafer_map.assert_called_once_with(testsite_with_wafer)


def test_returns_none_if_local_image_not_available(
    testsite_with_wafer, local_storage_directory
):
    test_request_testsite = TestRequestTestsite.from_db_model(testsite_with_wafer)
    assert test_request_testsite.get_image_if_available() is None


@mock_aws
def test_returns_none_if_s3_image_not_available(mocker, testsite_with_wafer, s3_client, s3_storage_bucket):
    mocker.patch("flask.current_app.s3_client", s3_client)
    test_request_testsite = TestRequestTestsite.from_db_model(testsite_with_wafer)
    assert test_request_testsite.get_image_if_available() is None


def test_count_die_selection():
    selection = CountDieSelection(10)

    assert selection.name == "10 Dies"
    assert selection.value == [
        MesDie(0, 0, 0),
        MesDie(1, 0, 1),
        MesDie(2, 0, 2),
        MesDie(3, 0, 3),
        MesDie(0, 1, 4),
        MesDie(1, 1, 5),
        MesDie(2, 1, 6),
        MesDie(3, 1, 7),
        MesDie(0, 2, 8),
        MesDie(1, 2, 9),
    ]
    assert (
        selection.description
        == "[(0, 0), (1, 0), (2, 0), (3, 0), (0, 1), (1, 1), (2, 1), (3, 1), (0, 2), (1, 2)]"
    )


valid_project = Project(name="Any Project")
valid_testsite = Testsite(
    die_selection_presets=[],
    project=valid_project,
)
valid_mask = Mask(
    name="Valid",
    project=valid_project,
    testsite=valid_testsite,
    subdies=[
        Subdie(
            name="Valid",
            mes_id="A",
        )
    ],
)


# The mask fixtures and the tests that use them cover all the other data and scenarios for valid masks
# This test just makes sure that the ones in test_invalid_masks are close to valid
def test_example_mask_is_valid():
    assert TestRequestMask.from_db_model(valid_mask) is not None


@pytest.mark.parametrize(
    "mask",
    [
        Mask(
            name="NoneTestsite",
            project=valid_mask.project,
            testsite=None,
        ),
        Mask(
            name="EmptyTestsiteMesId",
            project=valid_mask.project,
            testsite=Testsite(
                project=valid_testsite.project,
                die_selection_presets=valid_testsite.die_selection_presets,
            ),
        ),
        Mask(
            name="EmptyTestsiteMesShortId",
            project=valid_mask.project,
            testsite=Testsite(
                project=valid_testsite.project,
                die_selection_presets=valid_testsite.die_selection_presets,
            ),
        ),
        Mask(
            name="NoneTestsiteTegs",
            project=valid_mask.project,
            testsite=Testsite(
                project=valid_testsite.project,
                die_selection_presets=valid_testsite.die_selection_presets,
            ),
        ),
        Mask(
            name="NoTegs",
            project=valid_mask.project,
            testsite=valid_mask.testsite,
        ),
    ],
    ids=lambda mask: mask.name,
)
def test_invalid_masks(mask):
    with pytest.raises(InvalidMaskForTestRequestError):
        TestRequestMask.from_db_model(mask)
