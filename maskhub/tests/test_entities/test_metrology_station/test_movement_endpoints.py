from maskhub import models
from maskhub.entities.metrology_station.status import most_recent_station_status


NOTES = "Operator notes"


def test_move_in_test_sets_time_and_status(app, mock_now, now, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/move_in_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.move_in == now
    assert metrology_step.metrology_request.updated == now
    assert metrology_step.notes == NOTES


def test_move_in_test_creates_station_status_update(app, metrology_step, metrology_station):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/move_in_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    status_update = most_recent_station_status(metrology_step.station)

    assert status_update.station_name == metrology_step.station_name
    assert status_update.status.startswith("Moved In")
    assert str(metrology_step.id) in status_update.status
    assert str(metrology_step.metrology_request.id) in status_update.status
    assert metrology_station.status_code == models.MetrologyStationStatusCode.standby.value


def test_start_test_sets_time_and_status(app, mock_now, now, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/start_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.start == now
    assert metrology_step.metrology_request.updated == now
    assert metrology_step.status_code == models.MetrologyTestStatusCode.in_progress.value
    assert metrology_step.metrology_request.status_code == models.MetrologyTestStatusCode.in_progress.value
    assert metrology_step.notes == NOTES


def test_start_test_creates_station_status_update(app, metrology_step, metrology_station):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/start_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    status_update = most_recent_station_status(metrology_step.station)

    assert status_update.station_name == metrology_step.station_name
    assert status_update.status.startswith("Started")
    assert str(metrology_step.id) in status_update.status
    assert str(metrology_step.metrology_request.id) in status_update.status
    assert metrology_station.status_code == models.MetrologyStationStatusCode.productive.value


def test_finish_test_sets_time_and_status(app, mock_now, now, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/finish_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.stop == now
    assert metrology_step.metrology_request.updated == now
    assert metrology_step.status_code == models.MetrologyTestStatusCode.completed.value
    assert metrology_step.notes == NOTES


def test_finish_test_creates_station_status_update(app, metrology_step, metrology_station):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/finish_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    status_update = most_recent_station_status(metrology_step.station)

    assert status_update.station_name == metrology_step.station_name
    assert status_update.status.startswith("Finished")
    assert str(metrology_step.id) in status_update.status
    assert str(metrology_step.metrology_request.id) in status_update.status
    assert metrology_station.status_code == models.MetrologyStationStatusCode.standby.value


def test_reset_test_sets_time_and_status(app, mock_now, now, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/reset_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.start is None
    assert metrology_step.stop is None
    assert metrology_step.metrology_request.updated == now
    assert metrology_step.status_code == models.MetrologyTestStatusCode.ready.value
    assert metrology_step.notes == NOTES


def test_reset_test_creates_station_status_update(app, metrology_step, metrology_station):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/reset_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    status_update = most_recent_station_status(metrology_step.station)

    assert status_update.station_name == metrology_step.station_name
    assert status_update.status.startswith("Reset")
    assert str(metrology_step.id) in status_update.status
    assert str(metrology_step.metrology_request.id) in status_update.status
    assert metrology_station.status_code == models.MetrologyStationStatusCode.standby.value


def test_move_out_test_sets_time_and_status(app, mock_now, now, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/move_out_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.move_out == now
    assert metrology_step.metrology_request.updated == now
    assert metrology_step.status_code == models.MetrologyTestStatusCode.moved_out.value
    assert metrology_step.notes == NOTES


def test_move_out_test_creates_station_status_update(app, metrology_step, metrology_station):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/move_out_test?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    status_update = most_recent_station_status(metrology_step.station)

    assert status_update.station_name == metrology_step.station_name
    assert status_update.status.startswith("Moved Out")
    assert str(metrology_step.id) in status_update.status
    assert str(metrology_step.metrology_request.id) in status_update.status
    assert metrology_station.status_code == models.MetrologyStationStatusCode.standby.value


def test_save_notes_saves_notes(app, metrology_step):
    with app.test_client() as client:
        _ = client.post(
            f"/metrologystation/save_notes?step_id={metrology_step.id}", data=dict(notes=NOTES)
        )

    assert metrology_step.notes == NOTES
