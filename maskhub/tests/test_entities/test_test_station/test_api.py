import json
from flask import url_for
from maskhub import models
from datetime import datetime


def test_teststation_and_heartbeat(database, app, user):
    """Test that we can describe a TestStation with some Heartbeats"""
    meta = {"example": 123}
    teststation = models.TestStation(
        name="Cascade",
        description="This is the Cascade ATE",
        status="Hello world",
        code=0,
        version="1.0.0",
        last_updated=datetime(2021, 1, 1, 1, 1, 1),
        meta=meta,
    )
    models.db.session.add(teststation)

    heartbeat = models.Heartbeat(
        timestamp=datetime(2021, 1, 1, 1, 1, 1),
        teststation=teststation,
        status="Hello world",
        code=0,
        version="1.0.0",
        total_iterations=10,
        current_iteration=1,
        failed_iterations=0,
        meta=meta,
    )
    models.db.session.add(heartbeat)

    assert teststation.name == "Cascade"
    assert teststation.description == "This is the Cascade ATE"
    assert heartbeat.teststation == teststation
    assert len(list(teststation.heartbeats)) == 1


def test_post_signal_and_hostname(aclient, teststation):
    assert not teststation.hostname
    assert not teststation.signal
    assert not teststation.meta
    assert not teststation.version

    hostname = "10.19.560"
    meta = '{"test": "dummy"}'
    version = "1.19.3"
    aclient.post(url_for("apiv2.test_station_signal", version=version, meta=meta, hostname=hostname, id=teststation.id))

    assert teststation.hostname == hostname
    assert teststation.version == version
    assert teststation.meta == json.loads(meta)
    assert teststation.signal


def test_get_404_on_post_signal_with_bad_id(aclient, teststation):
    assert not teststation.hostname
    assert not teststation.signal

    hostname = "10.19.560"
    response = aclient.post(url_for("apiv2.test_station_signal", hostname=hostname, id=9999))

    assert response.status_code == 404
