import tempfile
from pathlib import Path

import pytest
from PIL import Image

from maskhub.entities.metrology_request.dataframe import create_df_from_header_and_data
from maskhub.entities.metrology_request.metrology_data import (
    is_image_file,
    _convert_image_to_jpeg,
)


@pytest.fixture
def local_storage_directory(app):
    with tempfile.TemporaryDirectory() as temp_directory:
        app.config["FILE_STORAGE"] = temp_directory
        app.config["S3_BUCKET"] = "ignored"
        yield Path(temp_directory)


@pytest.fixture
def any_metrology_data_id():
    return 1


@pytest.fixture
def tiff_file(local_storage_directory):
    img = Image.new("RGB", (2, 2))

    name = local_storage_directory.joinpath("test.tiff")
    img.save(name, format="TIFF")

    return str(name)


@pytest.fixture
def table_file(local_storage_directory):
    name = local_storage_directory.joinpath("name.txt")
    with open(name, "w") as file_handle:
        file_handle.write(
            """N_POINTS	49
N_PARMS	15
X	Y	Z Align	SigInt	Tilt X	Tilt Y	Hardware OK	MSE
0.0	14.0	0.82940334	4.0857315	-0.010230873	-0.030692618	1.0	1.6876047
7.0	10.5	0.79896003	4.091232	-0.014834765	-0.06343141	1.0	2.0350626
3.5	10.5	0.8355511	4.107605	-0.031204162	-0.044504296	1.0	2.0231133"""
        )

    return str(name)


@pytest.mark.parametrize(
    "file, expected_is_image",
    [
        ("foo.jpg", True),
        ("foo.jpeg", True),
        ("foo.tif", True),
        ("foo.tiff", True),
        ("foo.png", True),
        ("foo.gif", True),
        ("foo.raw", True),
        ("foo.eps", True),
        ("foo.bmp", True),
        ("foo.JPG", True),
        ("foo.txt", False),
        ("foo.csv", False),
        ("foo.xlsx", False),
        ("foo.log", False),
        ("foo.spm", False),
    ],
)
def test_is_image_file(file, expected_is_image):
    assert is_image_file(file) == expected_is_image


def test_image_conversion_to_jpeg(mocker, any_metrology_data_id, tiff_file):
    mocker.patch(
        "maskhub.entities.metrology_request.metrology_data.get_metrology_data_file_contents",
        side_effect=lambda filepath: open(filepath, "rb"),
    )

    new_filename, new_content = _convert_image_to_jpeg(any_metrology_data_id, tiff_file)

    assert (
        new_filename
        == f"metrology_data/{any_metrology_data_id}/img_{any_metrology_data_id}.jpg"
    )
    assert Image.open(new_content).format == "JPEG"


def test_parsing_tabular_data_into_dataframe(mocker, table_file):
    mocker.patch(
        "maskhub.entities.metrology_request.dataframe.download_from_s3",
        side_effect=lambda filepath, bucket: open(filepath, "rb"),
    )
    df = create_df_from_header_and_data(table_file, "\t")

    assert df.to_dict("list") == {
        "X": [0.0, 7.0, 3.5],
        "Y": [14.0, 10.5, 10.5],
        "Z Align": [0.82940334, 0.79896003, 0.8355511],
        "SigInt": [4.0857315, 4.091232, 4.107605],
        "Tilt X": [-0.010230873, -0.014834765, -0.031204162],
        "Tilt Y": [-0.030692618, -0.06343141, -0.044504296],
        "Hardware OK": [1.0, 1.0, 1.0],
        "MSE": [1.6876047, 2.0350626, 2.0231133],
        "N_POINTS": [49, 49, 49],
        "N_PARMS": [15, 15, 15],
    }
