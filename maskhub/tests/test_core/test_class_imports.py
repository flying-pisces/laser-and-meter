from maskhub.core import import_classes_from_folder_submodules
from unittest.mock import call


def test_import_classes_from_folder_submodules(mocker):
    mock_exec = mocker.patch("builtins.exec")
    import_classes_from_folder_submodules("test_data/entities", "module.py", "TestClass")

    assert mock_exec.call_count == 2

    expected_calls = [
        call("from test_data.entities.model_1.module import TestClass as __test_data_entities_model_1_module"),
        call("from test_data.entities.model_2.module import TestClass as __test_data_entities_model_2_module"),
    ]
    mock_exec.assert_has_calls(expected_calls, any_order=True)
