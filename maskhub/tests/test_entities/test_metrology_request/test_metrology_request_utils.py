import pytest

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError

from maskhub import models
from maskhub.entities.metrology_request.utils import (
    _create_association_for_step,
    create_metrology_step,
    delete_metrology_step,
    first_step_in_request,
    last_step_in_request
)


def test_create_metrology_step_is_correct_order(database, metrology_request, station):
    steps = __create_several_steps(metrology_request.id, station.name)

    for step_number, step in enumerate(steps):
        assert step_number == (
            database.session
            .query(models.metrology_request_step_association)
            .filter(models.metrology_request_step_association.c.metrology_step_id == step.id)
            .with_entities(models.metrology_request_step_association.c.step_number)
            .scalar()
        )


def test_delete_metrology_step_works_on_single_step(database, metrology_step):
    delete_metrology_step(metrology_step.id)

    assert database.session.query(models.MetrologyRequest).count() == 1
    assert database.session.query(models.MetrologyStep).count() == 0
    assert database.session.query(models.metrology_request_step_association).count() == 0


def test_delete_metrology_step_updates_table_step_numbers_properly(database, metrology_request, station):
    steps = __create_several_steps(metrology_request.id, station.name)
    DELETE_IDX = 4
    delete_id = steps[DELETE_IDX].id

    delete_metrology_step(delete_id)

    assert database.session.query(models.MetrologyRequest).count() == 1
    for step_number, step in enumerate(steps[:DELETE_IDX]):
        assert step_number == (
            database.session
            .query(models.metrology_request_step_association)
            .filter(models.metrology_request_step_association.c.metrology_step_id == step.id)
            .with_entities(models.metrology_request_step_association.c.step_number)
            .scalar()
        )
    for step_number, step in enumerate(steps[DELETE_IDX + 1:], start=DELETE_IDX):
        assert step_number == (
            database.session
            .query(models.metrology_request_step_association)
            .filter(models.metrology_request_step_association.c.metrology_step_id == step.id)
            .with_entities(models.metrology_request_step_association.c.step_number)
            .scalar()
        )


def test_metrology_step_cannot_reassociate_to_same_request(metrology_request, metrology_step):
    with pytest.raises(IntegrityError):
        _create_association_for_step(metrology_request.id, metrology_step)


def test_metrology_step_cannot_associate_to_a_different_request(metrology_step, make_metrology_request):
    new_request = make_metrology_request(wafer_name="WAFERWAFER")

    with pytest.raises(IntegrityError):
        _create_association_for_step(new_request.id, metrology_step)


def test_request_cannot_have_duplicate_step_numbers(database, metrology_request, station):
    __create_several_steps(metrology_request.id, station.name, num_steps=2)

    with pytest.raises(IntegrityError):
        update_all_steps_to_be_first = (
            update(models.metrology_request_step_association)
            .where(models.metrology_request_step_association.c.metrology_request_id == metrology_request.id)
            .values(step_number=0)
        )
        database.session.execute(update_all_steps_to_be_first)


def test_finding_first_table_entry_works(metrology_request, station):
    steps = __create_several_steps(metrology_request.id, station.name)

    first_step = first_step_in_request(metrology_request.id)

    assert first_step.id == steps[0].id


def test_finding_last_table_entry_works(metrology_request, station):
    steps = __create_several_steps(metrology_request.id, station.name)

    last_step = last_step_in_request(metrology_request.id)

    assert last_step.id == steps[-1].id


def test_deleting_metrology_request_cascades_to_table_entries(database, metrology_request, station):
    __create_several_steps(metrology_request.id, station.name)

    database.session.delete(metrology_request)
    database.session.commit()

    assert database.session.query(models.MetrologyStep).count() == 0
    assert database.session.query(models.metrology_request_step_association).count() == 0


def __create_several_steps(metrology_request_id, station_name, num_steps=10):
    kwargs = {
        'recipe': '',
        'instruction':  '',
        'status_code': models.MetrologyTestStatusCode.waiting_for_wafer_test.value,
        'metrology_request_id': metrology_request_id,
        'station_name': station_name,
    }
    return [
        create_metrology_step(**kwargs)
        for _ in range(num_steps)
    ]
