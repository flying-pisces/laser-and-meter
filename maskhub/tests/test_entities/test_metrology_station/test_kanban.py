import datetime
from flask import url_for
import pytest

from maskhub import models
from maskhub.entities.metrology_station.kanban import (
    _build_markup,
    _convert_form_to_steps,
    _div,
    _input,
    _pop_moved_out,
    _steps_per_status,
    _update_models,
    _update_step_timestamps,
)


THEN = datetime.datetime(1978, 1, 1)
NOW = datetime.datetime(2024, 1, 1)


def test_set_bulk_move_with_empty_form_returns_expected_markup(aclient, metrology_station):
    response = aclient.post(
        url_for('frontend.metrologystation_bulk_move', metrology_station_id=metrology_station.id),
    )

    assert response.data.decode('utf-8') == _build_markup(_steps_per_status(metrology_station.name))


def test_input_tag_with_metrology_step(make_metrology_request, make_metrology_step):
    mr = make_metrology_request(
        request_name='rn',
        wafer_name='AAAAABBBBB',
    )
    ms = make_metrology_step(
        metrology_request_id=mr.id,
        status_code=models.MetrologyTestStatusCode.ready.value
    )
    expected_tag = f'<input type="hidden" name="Step{ms.id}" value="Ready For Testing" /> ' \
        f'&#x21B3; AAAAABBBBB :: rn  (#{ms.id})'

    actual_tag = _input(ms)

    assert actual_tag == expected_tag


def test_input_tag_with_status():
    expected_tag = '<input type="hidden" name="STATUS" value="STATUS" /> <h5>STATUS</h5>'

    actual_tag = _input("STATUS")

    assert actual_tag == expected_tag


def test_div():
    expected_tag = '<div class="my-1 px-2 text-left border CLASS_ATTRS" ' \
        'draggable="true" ondrag="this.style.cursor=\'grabbing\'" style="STYLE">VALUE</div>'

    actual_tag = _div(inner_html="VALUE", class_attrs="CLASS_ATTRS", style_attrs="STYLE")

    assert actual_tag == expected_tag


def test_steps_per_status(metrology_station, make_metrology_step):
    statuses = [
        models.MetrologyTestStatusCode.ready.value,
        models.MetrologyTestStatusCode.in_progress.value,
        models.MetrologyTestStatusCode.completed.value,
        models.MetrologyTestStatusCode.moved_out.value,
    ]
    steps = [
        make_metrology_step(status_code=status_code)
        for status_code in statuses
    ]

    steps_per_status = _steps_per_status(metrology_station.name)

    assert steps_per_status == {
        'Ready For Testing': (steps[0],),
        'In Progress': (steps[1],),
        'Completed': (steps[2],),
        'Moved out': (),
    }


def test_convert_form_to_steps_works_in_nominal_case(make_metrology_step):
    steps = [
        make_metrology_step()
        for _ in range(5)
    ]
    form_keys = [
        models.MetrologyTestStatusCode.ready.value,
        'Step1',
        'Step2',
        models.MetrologyTestStatusCode.in_progress.value,
        'Step3',
        models.MetrologyTestStatusCode.completed.value,
        'Step4',
        models.MetrologyTestStatusCode.moved_out.value,
        'Step5'
    ]

    status_steps = _convert_form_to_steps(form_keys)

    assert status_steps == {
        models.MetrologyTestStatusCode.ready.value: [steps[0], steps[1]],
        models.MetrologyTestStatusCode.in_progress.value: [steps[2]],
        models.MetrologyTestStatusCode.completed.value: [steps[3]],
        models.MetrologyTestStatusCode.moved_out.value: [steps[4]]
    }


def test_convert_form_to_steps_preserves_step_order(make_metrology_step):
    steps = [
        make_metrology_step(
            status_code=models.MetrologyTestStatusCode.ready.value
        )
        for _ in range(5)
    ]
    input_form_key_steps = [
        'Step1',
        'Step5',
        'Step2',
        'Step3',
        'Step4',
    ]
    expected_output_steps = [steps[0], steps[4], steps[1], steps[2], steps[3]]

    status_steps = _convert_form_to_steps(input_form_key_steps)

    assert status_steps[models.MetrologyTestStatusCode.ready.value] == expected_output_steps


def test_convert_form_to_steps_sorts_steps_by_most_recent_status(make_metrology_step):
    steps = [
        make_metrology_step()
        for _ in range(5)
    ]
    input_form_keys_out_of_order = [
        models.MetrologyTestStatusCode.moved_out.value,
        'Step1',
        models.MetrologyTestStatusCode.completed.value,
        'Step2',
        models.MetrologyTestStatusCode.in_progress.value,
        'Step3',
        'Step4',
        models.MetrologyTestStatusCode.ready.value,
        'Step5',
    ]
    expected_ordered_steps = {
        models.MetrologyTestStatusCode.ready.value: [steps[4]],
        models.MetrologyTestStatusCode.in_progress.value: [steps[2], steps[3]],
        models.MetrologyTestStatusCode.completed.value: [steps[1]],
        models.MetrologyTestStatusCode.moved_out.value: [steps[0]]
    }

    actual_ordered_steps = _convert_form_to_steps(input_form_keys_out_of_order)

    assert actual_ordered_steps == expected_ordered_steps


@pytest.mark.parametrize(
        "status,move_in_initial,move_in_final,start_initial,start_final,"
        "stop_initial,stop_final,move_out_initial,move_out_final",
        [
            # First status row asserts that None timestamps update forward in time to NOW correctly
            # Second status row asserts that existing timestamps persist because of no change or become None correctly
            #                        Status                     Move in initial  Move in final  Start initial  Start final  Stop initial  Stop final  Move out initial  Move out final  # noqa:E501
            (models.MetrologyTestStatusCode.ready.value,        None,            NOW,           None,          None,        None,         None,       None,             None),   # noqa:E501
            (models.MetrologyTestStatusCode.ready.value,        THEN,            THEN,          THEN,          None,        THEN,         None,       THEN,             None),   # noqa:E501

            (models.MetrologyTestStatusCode.in_progress.value,  None,            NOW,           None,          NOW,         None,         None,       None,             None),   # noqa:E501
            (models.MetrologyTestStatusCode.in_progress.value,  THEN,            THEN,          THEN,          THEN,        THEN,         None,       THEN,             None),   # noqa:E501

            (models.MetrologyTestStatusCode.completed.value,    None,            NOW,           None,           NOW,        None,         NOW,        None,             None),   # noqa:E501
            (models.MetrologyTestStatusCode.completed.value,    THEN,            THEN,          THEN,          THEN,        THEN,         THEN,       THEN,             None),   # noqa:E501

            (models.MetrologyTestStatusCode.moved_out.value,    None,            NOW,           None,           NOW,        None,         NOW,        None,             NOW),   # noqa:E501
            (models.MetrologyTestStatusCode.moved_out.value,    THEN,            THEN,          THEN,          THEN,        THEN,         THEN,       THEN,             THEN),   # noqa:E501
        ]
)
def test_update_step_status_sets_timestamps_correctly(
        status, move_in_initial, move_in_final, start_initial, start_final,
        stop_initial, stop_final, move_out_initial, move_out_final,
        make_metrology_step, mock_now
):
    mock_now.return_value = NOW
    step = make_metrology_step(
        move_in=move_in_initial, start=start_initial,
        stop=stop_initial, move_out=move_out_initial
    )

    _update_step_timestamps(step, status)

    assert step.move_in == move_in_final
    assert step.start == start_final
    assert step.stop == stop_final
    assert step.move_out == move_out_final


@pytest.mark.parametrize(
        "status",
        [
            (models.MetrologyTestStatusCode.ready.value),
            (models.MetrologyTestStatusCode.in_progress.value),
            (models.MetrologyTestStatusCode.completed.value),
            (models.MetrologyTestStatusCode.moved_out.value),
        ]
)
def test_update_models_sets_status_correctly(status, metrology_step):
    status_steps = {status: [metrology_step]}

    _update_models(status_steps)

    assert metrology_step.status_code == status


def test_pop_moved_out(make_metrology_step):
    first_step = make_metrology_step()
    second_step = make_metrology_step()
    status_steps = {models.MetrologyTestStatusCode.moved_out.value: [first_step]}

    _pop_moved_out(status_steps)

    assert not status_steps[models.MetrologyTestStatusCode.moved_out.value]
    assert second_step.status_code == models.MetrologyTestStatusCode.ready.value
