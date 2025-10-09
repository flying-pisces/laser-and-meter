from maskhub import models
from maskhub.entities.run.frontend import (
    handle_run_merge_confirm_form,
    handle_run_merge_prompt_form,
)
from maskhub.entities.run.forms import ConfirmMergeRunsForm, MergeRunsForm

ENDPOINT = "/runs/merge"


def test_merge_multi_measurement_analysis_single_run_to_empty_run(
    multi_measurement_and_die_analysis_run_for_die_0_0, empty_run, mocker
):
    source_run_ids = [multi_measurement_and_die_analysis_run_for_die_0_0.id]
    assert _get_runs_measurement_count(source_run_ids) == 2
    assert _get_runs_die_analysis_count(source_run_ids) == 2
    assert _get_runs_measurement_count([empty_run.id]) == 0
    assert _get_runs_die_analysis_count([empty_run.id]) == 0

    args = dict(
        source=str(multi_measurement_and_die_analysis_run_for_die_0_0.id),
        target=empty_run.id,
    )
    _submit_and_validate_form(args, True)
    assert _get_runs_measurement_count(source_run_ids) == 0
    assert _get_runs_die_analysis_count(source_run_ids) == 0
    assert _get_runs_measurement_count([empty_run.id]) == 2
    assert _get_runs_die_analysis_count([empty_run.id]) == 2
    _validate_target_run_merge_flag_was_set(source_run_ids, empty_run.id)


def test_cancel_run_merge(
    multi_measurement_and_die_analysis_run_for_die_0_0, empty_run, mocker
):
    args = dict(
        source=str(multi_measurement_and_die_analysis_run_for_die_0_0.id),
        target=empty_run.id,
    )
    _submit_and_validate_form(args, False)
    assert _get_runs_measurement_count([empty_run.id]) == 0
    assert _get_runs_die_analysis_count([empty_run.id]) == 0


def test_merge_multi_measurement_analysis_single_run_to_another(
    multi_measurement_and_die_analysis_run_for_die_0_0, multi_measurement_and_die_analysis_run_for_die_1_0, mocker
):
    source_run_ids = [multi_measurement_and_die_analysis_run_for_die_0_0.id]
    target_run_id = [multi_measurement_and_die_analysis_run_for_die_1_0.id]
    assert _get_runs_measurement_count(source_run_ids) == 2
    assert _get_runs_die_analysis_count(source_run_ids) == 2
    assert _get_runs_measurement_count(target_run_id) == 2
    assert _get_runs_die_analysis_count(target_run_id) == 2

    args = dict(
        source=str(multi_measurement_and_die_analysis_run_for_die_0_0.id),
        target=multi_measurement_and_die_analysis_run_for_die_1_0.id
    )
    _submit_and_validate_form(args, True)
    assert _get_runs_measurement_count(source_run_ids) == 0
    assert _get_runs_die_analysis_count(source_run_ids) == 0
    assert _get_runs_measurement_count(target_run_id) == 4
    assert _get_runs_die_analysis_count(target_run_id) == 4
    _validate_target_run_merge_flag_was_set(source_run_ids, target_run_id)


def test_merge_multi_measurement_analysis_multiple_runs_to_empty_run(
    multi_measurement_and_die_analysis_run_for_die_0_0, multi_measurement_and_die_analysis_run_for_die_1_0, empty_run, mocker  # noqa
):
    source_run_ids = [
        multi_measurement_and_die_analysis_run_for_die_0_0.id,
        multi_measurement_and_die_analysis_run_for_die_1_0.id
    ]
    assert _get_runs_measurement_count(source_run_ids) == 4
    assert _get_runs_die_analysis_count(source_run_ids) == 4
    assert _get_runs_measurement_count([empty_run.id]) == 0
    assert _get_runs_die_analysis_count([empty_run.id]) == 0

    args = dict(
        source=f"{multi_measurement_and_die_analysis_run_for_die_0_0.id}, {multi_measurement_and_die_analysis_run_for_die_1_0.id}",  # noqa
        target=empty_run.id,
    )
    _submit_and_validate_form(args, True)
    assert _get_runs_measurement_count(source_run_ids) == 0
    assert _get_runs_die_analysis_count(source_run_ids) == 0
    assert _get_runs_measurement_count([empty_run.id]) == 4
    assert _get_runs_die_analysis_count([empty_run.id]) == 4
    _validate_target_run_merge_flag_was_set(source_run_ids, empty_run.id)


def test_merge_multi_measurement_analysis_multiple_runs_to_another(
    multi_measurement_and_die_analysis_run_for_die_0_0, multi_measurement_and_die_analysis_run_for_die_1_0, multi_measurement_and_die_analysis_run_for_die_1_1, mocker  # noqa
):
    source_run_ids = [
        multi_measurement_and_die_analysis_run_for_die_0_0.id,
        multi_measurement_and_die_analysis_run_for_die_1_0.id
    ]
    target_run_id = multi_measurement_and_die_analysis_run_for_die_1_1.id
    assert _get_runs_measurement_count(source_run_ids) == 4
    assert _get_runs_die_analysis_count(source_run_ids) == 4
    assert _get_runs_measurement_count([target_run_id]) == 2
    assert _get_runs_die_analysis_count([target_run_id]) == 2

    args = dict(
        source=f"{multi_measurement_and_die_analysis_run_for_die_0_0.id}, {multi_measurement_and_die_analysis_run_for_die_1_0.id}",  # noqa
        target=target_run_id,
    )
    _submit_and_validate_form(args, True)
    assert _get_runs_measurement_count(source_run_ids) == 0
    assert _get_runs_die_analysis_count(source_run_ids) == 0
    assert _get_runs_measurement_count([target_run_id]) == 6
    assert _get_runs_die_analysis_count([target_run_id]) == 6
    _validate_target_run_merge_flag_was_set(source_run_ids, target_run_id)


def test_merge_multi_measurement_analysis_multiple_runs_to_single_measurement_run(
    multi_measurement_and_die_analysis_run_for_die_0_0, multi_measurement_and_die_analysis_run_for_die_1_0, single_measurement_run, mocker  # noqa
):
    source_run_ids = [
        multi_measurement_and_die_analysis_run_for_die_0_0.id,
        multi_measurement_and_die_analysis_run_for_die_1_0.id
    ]
    target_run_id = single_measurement_run.id
    assert _get_runs_measurement_count(source_run_ids) == 4
    assert _get_runs_die_analysis_count(source_run_ids) == 4
    assert _get_runs_measurement_count([target_run_id]) == 1
    assert _get_runs_die_analysis_count([target_run_id]) == 0

    args = dict(
        source=f"{multi_measurement_and_die_analysis_run_for_die_0_0.id}, {multi_measurement_and_die_analysis_run_for_die_1_0.id}",  # noqa
        target=target_run_id,
    )
    _submit_and_validate_form(args, True)
    assert _get_runs_measurement_count(source_run_ids) == 0
    assert _get_runs_die_analysis_count(source_run_ids) == 0
    assert _get_runs_measurement_count([target_run_id]) == 5
    assert _get_runs_die_analysis_count([target_run_id]) == 4
    _validate_target_run_merge_flag_was_set(source_run_ids, target_run_id)


def _get_runs_measurement_count(run_ids: list[int]) -> int:
    return (
        models.Measurement.query.join(models.Run)
        .filter(models.Run.id.in_(run_ids))
        .count()
    )


def _get_runs_die_analysis_count(run_ids: list[int]) -> int:
    return (
        models.Analysis.query.join(models.Die, models.Analysis.die_id == models.Die.id)
        .join(models.Measurement, models.Die.id == models.Measurement.die_id)
        .join(models.Run, models.Measurement.run_id == models.Run.id)
        .filter(models.Run.id.in_(run_ids))
        .distinct()
        .count()
    )


def _submit_and_validate_form(form_data: dict, confirm: bool = True) -> None:
    prompt_form = MergeRunsForm(**form_data)
    confirm_form = ConfirmMergeRunsForm(**form_data)
    prompt_reponse = handle_run_merge_prompt_form(prompt_form, confirm_form, ENDPOINT)
    assert isinstance(prompt_reponse, str)
    if confirm:
        confirm_form["confirm"].data = True
    else:
        confirm_form["cancel"].data = True
    confirm_response = handle_run_merge_confirm_form(
        prompt_form, confirm_form, ENDPOINT
    )
    assert confirm_response.status_code == 302
    assert confirm_response.location == ENDPOINT


def _validate_target_run_merge_flag_was_set(source_run_ids: list[int], target_run_id: int) -> None:
    for run_id in source_run_ids:
        models.Run.query.get(run_id).target_merge_run == target_run_id
