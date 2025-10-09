from flask import url_for


def test_update_ran_on_station_after_heartbeat(aclient, testrequest, teststation, run):
    assert testrequest.ran_on_test_station_id is None
    post_data = dict(
        code=0,
        status="STARTED",
        version="1.8.20",
        run_name=run.name,
        teststation_id=teststation.id,
    )
    response = aclient.post(url_for("apiv2.heartbeats"), data=post_data)
    assert response.status_code == 200
    assert testrequest.ran_on_test_station_id == teststation.id
