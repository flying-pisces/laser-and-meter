import pytest
import unittest
from maskhub import create_app


@pytest.fixture()
def app_with_replica():
    with unittest.mock.patch.dict(
        "os.environ",
        {
            "MASKHUB_CONFIG": "maskhub/core/configs/testing.toml",
            "MASKHUB_STORAGE": "s3://psi-tmdb",
            "MASKHUB_USE_READ_REPLICA_FOR_TESTS": "true",
        },
    ):
        app_replica = create_app()

        with app_replica.app_context():
            yield app_replica
