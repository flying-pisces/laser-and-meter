import pytest
from maskhub.entities.run import runfile_parser
from glob import glob

filenames = glob("./test_data/runfiles/*.xlsx")


@pytest.mark.parametrize("filename", filenames)
def test_get_wafers(filename):
    """Test that we can get the wafers from the runfile"""
    with open(filename, "rb") as f:
        rf = runfile_parser.parse_runfile(f)
        material = runfile_parser.get_material(rf)
        assert len(material["wafers"]) > 0


def test_count_wafers():
    """Test that we get the right number of wafers for a few specific runfiles"""
    with open("test_data/runfiles/run_14767.xlsx", "rb") as f:
        assert len(runfile_parser.get_material(runfile_parser.parse_runfile(f))["wafers"]) == 1

    with open("test_data/runfiles/run_17925.xlsx", "rb") as f:
        assert len(runfile_parser.get_material(runfile_parser.parse_runfile(f))["wafers"]) == 11
