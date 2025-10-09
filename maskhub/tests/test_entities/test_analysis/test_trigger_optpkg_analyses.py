from flask import current_app
from maskhub.analysis_functions.run import (
    optpkg_f2c_attach_extraction,
    optpkg_PCL_extraction,
    optpkg_cryo_cycling_extraction
)
from maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses import lambda_handler


def test_no_project_found_in_database_error(mocker, database, app):
    mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch("maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.PROJECT_ANALYSIS_MAPPING", {99999: None})
    response = lambda_handler(None, None)
    assert response["statusCode"] == 500


def test_no_runs_found_to_trigger(mocker, project, run):
    mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.PROJECT_ANALYSIS_MAPPING",
        {project.id: optpkg_f2c_attach_extraction}
    )
    mock_analysis_call = mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses._trigger_run_analyses"
    )
    response = lambda_handler(None, None)
    assert response["statusCode"] == 200
    mock_analysis_call.not_called()


def test_trigger_opt_pkg_f2c_attach_extraction(mocker, project, run, subassembly_measurement):
    mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.get_lambda_context",
        current_app.app_context,
    )
    mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses.PROJECT_ANALYSIS_MAPPING",
        {project.id: [optpkg_f2c_attach_extraction], project.id: [optpkg_PCL_extraction, optpkg_cryo_cycling_extraction]}
    )
    mock_analysis_call = mocker.patch(
        "maskhub.entities.analysis.cloud_jobs.trigger_optpkg_analyses._trigger_run_analyses"
    )
    response = lambda_handler(None, None)
    assert response["statusCode"] == 200
    mock_analysis_call.call_count == 2
