
from maskhub import models
from maskhub.entities.metrology_station.status import move_to_next_step


def test_move_to_next_step_finishes_terminal_request(metrology_request, metrology_step):
    move_to_next_step(metrology_step)

    assert metrology_request.status_code == models.MetrologyTestStatusCode.completed.value
    assert metrology_step.status_code == models.MetrologyTestStatusCode.moved_out.value
    assert models.MetrologyStationUpdate.query.count() == 1


def test_move_to_next_step_moves_in_next_step(mock_now, now, make_metrology_step):
    first_step = make_metrology_step()
    second_step = make_metrology_step()

    move_to_next_step(first_step)

    assert second_step.status_code == models.MetrologyTestStatusCode.ready.value
    assert second_step.move_in == now
    assert models.MetrologyStationUpdate.query.count() == 1
