from flask import get_flashed_messages
from maskhub.entities.run.frontend import handle_run_merge_prompt_form
from maskhub.entities.run.forms import ConfirmMergeRunsForm, MergeRunsForm

ENDPOINT = "/runs/merge"


def _validate_form_redirection(form_data: dict, message: str):
    prompt_form = MergeRunsForm(**form_data)
    confirm_form = ConfirmMergeRunsForm(**form_data)
    prompt_reponse = handle_run_merge_prompt_form(prompt_form, confirm_form, ENDPOINT)
    assert prompt_reponse.status_code == 302
    assert prompt_reponse.location == ENDPOINT
    assert message in get_flashed_messages()


def test_same_run_in_both_inputs_redirection_single_source(aclient):
    args_dic = dict(source="1", target=1)
    message = "Target run cannot be specified in source run(s)"
    _validate_form_redirection(args_dic, message)


def test_same_run_in_both_inputs_redirection_multi_source(aclient):
    args_dic = dict(source="1, 2", target=2)
    message = "Target run cannot be specified in source run(s)"
    _validate_form_redirection(args_dic, message)


def test_unknown_runs_in_database_redirection_single_source(aclient, empty_run):
    args_dic = dict(source="1", target=4)
    message = "Only found these runs in the database: [<Run #1>]"
    _validate_form_redirection(args_dic, message)


def test_unknown_runs_in_database_redirection_multi_source(aclient, empty_run):
    args_dic = dict(source="2, 3", target=1)
    message = "Only found these runs in the database: [<Run #1>]"
    _validate_form_redirection(args_dic, message)


def test_different_run_masks_redirection_single_source(
    single_measurement_run, single_measurement_run_non_configured_mask
):
    args_dic = dict(source="1", target=2)
    message = "All runs must belong to the same mask"
    _validate_form_redirection(args_dic, message)


def test_different_run_masks_redirection_multi_source(
    single_measurement_run, single_measurement_run_non_configured_mask, empty_run
):
    args_dic = dict(source="1, 2", target=3)
    message = "All runs must belong to the same mask"
    _validate_form_redirection(args_dic, message)
