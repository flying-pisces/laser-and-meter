import unittest
from maskhub import create_app


def test_config_file_overrides_shared_file():
    app = create_app()
    assert app.config["TESTING"] is False
    with unittest.mock.patch.dict(
        "os.environ",
        {
            "MASKHUB_CONFIG": "maskhub/core/configs/testing.toml",
        },
    ):
        app = create_app()
        assert app.config["TESTING"] is True


def test_environment_variables_override_config_file_and_shared_file():
    app = create_app()
    assert app.config["TESTING"] is False
    with unittest.mock.patch.dict(
        "os.environ",
        {
            "MASKHUB_CONFIG": "maskhub/core/configs/testing.toml",
            "MASKHUB_TESTING": "nice",
        },
    ):
        app = create_app()
        assert app.config["TESTING"] == "nice"
